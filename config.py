"""
JARVIS configuration. Everything runs locally on your machine.
Tweak these to taste.
"""

# --- Identity ---------------------------------------------------------------
ASSISTANT_NAME = "Jarvis"
USER_NAME = "Sir"            # what it calls you ("Sir", "Boss", your name...)

# --- Brain (local LLM via Ollama, runs on localhost, nothing leaves your PC) -
OLLAMA_HOST = "http://localhost:11434"
LLM_MODEL = "qwen3.5:4b"     # winner of our tests on an RTX 3050 4GB
LLM_TEMPERATURE = 0.7
LLM_THINK = False            # thinking mode = smarter but MUCH slower. Keep False for voice.
LLM_CONTEXT = 4096           # context window; bigger = more VRAM
LLM_MAX_TOKENS = 400         # max length of one reply (safety cap)
HISTORY_TURNS = 12           # how many past messages it keeps in context
STREAM_SPEECH = True         # start speaking the first sentence while the rest is generated

# --- Intent router (instant commands, no LLM) ---------------------------------
SEMANTIC_ROUTER = True       # understands varied phrasing ("kill the browser"). Needs: pip install fastembed
EMBED_MODEL = "BAAI/bge-small-en-v1.5"
ROUTER_THRESHOLD = 0.82      # how sure it must be to act. Tune with:  python router.py "your phrase"
ROUTER_MARGIN = 0.04         # must beat the closest "just chatting" example by this much

# --- Ears -------------------------------------------------------------------
WAKE_WORD_MODEL = "hey_jarvis"   # built into openWakeWord, just say "Hey Jarvis"
WAKE_THRESHOLD = 0.5             # raise if it triggers randomly, lower if it ignores you
WHISPER_MODEL = "small.en"       # "base.en" = faster, "medium.en" = more accurate
WHISPER_DEVICE = "cpu"           # keep the GPU free for the LLM
SILENCE_SECONDS = 1.0            # pause length that means "I'm done talking"
MAX_RECORD_SECONDS = 25
FOLLOWUP_SECONDS = 7             # after it replies, you can keep talking without the wake word

# --- Voice ------------------------------------------------------------------
TTS_ENGINE = "pyttsx3"           # "pyttsx3" (built-in Windows voices) or "piper" (much better, see README)
PYTTSX3_VOICE_HINT = "George"    # picks a Windows voice whose name contains this (e.g. "George", "Hazel", "David")
PYTTSX3_RATE = 185
PIPER_MODEL_PATH = "voices/en_GB-alan-medium.onnx"

# --- Memory -----------------------------------------------------------------
DB_PATH = "jarvis_memory.db"
