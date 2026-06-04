import os
import time
import requests
import queue
import urllib3
from PyQt5.QtCore import QThread, pyqtSignal

# SSL Warning Suppression
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
for k in ['REQUESTS_CA_BUNDLE', 'SSL_CERT_FILE']:
    if k in os.environ:
        del os.environ[k]

try:
    import google.generativeai as genai
except ImportError:
    pass

class TelegramSender(QThread):
    def __init__(self, token):
        super().__init__()
        self.token = token
        self.queue = queue.Queue()
        self.running = True

    def enqueue_text(self, chat_id, text):
        self.queue.put(('text', chat_id, text))

    def enqueue_photo(self, chat_id, path):
        self.queue.put(('photo', chat_id, path))

    def run(self):
        while self.running:
            try:
                task = self.queue.get(timeout=1)
                type_, chat_id, data = task
                try:
                    if type_ == 'text':
                        requests.post(f"https://api.telegram.org/bot{self.token}/sendMessage", data={'chat_id': chat_id, 'text': data}, verify=False)
                    elif type_ == 'photo':
                        if os.path.exists(data):
                            with open(data, 'rb') as f:
                                requests.post(f"https://api.telegram.org/bot{self.token}/sendPhoto", data={'chat_id': chat_id}, files={'photo': f}, verify=False)
                except Exception as e:
                    print(f"TG Send Error: {e}")
                self.queue.task_done()
            except queue.Empty:
                pass

    def stop(self):
        self.running = False
        self.wait()

class TelegramListener(QThread):
    message_received = pyqtSignal(str, int)
    status_received = pyqtSignal(str, str) # level, message

    def __init__(self, token):
        super().__init__()
        self.token = token
        self.running = True
        self.last_update_id = 0

    def run(self):
        # 1. Connection Check (getMe)
        base_url = f"https://api.telegram.org/bot{self.token}"
        try:
            me_resp = requests.get(f"{base_url}/getMe", timeout=10, verify=False)
            if me_resp.status_code == 200 and me_resp.json().get('ok'):
                bot_name = me_resp.json()['result']['username']
                self.status_received.emit("SYSTEM", f"Telegram Connected! Bot: @{bot_name}")
            else:
                self.status_received.emit("ERROR", f"Telegram Connect Failed: Invalid Token? (Code {me_resp.status_code})")
                return 
        except Exception as e:
            self.status_received.emit("ERROR", f"Telegram Network Error: {str(e)}")
            return

        # 2. Polling Loop
        self.status_received.emit("SYSTEM", "Listening for messages...")
        while self.running:
            try:
                params = {'offset': self.last_update_id + 1, 'timeout': 10}
                response = requests.get(f"{base_url}/getUpdates", params=params, timeout=15, verify=False)
                if response.status_code == 200:
                    data = response.json()
                    if data.get('ok'):
                        for result in data['result']:
                            self.last_update_id = result['update_id']
                            if 'message' in result and 'text' in result['message']:
                                text = result['message']['text']
                                chat_id = result['message']['chat']['id']
                                self.message_received.emit(text, chat_id)
            except Exception as e:
                print(f"Polling Error: {e}") 
                time.sleep(5) # Wait longer on error
            self.msleep(1000)

    def stop(self):
        self.running = False
        self.wait()

class AIWorker(QThread):
    finished = pyqtSignal(str, dict)
    error = pyqtSignal(str)

    def __init__(self, prompt, config, context):
        super().__init__()
        self.prompt = prompt
        self.config = config # engine, api_key, ollama_host, ollama_model
        self.context = context

    def run(self):
        try:
            engine = self.config.get('engine', 'Gemini')
            
            system_prompt = """
            You are a PyQGIS 3 Master.
            
            GLOBAL OBJECTS (DO NOT IMPORT ANYTHING):
            - iface: The QGIS interface.
            - QgsProject.instance(): The current GIS project.
            
            POWER TOOLS (USE THESE ONLY!):
            - get_layer("name"): Returns layer object.
            - style(color="red", opacity=0.5): Styles active layer.
            - select("field", "value"): Selects and zooms.
            - buffer(distance): Creates buffer on active layer.
            - clip("target", "mask"): Clips layers.
            - count(): Returns feature count of active layer.
            - label("field"): Enables labels.
            - zoom(): Zooms to selected features.
            
            Rules:
            1. NEVER use 'import' statements.
            2. NEVER use 'QgsApplication.instance()'. Use 'iface' directly.
            3. To get the active layer: 'layer = iface.activeLayer()'.
            4. To RENAME a layer: 'layer = iface.activeLayer(); layer.setName("new_name"); iface.layerTreeView().refreshLayerSymbology(layer.id())'.
            5. Printing result: ALWAYS use print("Task done") or print(f"Result: {val}").
            
            Example Mission: "Change active layer name to 'Map'"
            Example Code:
            layer = iface.activeLayer()
            if layer:
                layer.setName('Map')
                iface.layerTreeView().refreshLayerSymbology(layer.id())
                print("Layer name changed to Map")
            
            RETURN ONLY PYTHON CODE. NO EXPLANATION.
            """

            if engine == "Gemini":
                api_key = self.config.get('api_key')
                gemini_model = self.config.get('gemini_model', 'gemini-2.0-flash')
                if not api_key: raise Exception("Gemini API Key missing.")
                
                import google.generativeai as genai
                genai.configure(api_key=api_key)
                model = genai.GenerativeModel(gemini_model)
                response = model.generate_content(f"{system_prompt}\n\n{self.prompt}")
                raw_text = response.text.strip()
            elif engine == "OpenRouter":
                api_key = self.config.get('or_key')
                model_name = self.config.get('or_model', 'nvidia/nemotron-3-super-120b-a12b:free')
                if not api_key: raise Exception("OpenRouter Key missing.")
                
                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json"
                }
                payload = {
                    "model": model_name,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": self.prompt}
                    ]
                }
                resp = requests.post("https://openrouter.ai/api/v1/chat/completions", json=payload, headers=headers, timeout=30, verify=False)
                if resp.status_code != 200:
                    raise Exception(f"OpenRouter Error: {resp.status_code} - {resp.text}")
                raw_text = resp.json()['choices'][0]['message']['content'].strip()
            else:
                # Ollama Logic
                host = self.config.get('ollama_host', 'http://localhost:11434')
                model_name = self.config.get('ollama_model')
                payload = {
                    "model": model_name,
                    "prompt": f"{system_prompt}\n\nUser Mission: {self.prompt}",
                    "stream": False,
                    "options": {"temperature": 0.1}
                }
                resp = requests.post(f"{host}/api/generate", json=payload, timeout=30, verify=False)
                if resp.status_code != 200:
                    raise Exception(f"Ollama Error: {resp.status_code} - {resp.text}")
                raw_text = resp.json().get('response', '').strip()

            # Extraction logic (common)
            if "```python" in raw_text:
                code = raw_text.split("```python")[1].split("```")[0].strip()
            elif "```" in raw_text:
                code = raw_text.split("```")[1].split("```")[0].strip()
            else:
                code = raw_text
            
            self.finished.emit(code, self.context)
        except Exception as e:
            self.error.emit(str(e))
