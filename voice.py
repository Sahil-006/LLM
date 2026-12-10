"""Voice: offline text-to-speech. Piper (natural) or Windows built-in voices (pyttsx3).

All speech runs on one background thread with a queue, so the brain can hand over
sentences while it's still generating the rest (streaming = faster replies).
"""
import io
import queue
import re
import threading
import wave

import numpy as np


def clean_for_speech(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"https?://\S+", "the link", text)
    text = re.sub(r"[*_#`>|~]", "", text)
    text = re.sub(r"[^\x00-ɏ\s.,!?;:'\"()’—-]", "", text)  # drop emojis
    return re.sub(r"\s+", " ", text).strip()


class Voice:
    def __init__(self, cfg):
        self.cfg = cfg
        self.engine = cfg.TTS_ENGINE
        self.piper = None
        self.voice_id = None
        if self.engine == "piper":
            try:
                from piper import PiperVoice
                self.piper = PiperVoice.load(cfg.PIPER_MODEL_PATH)
            except Exception as e:
                print(f"  [voice] Piper unavailable ({e}), falling back to Windows voices.")
                self.engine = "pyttsx3"
        self.q: queue.Queue = queue.Queue()
        ready = threading.Event()
        threading.Thread(target=self._worker, args=(ready,), daemon=True).start()
        ready.wait(10)

    # ------------------------------------------------------------- public
    def say_async(self, text: str) -> None:
        """Queue a sentence and return immediately."""
        text = clean_for_speech(text)
        if text:
            self.q.put(text)

    def wait(self) -> None:
        """Block until everything queued has been spoken."""
        self.q.join()

    def say(self, text: str) -> None:
        self.say_async(text)
        self.wait()

    # ------------------------------------------------------------ worker
    def _worker(self, ready):
        try:
            import comtypes          # Windows voices need COM set up on this thread
            comtypes.CoInitialize()
        except Exception:
            pass
        if self.engine == "pyttsx3":
            import pyttsx3
            eng = pyttsx3.init()
            for v in eng.getProperty("voices"):
                if self.cfg.PYTTSX3_VOICE_HINT.lower() in v.name.lower():
                    self.voice_id = v.id
                    break
            eng.stop()
        ready.set()
        while True:
            text = self.q.get()
            try:
                self._say_piper(text) if self.engine == "piper" else self._say_pyttsx3(text)
            except Exception as e:
                print(f"  [voice] error: {e}")
            finally:
                self.q.task_done()

    def _say_pyttsx3(self, text):
        import pyttsx3
        eng = pyttsx3.init()          # fresh engine per sentence avoids a known pyttsx3 hang
        if self.voice_id:
            eng.setProperty("voice", self.voice_id)
        eng.setProperty("rate", self.cfg.PYTTSX3_RATE)
        eng.say(text)
        eng.runAndWait()
        eng.stop()

    def _say_piper(self, text):
        import sounddevice as sd
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            if hasattr(self.piper, "synthesize_wav"):   # piper-tts >= 1.3
                self.piper.synthesize_wav(text, wf)
            else:                                       # older piper-tts
                self.piper.synthesize(text, wf)
        buf.seek(0)
        with wave.open(buf, "rb") as wf:
            rate = wf.getframerate()
            audio = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
        sd.play(audio, rate)
        sd.wait()
