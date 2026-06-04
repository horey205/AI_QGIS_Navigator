# 🛰️ AI QGIS Navigator (v1.47)

자연어 명령만으로 QGIS의 복잡한 공간 분석과 지도를 제어할 수 있는 스마트 AI 비서 플러그인입니다. **Google Gemini**, **OpenRouter**, **Ollama(로컬 모델)**를 아우르는 **Triple AI Engine**과 **텔레그램 원격 제어 기능**을 제공합니다.

---

## 🚀 주요 기능 (Key Features)

- **Triple AI Engine 지원**:
  - 💎 **Google Gemini**: 클라우드 기반의 강력하고 빠른 엔진 (`gemini-2.0-flash`)
  - 🌐 **OpenRouter**: 고성능 무료/유료 모델 통합 API 엔진 (기본: `nvidia/nemotron-3-super-120b-a12b:free`)
  - 🦙 **Ollama**: 인터넷 연결 없이 로컬 PC에서 동작하는 오프라인 AI 엔진 (기본 권장: `samuser3/Gemma-3-4B-VL-it-Gemini-Pro:latest`)
- **자연어 기반 QGIS 제어**:
  - 피처 선택, 스타일 변경(색상, 투명도 등), 레이어 생성, 버퍼(Buffer) 및 클립(Clip) 공간 분석 수행, 라벨링 제어 등을 자연어로 명령할 수 있습니다.
- **📱 텔레그램 원격 제어 (Telegram Remote)**:
  - 모바일 텔레그램 앱을 통해 PC 외부에서도 QGIS에 명령을 내릴 수 있습니다.
  - 실행된 결과 보고서 및 현재 QGIS 맵 캔버스의 **실시간 스크린샷**을 스마트폰으로 즉시 받아볼 수 있습니다.
- **대화 및 코드 이력 로깅**:
  - 내장된 독 위젯(Dock Widget) 콘솔을 통해 AI 분석 결과와 생성된 PyQGIS 코드를 실시간으로 확인하고 제어할 수 있습니다.

---

## 📁 프로젝트 구조 (Project Structure)

```text
AI_QGIS_Navigator/
│
├── AINavigator_v47_Source/       # 플러그인 소스 코드 디렉터리
│   ├── __init__.py               # 플러그인 초기화
│   ├── ai_navigator.py           # 플러그인 메인 UI 및 실행 로직 (AINavigatorDockWidget)
│   ├── workers.py                # 백그라운드 AI 호출 & 텔레그램 리스너/송신 쓰레드
│   ├── metadata.txt              # QGIS 플러그인 메타데이터 (v1.47)
│   ├── icon.png                  # 플러그인 아이콘
│   ├── 사용자가이드.md           # 상세 한국어 가이드 (Markdown)
│   └── 사용자가이드.html         # 상세 한국어 가이드 (HTML)
│
├── AINavigator_Plugin.zip        # QGIS 배포용 플러그인 압축 파일
└── README.md                     # 본 문서
```

---

## 🛠️ 설치 및 설정 방법 (Installation & Setup)

### 1. 플러그인 설치
1. `AINavigator_Plugin.zip`을 다운로드합니다.
2. QGIS를 실행하고 상단 메뉴에서 `플러그인` -> `플러그인 관리 및 설치`를 선택합니다.
3. `ZIP에서 설치` 탭을 선택하고 `AINavigator_Plugin.zip` 파일을 지정하여 설치를 완료합니다.
4. 툴바에 생성된 🛰️ **AI Navigator** 아이콘을 클릭하면 우측(또는 좌측)에 채팅 패널이 표시됩니다.

### 2. AI 엔진 설정 (Settings)
채팅창 우측 하단의 **[⚙️ Settings]** 버튼을 클릭하여 설정을 진행합니다.

- **Google Gemini**: [Google AI Studio](https://aistudio.google.com/)에서 API 키를 발급받아 입력합니다.
- **OpenRouter**: [OpenRouter](https://openrouter.ai/)에서 발급받은 API 키와 사용할 모델 ID를 입력합니다.
- **Ollama (로컬)**:
  1. [Ollama 공식 홈페이지](https://ollama.com)에서 Ollama를 설치합니다.
  2. 터미널(CMD/PowerShell)에서 권장 모델을 다운로드하고 구동합니다:
     ```bash
     ollama run samuser3/Gemma-3-4B-VL-it-Gemini-Pro:latest
     ```
  3. 플러그인 설정 창의 **Ollama Host**(`http://localhost:11434`)와 **Ollama Model** 필드에 다운로드한 모델명을 동일하게 입력합니다.

### 3. 텔레그램 원격 제어 설정
1. 텔레그램에서 [@BotFather](https://t.me/botfather)를 통해 새로운 봇을 생성하고 **API Token**을 받습니다.
2. 플러그인 설정 창에 **Telegram Bot Token**과 본인의 **Chat ID**를 입력합니다.
3. 플러그인 화면에서 `TG: OFF` 버튼을 눌러 `TG: ON` 상태로 전환하면 원격 대기 모드가 활성화됩니다.
4. 스마트폰으로 봇에게 메시지를 보내 QGIS를 원격으로 제어할 수 있습니다.

---

## 💬 주요 명령어 사용 예시

채팅 패널 입력창에 한국어로 명령을 입력한 후 **Execute Mission** 또는 **Ctrl + Enter**를 누릅니다.

- **레이어 선택 및 편집**:
  - *"활성화된 레이어의 이름을 '도로망'으로 변경해줘"*
  - *"선택된 피처의 색상을 파란색으로 변경하고 투명도를 0.3으로 설정해줘"*
- **공간 연산 (Spatial Analysis)**:
  - *"현재 레이어 주변에 100m 버퍼를 만들어서 추가해줘"*
  - *"'건물' 레이어를 '구역' 레이어로 클립(Clip)해줘"*
- **정보 및 통계**:
  - *"현재 레이어에 있는 데이터가 총 몇 개인지 알려줘"*
  - *"'NAME' 필드로 라벨을 켜줘"*

---

## ⚠️ 주의사항

- **Active Layer 지정**: 특정 공간 분석이나 피처 변경 작업을 지시하기 전에 반드시 QGIS의 레이어 패널에서 대상 레이어가 선택(활성화)되어 있어야 합니다.
- **에러 핸들링**: AI가 생성한 코드 실행 중 오류가 발생하면 Chat History에 빨간색 에러 로그가 출력됩니다. 해당 에러 로그를 복사하여 입력창에 입력한 뒤 해결해 달라고 요청하면 AI가 디버깅된 코드를 다시 작성하여 실행합니다.

---

*본 플러그인은 QGIS 공간 분석 업무의 생산성을 극대화하기 위해 제작되었습니다. 즐거운 매핑 되세요!* 🛰️🚀
