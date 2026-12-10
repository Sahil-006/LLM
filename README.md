# JARVIS: Plan B (fully local, layered brain)

## How it works
```
you ──► Router ──► instant (⚡ ~0-50 ms): open/close apps, YouTube & Google search, volume,
          │                media, lock, timers, battery/status, time, screenshots, files,
          │                "remember that...", and combos like "close chrome and lock the laptop"
          │
          └─► no match ──► LLM (qwen3.5:4b): conversation, advice, anything unusual.
                           Gets only the tools it needs, streams its speech, and a
                           bluff check makes it retry if it claims an action it didn't do.
```
- **Add instant commands:** `router.py` → `RULES` (patterns) and `SEM_EXAMPLES` (example phrases).
- **Tune the semantic router:** `python router.py "kill the browser" "I'm bored"` shows the scores.
  Raise `ROUTER_THRESHOLD` in `config.py` if it acts when it shouldn't, lower it if it misses.


Everything runs on your laptop: wake word, speech recognition, the LLM, the voice and memory.
No cloud APIs. (Ollama talks over `localhost`, which never leaves your machine.)

## Setup (Windows)

1. **Python 3.11** (best compatibility for the audio/ML libraries).
2. **Ollama**: install from https://ollama.com, then pull a model that fits your GPU:
   ```
   ollama pull qwen3.5:4b
   ```
   | Your hardware    | Model        |
   |------------------|--------------|
   | No GPU / weak    | `qwen3:4b`   |
   | 6–8 GB VRAM      | `qwen3:8b`   |
   | 12–16 GB VRAM    | `qwen3:14b`  |
   | 24 GB+ VRAM      | `qwen3:32b`  |
   Set the same name in `config.py` → `LLM_MODEL`.
3. Install dependencies:
   ```
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```
4. Run:
   ```
   python jarvis.py --text     # test with keyboard first
   python jarvis.py            # then voice: say "Hey Jarvis"
   ```

## Try saying
- "Hey Jarvis... how's the laptop doing?"
- "Open VS Code and search YouTube for lo-fi beats"
- "Remind me in 20 minutes to drink water"
- "My exams start on the 15th, remember that"
- "I'm bored, talk to me"
- "Find my resume" → "open it"
- "That's all" (goes back to standby)

After it replies you have ~7 seconds to keep talking without the wake word.

## Better voice (recommended)
Windows voices sound robotic. Piper sounds far more natural:
1. `pip install piper-tts`
2. Download `en_GB-alan-medium.onnx` **and** its `.onnx.json` from the Piper voices
   repo on Hugging Face (`rhasspy/piper-voices`) into a `voices/` folder.
3. In `config.py`, set `TTS_ENGINE = "piper"`.

## Customize
- **Personality:** edit `PERSONA` in `brain.py`. This is where Jarvis's character lives.
- **New abilities:** add a function in `tools.py` with `@tool(...)`. Use `dangerous=True` for
  anything destructive and it will ask you out loud first.
- **Name / what it calls you:** `config.py`.
- **Memory:** stored in `jarvis_memory.db`. Delete the file to wipe it.

## Troubleshooting
- *Wake word fires randomly / never fires:* adjust `WAKE_THRESHOLD`.
- *Whisper CUDA errors:* it falls back to CPU automatically. For GPU you need the CUDA 12
  cuBLAS + cuDNN DLLs on PATH. `WHISPER_MODEL = "base.en"` is faster on CPU.
- *Cuts you off mid-sentence:* raise `SILENCE_SECONDS`.
