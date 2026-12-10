"""Ears: wake word ("Hey Jarvis") + speech-to-text with Whisper. Fully offline."""
import time
from collections import deque

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000
CHUNK = 1280            # 80 ms, what openWakeWord expects
CHUNK_SEC = CHUNK / SAMPLE_RATE


class Ears:
    def __init__(self, cfg):
        self.cfg = cfg
        self._load_whisper()
        self._load_wakeword()
        self.threshold = self._calibrate()

    def _load_whisper(self):
        from faster_whisper import WhisperModel
        device = self.cfg.WHISPER_DEVICE
        if device in ("auto", "cuda"):
            try:
                self.whisper = WhisperModel(self.cfg.WHISPER_MODEL, device="cuda", compute_type="float16")
                self.device = "cuda"
                return
            except Exception:
                if device == "cuda":
                    raise
        self.whisper = WhisperModel(self.cfg.WHISPER_MODEL, device="cpu", compute_type="int8")
        self.device = "cpu"

    def _load_wakeword(self):
        from openwakeword.model import Model
        from openwakeword.utils import download_models
        download_models()  # one-time, small files
        self.wake = Model(wakeword_models=[self.cfg.WAKE_WORD_MODEL], inference_framework="onnx")

    def _stream(self):
        return sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=CHUNK)

    def _calibrate(self) -> float:
        """Measure room noise for 1 second so silence detection works in your room."""
        with self._stream() as s:
            levels = []
            for _ in range(int(1 / CHUNK_SEC)):
                data, _ = s.read(CHUNK)
                a = data[:, 0].astype(np.float32) / 32768.0
                levels.append(np.sqrt(np.mean(a ** 2)))
        return max(0.012, float(np.median(levels)) * 3.0)

    def wait_for_wake_word(self) -> None:
        self.wake.reset()
        with self._stream() as s:
            while True:
                data, _ = s.read(CHUNK)
                scores = self.wake.predict(data[:, 0])
                if max(scores.values()) >= self.cfg.WAKE_THRESHOLD:
                    self.wake.reset()
                    return

    def record(self, start_timeout: float):
        """Record one utterance. Returns float32 audio, or None if nobody spoke in time."""
        frames, pre = [], deque(maxlen=6)  # keep ~0.5s before speech so first word isn't clipped
        started, silent, t0 = False, 0.0, time.time()
        with self._stream() as s:
            while True:
                data, _ = s.read(CHUNK)
                a = data[:, 0].astype(np.float32) / 32768.0
                loud = np.sqrt(np.mean(a ** 2)) > self.threshold
                if not started:
                    pre.append(a)
                    if loud:
                        started = True
                        frames.extend(pre)
                    elif time.time() - t0 > start_timeout:
                        return None
                else:
                    frames.append(a)
                    silent = 0.0 if loud else silent + CHUNK_SEC
                    if silent >= self.cfg.SILENCE_SECONDS or len(frames) * CHUNK_SEC > self.cfg.MAX_RECORD_SECONDS:
                        break
        return np.concatenate(frames)

    def transcribe(self, audio) -> str:
        segments, _ = self.whisper.transcribe(audio, language="en", beam_size=5, vad_filter=True)
        return " ".join(seg.text.strip() for seg in segments).strip()

    def listen(self, start_timeout: float) -> str | None:
        audio = self.record(start_timeout)
        return None if audio is None else self.transcribe(audio)
