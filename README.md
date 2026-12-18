# Waterfall

An open-source, Jarvis-style voice and screen-aware PC agent for Windows, powered by the **Gemini Live API** (`google-genai`), **PyAutoGUI**, and a Skydive-inspired **glowing, color-shifting cursor overlay**.

## Features
- **Live Audio + Screen Streaming:** Uses Gemini Live bidirectional WebSockets (`audio/pcm` + `image/jpeg`).
- **Glowing Animated Overlay:** Transparent, click-through `tkinter` cursor ring that smoothly pulses and cycles colors (`python main.py --demo-overlay`).
- **OS & Desktop Tools:** Open apps (Chrome, Edge, Notepad, WhatsApp), navigate folders, type text, adjust volume/brightness, disconnect Wi-Fi, or power actions.
- **Safety Gate:** Normal file deletes move safely to the Recycle Bin (`send2trash`), while protected system paths and power commands require explicit confirmation.

## Quick Start
```powershell
pip install -r requirements.txt
copy .env.example .env
# Add your GEMINI_API_KEY to .env
python main.py
```

### Preview the Glowing Cursor Overlay
```powershell
python main.py --demo-overlay
```
