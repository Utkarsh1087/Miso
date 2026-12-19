# 🌸 Miso - 3D AI Anime Desktop Companion & Voice Assistant

[![Platform: Windows](https://img.shields.io/badge/Platform-Windows-0078D6?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/Utkarsh1087/Riku)
[![Python: 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Electron: 24.8+](https://img.shields.io/badge/Electron-24.8%2B-47848F?style=for-the-badge&logo=electron&logoColor=white)](https://www.electronjs.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)

**Miso** is an interactive, transparent 3D anime desktop companion for Windows. Powered by **Silero VAD + Groq Whisper ASR**, **Groq LLM (`openai/gpt-oss-120b` with silent multi-key rotation)**, **local GPT-SoVITS neural TTS**, **Qwen Vision (`qwen/qwen3.8-27b`)**, and a **Three.js VRM avatar engine** with real-time formant lip-sync, 3D `three.quarks` VFX, VRMA + procedural animations, physics dragging/perching, and desktop automation.

---

## ✨ Features

### 🪟 Interactive Transparent Desktop Pet
- **Frameless Click-Through Overlay**: Empty space passes clicks straight through to VS Code, browsers, and games while Miso remains interactive.
- **2D Body-Part Grab, Drag & Throw Physics**: Grab Miso by the head, arms, waist, or legs with spring-damped motion, airborne dangle inertia, gravity + floor/edge bounce, and spoken reactions (`POST /api/pet_event`).
- **Window-Edge & Taskbar Perching**: Ask Miso to sit on top of your active window (`"sit on this window"`) or return to the taskbar (`"back to taskbar"`), plus multi-monitor edge hopping.
- **Touch & Headpat Reactions**: Click her head for headpats or poke her for playful tsundere reactions.

### 🎙️ Ears & Voice Pipeline
- **Neural Silero VAD + WebRTC Fallback**: CPU ONNX voice activity detection (`vad_threshold: 0.018`) with `barge_in: false` speaker-tail protection so Miso never listens to her own speaker output.
- **Groq Whisper ASR**: Fast speech-to-text transcription (`whisper-large-v3-turbo`) with optional local Faster-Whisper fallback and speaker voice verification.
- **Local GPT-SoVITS Neural Voice**: High-fidelity local GPU TTS (`http://127.0.0.1:9880/tts`) with stage-direction/interjection sanitization and multi-sentence pre-synthesis streaming.
- **Real-Time Formant Lip-Sync**: Dominant-formant FFT analyzer (`a / i / u / e / o`) with noise gating synced to Miso's VRM mouth blendshapes.

### 💃 3D VRM Animation, Emotions & VFX
- **24 Rich Emotions + 3D `three.quarks` VFX**: Emotion-driven facial expressions and particle effects (`love`, `joy`, `curiosity`, `anger`, `embarrassment`, `remorse`, and more).
- **VRMA Gestures & Pose Clips**: 11 VRMA signature gestures, 7 VRoid/BOOTH VRMA MotionPack clips, and 28 smooth pose/reaction clips (including `backflip`, `apology-bow`, `peace-sign`, `clap-happy`, `salute`, `cat-paw`, etc.).
- **Procedural Motion Composer**: Supports free-form `[motion:key=val,...]` bone poses on the fly with zero extra GPU cost, plus a live motion preview studio at `/motions`.

### 🧠 Brain, Memory & Vision
- **Multi-Key Groq Rotation**: Silent automatic key rotation across `GROQ_API_KEYS` (with OpenAI, OpenRouter, and local Ollama provider support).
- **Persistent Memory & Temporal Greetings**: Long-term diary (`MEMORIES.md`, `PROFILE.md`), `bge-small` semantic vector memory, and context-aware startup greetings that remember where you left off.
- **Screen, Webcam & Window Awareness**:
  - **Screen Vision (`Ctrl+Alt+R` / `look_at_screen`)**: Captures and visually reads your screen via `qwen/qwen3.8-27b`.
  - **Proactive Webcam Vision & Face ID (`Ctrl+Alt+C`)**: Recognizes Utkarsh and logs visual observations.
  - **Zero-GPU Desktop Window Awareness**: Reads active window and open browser tab titles via Win32 `ctypes` for natural banter.

### 🛠️ Assistant & Control Center
- **Desktop Automation**: Plays YouTube music, launches apps, adjusts volume/media, captures screenshots, sets alarms/timers, and connects to Telegram/Discord bots.
- **Web Control Center**: Live dashboards at `/flow`, `/tools`, `/setup`, and `/motions` (`http://127.0.0.1:8080`).
- **Single-Instance Clean Startup**: Automatically cleans stale backend PIDs and temporary WAV files on launch (`launch_miso.vbs` / `npm start`) and isolates playback per `session_id`.

---

## 🏗️ Architecture

```mermaid
flowchart TD
    User(["🎙️ User Voice Input"]) --> VAD["⚡ Silero VAD & Speaker Guard"]
    VAD --> ASR["👂 Groq Whisper / Faster-Whisper"]
    ASR --> Brain["🧠 Groq LLM + Multi-Key Rotation + Memory/Desktop Context"]
    Brain --> Vision["👁️ Qwen Vision (Screen & Webcam) + Win32 Window Awareness"]
    Brain --> Tools["🛠️ Desktop Tools (Timers / Apps / Media / Telegram)"]
    Brain --> TTS["🗣️ Local GPT-SoVITS Neural TTS"]
    TTS --> ThreeJS(["💃 Electron + Three.js VRM + Formant Lip-Sync + Quarks VFX"])
```

---

## 🚀 Quick Start

### Prerequisites
- **Windows 10/11**
- **Python 3.11+** (or `uv`)
- **Node.js 18+** & npm
- **Local GPT-SoVITS** server running at `http://127.0.0.1:9880/tts`
- **Groq API Key(s)** from [Groq Cloud](https://console.groq.com/keys)

### 1. Clone & Install Dependencies
```powershell
git clone https://github.com/Utkarsh1087/Riku.git
cd Riku

# Install Node dependencies
npm install

# Install Python dependencies
pip install -r requirements.txt
```

### 2. Configure Environment
Create a `.env` file in the root directory (see `.env.example`):
```env
GROQ_API_KEY=your_primary_groq_key
GROQ_API_KEYS=key1,key2,key3
OPENAI_API_KEY=optional_openai_key
TELEGRAM_BOT_TOKEN=optional_telegram_token
```

### 3. Launch Miso
Double-click `launch_miso.vbs` or run:
```powershell
npm start
```

---

## 🧪 Running Tests
```powershell
python -m pytest tests/unit/ -q
```

---

## 📦 Building the Installer
To generate the standalone Windows installer (`.exe`):
```powershell
npm run dist
```
The output executable will be generated inside `dist/`.

---

## ⚙️ Configuration
Personality traits, VAD thresholds, voice settings, and model options are defined in `character_config.yaml`:
- **Model**: `openai/gpt-oss-120b` (or override via `.env` `GROQ_MODEL` / `LLM_PROVIDER`).
- **Voice**: Local GPT-SoVITS (`tts: sovits`).
- **Avatar**: Load any custom `.vrm` 3D model placed inside `character_files/`.

---

## 📄 License
This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
