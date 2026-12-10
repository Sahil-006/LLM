"""
JARVIS: fully local personal assistant.

    python jarvis.py           # voice mode ("Hey Jarvis")
    python jarvis.py --text    # keyboard mode, handy for testing

How a request flows:
    you -> router (instant: patterns + semantic intents) -> done
                \\-> no match -> LLM (only the tools it needs, streamed speech)
"""
import argparse
import re
import sys
import threading
import time

import config as cfg
import hud
import tools
from brain import Brain
from memory import Memory
from router import Router, greeting

SLEEP_PHRASES = re.compile(r"\b(that'?s all|go to sleep|never ?mind|that'?s it|stand by)\b", re.I)
YES = re.compile(r"\b(yes|yeah|yep|sure|do it|go ahead|confirm|proceed|affirmative|okay|ok)\b", re.I)


def chime():
    try:
        import winsound
        winsound.Beep(1046, 90)
        winsound.Beep(1568, 110)
    except Exception:
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", action="store_true", help="type instead of speaking")
    args = ap.parse_args()

    hud.boot_banner(cfg.ASSISTANT_NAME)
    memory = hud.boot_step("Memory core", lambda: Memory(cfg.DB_PATH))
    brain = Brain(cfg, memory)
    try:
        hud.boot_step(f"Neural core [{cfg.LLM_MODEL}]", brain.check)
    except RuntimeError as e:
        hud.error(str(e))
        sys.exit(1)
    router = hud.boot_step("Intent router", lambda: Router(cfg, on_action=hud.action))

    voice = ears = None
    if not args.text:
        from voice import Voice
        from ears import Ears
        voice = hud.boot_step("Voice synthesis", lambda: Voice(cfg))
        ears = hud.boot_step("Audio sensors + wake word", lambda: Ears(cfg))

    # Load the model in the background so the greeting is instant
    threading.Thread(target=brain.warmup, daemon=True).start()

    def speak(text):
        hud.assistant(cfg.ASSISTANT_NAME, text)
        if voice:
            hud.state("speaking")
            voice.say(text)

    def confirm(question: str) -> bool:
        if ears:
            speak(question)
            hud.state("listening")
            answer = ears.listen(start_timeout=6) or ""
            hud.user(answer or "(no answer)")
        else:
            hud.assistant(cfg.ASSISTANT_NAME, question)
            answer = input("  YOU ▸ ")
        return bool(YES.search(answer))

    tools.MEMORY = memory
    tools.SPEAK = speak

    def handle(text: str):
        # 1) Fast path: instant, deterministic, can't bluff
        t0 = time.time()
        try:
            reply = router.handle(text, confirm)
        except Exception as e:
            hud.error(f"Router error: {e}")
            reply = None
        if reply is not None:
            hud.fast(time.time() - t0)
            brain.record(text, reply)
            speak(reply)
            return

        # 2) LLM: conversation, advice, anything unusual
        hud.state("thinking")
        hint = router.hint(text)
        try:
            if voice and cfg.STREAM_SPEECH:
                reply = brain.respond(text, confirm, on_tool=hud.action, on_stats=hud.stats,
                                      on_sentence=voice.say_async, tool_names=hint)
                hud.assistant(cfg.ASSISTANT_NAME, reply)
                voice.wait()
            else:
                reply = brain.respond(text, confirm, on_tool=hud.action, on_stats=hud.stats, tool_names=hint)
                speak(reply)
        except Exception as e:
            hud.error(f"Brain error: {e}")
            speak("Something went wrong in my head just now. Mind trying that again?")

    speak(greeting(cfg.USER_NAME))

    try:
        if args.text:
            while True:
                text = input("\n  YOU ▸ ").strip()
                if text.lower() in ("exit", "quit"):
                    break
                if text:
                    handle(text)
        else:
            while True:
                hud.state("standby")
                ears.wait_for_wake_word()
                chime()
                timeout = 6
                # Conversation mode: keep listening for follow-ups without the wake word
                while True:
                    hud.state("listening")
                    text = ears.listen(start_timeout=timeout)
                    if not text:
                        break
                    hud.user(text)
                    if SLEEP_PHRASES.search(text):
                        speak("Standing by.")
                        break
                    handle(text)
                    timeout = cfg.FOLLOWUP_SECONDS
    except KeyboardInterrupt:
        pass
    hud.console.print("\n  [#4a6572]Powering down.[/]\n")


if __name__ == "__main__":
    main()
