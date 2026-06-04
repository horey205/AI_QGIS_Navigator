import os
import sys
import io
import time
from PyQt5.QtWidgets import (QDockWidget, QVBoxLayout, QWidget, QTextEdit, 
                             QPushButton, QLabel, QHBoxLayout, QLineEdit, 
                             QDialog, QDialogButtonBox, QFormLayout, QAction, QInputDialog)
from PyQt5.QtCore import Qt, QSettings
from PyQt5.QtGui import QIcon, QColor
from qgis.utils import iface
from qgis.core import *
import processing

# Import workers from local module
from .workers import AIWorker, TelegramListener, TelegramSender

class SettingsDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.settings = settings
        layout = QFormLayout(self)
        
        self.api_key_edit = QLineEdit(self.settings.value("api_key", ""))
        self.api_key_edit.setEchoMode(QLineEdit.Password)
        layout.addRow("Gemini API Key:", self.api_key_edit)

        self.gemini_model_edit = QLineEdit(self.settings.value("gemini_model", "gemini-2.0-flash"))
        layout.addRow("Gemini Model:", self.gemini_model_edit)
        
        self.ollama_host_edit = QLineEdit(self.settings.value("ollama_host", "http://localhost:11434"))
        layout.addRow("Ollama Host:", self.ollama_host_edit)

        self.ollama_model_edit = QLineEdit(self.settings.value("ollama_model", ""))
        layout.addRow("Ollama Model:", self.ollama_model_edit)
        
        self.tg_token_edit = QLineEdit(self.settings.value("tg_token", ""))
        self.tg_token_edit.setEchoMode(QLineEdit.Password)
        layout.addRow("Telegram Bot Token:", self.tg_token_edit)

        self.tg_chat_id_edit = QLineEdit(str(self.settings.value("last_chat_id", "") or ""))
        layout.addRow("Telegram Chat ID:", self.tg_chat_id_edit)
        
        self.or_key_edit = QLineEdit(self.settings.value("or_key", ""))
        self.or_key_edit.setEchoMode(QLineEdit.Password)
        layout.addRow("OpenRouter Key:", self.or_key_edit)

        self.or_model_edit = QLineEdit(self.settings.value("or_model", "nvidia/nemotron-3-super-120b-a12b:free"))
        layout.addRow("OpenRouter Model:", self.or_model_edit)
        
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def get_values(self):
        return (self.api_key_edit.text(), 
                self.gemini_model_edit.text(),
                self.ollama_host_edit.text(), 
                self.ollama_model_edit.text(),
                self.or_key_edit.text(),
                self.or_model_edit.text(),
                self.tg_token_edit.text(),
                self.tg_chat_id_edit.text())

class AINavigatorDockWidget(QDockWidget):
    def __init__(self, parent=None):
        super().__init__("AI Navigator", parent)
        self.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.setObjectName("AINavigatorDockWidget")
        self.settings = QSettings("Antigravity", "AINavigator")
        # Migrate old deprecated model name in user settings
        if self.settings.value("or_model") == "nvidia/llama-3.1-nemotron-70b-instruct:free":
            self.settings.setValue("or_model", "nvidia/nemotron-3-super-120b-a12b:free")
        self.tg_thread = None
        self.tg_sender = None
        
        self.container = QWidget()
        self.layout = QVBoxLayout(self.container)
        
        # Header
        self.header_layout = QHBoxLayout()
        self.title_label = QLabel("<b>AI Assistant v47 (Dual)</b>")
        
        # Engine Toggle
        self.engine_btn = QPushButton()
        self.current_engine = self.settings.value("ai_engine", "Gemini")
        self.update_engine_button_style()
        self.engine_btn.clicked.connect(self.toggle_engine)
        
        self.settings_btn = QPushButton("⚙️")
        self.settings_btn.setFixedWidth(30)
        self.settings_btn.clicked.connect(self.open_settings)
        
        self.tg_status_btn = QPushButton("TG: OFF")
        self.tg_status_btn.setCheckable(True)
        self.tg_status_btn.clicked.connect(self.toggle_telegram)
        
        self.header_layout.addWidget(self.title_label)
        self.header_layout.addStretch()
        self.header_layout.addWidget(self.engine_btn)
        self.header_layout.addWidget(self.tg_status_btn)
        self.header_layout.addWidget(self.settings_btn)
        self.layout.addLayout(self.header_layout)

        self.chat_history = QTextEdit()
        self.chat_history.setReadOnly(True)
        self.chat_history.setStyleSheet("background-color: #1e1e1e; color: #d4d4d4; font-family: 'Consolas'; font-size: 10pt;")
        self.layout.addWidget(self.chat_history)
        
        self.status_label = QLabel("Ready")
        self.layout.addWidget(self.status_label)
        
        self.input_box = QTextEdit()
        self.input_box.setFixedHeight(80)
        self.input_box.installEventFilter(self)
        self.layout.addWidget(self.input_box)
        
        # Controls
        self.controls_layout = QHBoxLayout()
        self.send_to_phone_chk = QPushButton("📲 Send to Phone")
        self.send_to_phone_chk.setCheckable(True)
        if self.settings.value("send_to_phone", "false") == "true":
            self.send_to_phone_chk.setChecked(True)
        self.send_to_phone_chk.clicked.connect(lambda: self.settings.setValue("send_to_phone", "true" if self.send_to_phone_chk.isChecked() else "false"))
        
        self.send_btn = QPushButton("Execute Mission")
        self.send_btn.clicked.connect(lambda: self.process_request(source='ui'))
        
        self.clear_btn = QPushButton("🗑️ Clear")
        self.clear_btn.clicked.connect(self.chat_history.clear)
        
        self.controls_layout.addWidget(self.send_to_phone_chk)
        self.controls_layout.addWidget(self.clear_btn)
        self.controls_layout.addWidget(self.send_btn)
        self.layout.addLayout(self.controls_layout)
        
        self.setWidget(self.container)
        
        if self.settings.value("tg_token", ""):
            self.toggle_telegram(True)
            self.tg_status_btn.setChecked(True)

    def eventFilter(self, obj, event):
        if obj is self.input_box and event.type() == event.KeyPress:
            if event.key() == Qt.Key_Return and event.modifiers() & Qt.ControlModifier:
                self.process_request(source='ui'); return True
        return super().eventFilter(obj, event)

    def update_engine_button_style(self):
        if self.current_engine == "Gemini":
            self.engine_btn.setText("💎 Gemini")
            self.engine_btn.setStyleSheet("color: #4daafc; font-weight: bold; padding: 3px;")
        elif self.current_engine == "Ollama":
            self.engine_btn.setText("🦙 Ollama")
            self.engine_btn.setStyleSheet("color: #ffffff; background-color: #333; font-weight: bold; padding: 3px;")
        else:
            self.engine_btn.setText("🌐 OpenRouter")
            self.engine_btn.setStyleSheet("color: #ff9800; font-weight: bold; padding: 3px;")

    def toggle_engine(self):
        if self.current_engine == "Gemini":
            self.current_engine = "Ollama"
        elif self.current_engine == "Ollama":
            self.current_engine = "OpenRouter"
        else:
            self.current_engine = "Gemini"
        self.settings.setValue("ai_engine", self.current_engine)
        self.update_engine_button_style()
        self.log("SYSTEM", f"Switched to {self.current_engine} engine.", "#aaaaaa")

    def open_settings(self):
        dlg = SettingsDialog(self.settings, self)
        if dlg.exec_():
            api, gemini_model, host, model, or_key, or_model, tg, chat_id = dlg.get_values()
            self.settings.setValue("api_key", api)
            self.settings.setValue("gemini_model", gemini_model)
            self.settings.setValue("ollama_host", host)
            self.settings.setValue("ollama_model", model)
            self.settings.setValue("or_key", or_key)
            self.settings.setValue("or_model", or_model)
            self.settings.setValue("tg_token", tg)
            self.settings.setValue("last_chat_id", chat_id)
            if tg and not self.tg_thread:
                self.toggle_telegram(True)
                self.tg_status_btn.setChecked(True)

    def toggle_telegram(self, checked):
        token = self.settings.value("tg_token", "")
        if checked:
            if not token:
                token_input, ok = QInputDialog.getText(self, "Telegram Token", "Enter Telegram Bot Token:", QLineEdit.Password)
                if ok and token_input.strip():
                    token = token_input.strip()
                    self.settings.setValue("tg_token", token)
                else:
                    self.log("SYSTEM", "Telegram Token missing!", "#f44747")
                    self.tg_status_btn.setChecked(False)
                    return
            self.tg_thread = TelegramListener(token)
            self.tg_thread.message_received.connect(lambda t, cid: self.process_request(source='telegram', text=t, chat_id=cid))
            self.tg_thread.status_received.connect(lambda level, msg: self.log(level, msg, "#4CAF50" if level == "SYSTEM" else "#f44747"))
            self.tg_thread.start()
            
            # Sender Thread
            self.tg_sender = TelegramSender(token)
            self.tg_sender.start()
            
            self.tg_status_btn.setText("TG: ON")
            self.tg_status_btn.setStyleSheet("color: #4CAF50; font-weight: bold;")
        else:
            if self.tg_thread:
                self.tg_thread.stop()
                self.tg_thread = None
            if self.tg_sender:
                self.tg_sender.stop()
                self.tg_sender = None
            self.tg_status_btn.setText("TG: OFF")
            self.tg_status_btn.setStyleSheet("")

    def log(self, sender, message, color="#ce9178"):
        self.chat_history.append(f"<br><b style='color:{color};'>{sender}:</b> {message}")
        self.chat_history.verticalScrollBar().setValue(self.chat_history.verticalScrollBar().maximum())

    def process_request(self, source='ui', text=None, chat_id=None):
        if source == 'ui':
            text = self.input_box.toPlainText().strip()
            self.input_box.clear()

        if not text: return
        
        if self.current_engine == "Gemini":
            if not self.settings.value("api_key", ""):
                self.log("SYSTEM", "Gemini API Key missing!", "#f44747")
                return
        elif self.current_engine == "OpenRouter":
            if not self.settings.value("or_key", ""):
                self.log("SYSTEM", "OpenRouter Key missing!", "#f44747")
                return

        # Update Last Chat ID for Push Notification
        if chat_id:
            self.settings.setValue("last_chat_id", chat_id)
        
        # Context
        layers_str = [f"Name: '{l.name()}', Fields: {[f.name() for f in l.fields()]}" for l in QgsProject.instance().mapLayers().values() if isinstance(l, QgsVectorLayer)]
        active = iface.activeLayer().name() if iface.activeLayer() else "None"
        context_str = f"\n[MAP CONTEXT]\n- Active Layer: {active}\n- All Layers: {layers_str}"
        
        if source == 'ui':
            self.log("USER", text.replace('\n', '<br>'), "#9cdcfe")
        else:
            self.log(f"TG-User ({chat_id})", text, "#569cd6")
            self.send_telegram_msg(chat_id, f"🤖 Working on: {text}...")

        self.status_label.setText("Thinking...")
        
        ctx_dict = {'source': source, 'chat_id': chat_id, 'text': text}
        config = {
            'engine': self.current_engine,
            'api_key': self.settings.value("api_key", ""),
            'gemini_model': self.settings.value("gemini_model", "gemini-2.0-flash"),
            'ollama_host': self.settings.value("ollama_host", "http://localhost:11434"),
            'ollama_model': self.settings.value("ollama_model", ""),
            'or_key': self.settings.value("or_key", ""),
            'or_model': self.settings.value("or_model", "nvidia/nemotron-3-super-120b-a12b:free")
        }
        
        self.worker = AIWorker(text + context_str, config, ctx_dict)
        self.worker.finished.connect(self.run_code)
        self.worker.error.connect(lambda err: (self.log("ERROR", err, "#f44747"), self.status_label.setText("Ready")))
        self.worker.start()

    def run_code(self, code, context):
        self.status_label.setText("Executing...")
        clean_code = code.replace('<', '&lt;').replace('>', '&gt;')
        self.log("DEBUG-CODE", f"<pre style='font-size:8pt; color:#666;'>{clean_code}</pre>")
        
        old_stdout = sys.stdout
        redirected_output = io.StringIO()
        sys.stdout = redirected_output
        
        try:
            # Helper implementations (Robust & Auto-Print & Top-Layer & Extent)
            def add_layer_top(layer, name):
                layer.setName(name)
                QgsProject.instance().addMapLayer(layer, False) 
                root = QgsProject.instance().layerTreeRoot()
                root.insertLayer(0, layer)
                iface.setActiveLayer(layer)
                iface.mapCanvas().setExtent(layer.extent())
                iface.mapCanvas().refresh()
                return layer

            def ai_get_layer(name):
                target_name = name.replace('\u2014', '-').strip()
                for l in QgsProject.instance().mapLayers().values():
                    curr_name = l.name().replace('\u2014', '-').strip()
                    if curr_name == target_name or l.name() == name: return l
                for l in QgsProject.instance().mapLayers().values():
                    if name in l.name() or l.name() in name: return l
                raise Exception(f"Layer '{name}' not found!")

            def ai_select(field, value):
                l = iface.activeLayer()
                if not l: return "No active layer"
                l.selectByExpression(f'"{field}" = \'{value}\'')
                if l.selectedFeatureCount() == 0: l.selectByExpression(f'"{field}" LIKE \'%{value}%\'')
                count = l.selectedFeatureCount()
                if count > 0:
                    iface.mapCanvas().zoomToSelected(l); l.triggerRepaint()
                    msg = f"[{l.name()}] Selected {count} features for '{value}'."
                    print(msg) 
                    return msg
                msg = f"[{l.name()}] Found 0 features for '{value}'."
                print(msg)
                return msg

            def ai_buffer(dist):
                l = iface.activeLayer()
                if not l: return "No active layer"
                res = processing.run("native:buffer", {'INPUT': QgsProcessingFeatureSourceDefinition(l.id(), True), 'DISTANCE': dist, 'DISSOLVE': True, 'OUTPUT': 'TEMPORARY_OUTPUT'})
                nl = add_layer_top(res['OUTPUT'], f"Buffer_{dist}m")
                msg = f"[{l.name()}] Created buffer layer '{nl.name()}' ({dist}m) on TOP."
                print(msg)
                return nl.name()

            def ai_clip(target_name, mask_name):
                t = ai_get_layer(target_name); m = ai_get_layer(mask_name)
                res = processing.run("native:clip", {'INPUT': t, 'OVERLAY': m, 'OUTPUT': 'TEMPORARY_OUTPUT'})
                nl = add_layer_top(res['OUTPUT'], f"Clipped_{t.name()}")
                msg = f"Created clipped layer '{nl.name()}' from '{t.name()}' on TOP."
                print(msg)
                return msg
            
            def ai_label(field):
                l = iface.activeLayer()
                if not l: return "No active layer"
                settings = QgsPalLayerSettings()
                settings.fieldName = f'"{field}"'; settings.enabled = True
                l.setLabeling(QgsVectorLayerSimpleLabeling(settings))
                l.setLabelsEnabled(True); l.triggerRepaint()
                msg = f"[{l.name()}] Labels ON (Field: {field})"
                print(msg)
                return msg
            
            def ai_style(color=None, opacity=None):
                l = iface.activeLayer()
                if not l or not isinstance(l, QgsVectorLayer): return "No active vector layer."
                try:
                    symbol = l.renderer().symbol()
                    if symbol:
                        if color: symbol.setColor(QColor(color))
                        if opacity is not None: symbol.setOpacity(float(opacity))
                        l.triggerRepaint()
                        iface.layerTreeView().refreshLayerSymbology(l.id())
                        msg = f"[{l.name()}] Style Updated (Color: {color}, Opacity: {opacity})"
                        print(msg)
                        return msg
                except Exception as e:
                    return f"Style update failed: {e}"
                return "Layer style type not supported."

            def ai_count():
                l = iface.activeLayer()
                if not l: 
                    print("No active layer.")
                    return 0
                sc = l.selectedFeatureCount()
                tc = l.featureCount()
                c = sc if sc > 0 else tc
                print(f"[{l.name()}] Count: {c}")
                return c

            exec_globals = globals().copy()
            exec_globals.update({
                'iface': iface, 'QgsProject': QgsProject, 'processing': processing,
                'get_layer': ai_get_layer, 'select': ai_select, 'clip': ai_clip,
                'buffer': ai_buffer, 'label': ai_label, 'style': ai_style,
                'count': ai_count,
                'zoom': lambda: iface.mapCanvas().zoomToSelected(iface.activeLayer()),
                'QColor': QColor,
                'QgsPalLayerSettings': QgsPalLayerSettings, 'QgsVectorLayerSimpleLabeling': QgsVectorLayerSimpleLabeling
            })
            
            exec(code, exec_globals)
            
            output = redirected_output.getvalue()
            result_msg = output if output.strip() else "Mission Accomplished"
            
            self.log("RESULT", result_msg.replace('\n', '<br>'), "#dcdcaa")
            
            # Telegram Notification Logic
            target_chat_id = context['chat_id']
            # If request came from UI, check if 'Send to Phone' is enabled and we have a last_chat_id
            if context['source'] == 'ui' and self.send_to_phone_chk.isChecked():
                saved_id = self.settings.value("last_chat_id", "")
                if saved_id: target_chat_id = saved_id
            
            if target_chat_id:
                self.send_telegram_msg(target_chat_id, f"✅ Result:\n{result_msg}")
                self.send_telegram_screenshot(target_chat_id)

        except Exception as e:
            err_msg = str(e)
            self.log("ERROR", err_msg, "#f44747")
            if context.get('chat_id'):
                self.send_telegram_msg(context['chat_id'], f"❌ Error:\n{err_msg}")
        finally:
            sys.stdout = old_stdout
            self.status_label.setText("Ready")

    def send_telegram_msg(self, chat_id, text):
        if self.tg_sender:
            self.tg_sender.enqueue_text(chat_id, text)

    def send_telegram_screenshot(self, chat_id):
        if self.tg_sender:
             image_path = os.path.join(QgsProject.instance().homePath(), "tg_capture.png")
             iface.mapCanvas().saveAsImage(image_path)
             # Note: saveAsImage is async-ish, but usually fast enough. 
             # For improved reliability, we might need a small delay or loop, handled in thread?
             # For now, just enqueue. The thread will read it.
             # Wait a tiny bit here to ensure file lock released?
             time.sleep(0.5)
             self.tg_sender.enqueue_photo(chat_id, image_path)

class AINavigatorPlugin:
    def __init__(self, iface):
        self.iface = iface; self.dock_widget = None; self.action = None
    def initGui(self):
        icon_path = os.path.abspath(os.path.join(os.path.dirname(__file__), 'icon.png'))
        if not os.path.exists(icon_path):
            self.action = QAction("AI Navigator", self.iface.mainWindow())
        else:
            self.action = QAction(QIcon(icon_path), "AI Navigator", self.iface.mainWindow())
            
        self.action.triggered.connect(self.run)
        self.iface.addToolBarIcon(self.action); self.iface.addPluginToMenu("&AI Tools", self.action)
        self.dock_widget = AINavigatorDockWidget(self.iface.mainWindow())
        self.iface.addDockWidget(Qt.RightDockWidgetArea, self.dock_widget); self.dock_widget.hide()
    def unload(self):
        self.iface.removePluginMenu("&AI Tools", self.action); self.iface.removeToolBarIcon(self.action)
        if self.dock_widget: self.iface.mainWindow().removeDockWidget(self.dock_widget)
    def run(self):
        if self.dock_widget.isVisible(): self.dock_widget.hide()
        else: self.dock_widget.show()
