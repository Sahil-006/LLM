"""Futuristic terminal HUD."""
import time

from rich.align import Align
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

console = Console()
CYAN, GOLD, RED, DIM = "bold #00e5ff", "bold #ffb300", "bold #ff1744", "#4a6572"

REACTOR = r"""
        ▄▄████████▄▄
      ▄██▀▀  ▄▄  ▀▀██▄
     ██▀  ▄██████▄  ▀██
    ██   ██▀ ▄▄ ▀██   ██
    ██   ██  ██  ██   ██
    ██   ██▄ ▀▀ ▄██   ██
     ██▄  ▀██████▀  ▄██
      ▀██▄▄  ▀▀  ▄▄██▀
        ▀▀████████▀▀
"""

STATES = {
    "standby":   ("◉ STANDBY", DIM, "say 'Hey Jarvis'"),
    "listening": ("◉ LISTENING", CYAN, ""),
    "thinking":  ("◉ PROCESSING", GOLD, ""),
    "speaking":  ("◉ SPEAKING", CYAN, ""),
}


def boot_banner(name: str):
    console.clear()
    console.print(Align.center(Text(REACTOR, style=CYAN)))
    console.print(Align.center(Text(f"{name.upper()}  ·  PERSONAL INTELLIGENCE SYSTEM", style=CYAN)))
    console.print(Align.center(Text("offline · private · local", style=DIM)))
    console.print()


def boot_step(label: str, fn):
    """Run a startup step with a status line, return its result."""
    with console.status(Text(f"  {label}...", style=DIM), spinner="dots12", spinner_style="#00e5ff"):
        start = time.time()
        result = fn()
    console.print(Text.assemble(("  ▸ ", CYAN), (f"{label:<34}", "white"),
                                ("ONLINE", "bold #00e676"), (f"  {time.time() - start:.1f}s", DIM)))
    return result


def state(name: str):
    label, style, hint = STATES[name]
    console.print(Text.assemble(("\n  " + label, style), (f"   {hint}" if hint else "", DIM)))


def user(text: str):
    console.print(Text.assemble(("  YOU ▸ ", GOLD), (text, "white")))


def assistant(name: str, text: str):
    console.print(Panel(Text(text, style="white"), title=Text(name.upper(), style=CYAN),
                        title_align="left", border_style="#00e5ff", padding=(0, 2)))


def action(name: str, args: dict):
    if name == "bluff_check":
        console.print(Text("  ⚠ claimed an action without doing it, making it retry", style=GOLD))
        return
    arg = ", ".join(f"{k}={v}" for k, v in args.items())
    console.print(Text(f"  ⚙ {name}({arg})", style=DIM))


def error(text: str):
    console.print(Text(f"  ✖ {text}", style=RED))


def stats(seconds: float, prompt_tokens: int, out_tokens: int, thinking_chars: int):
    rate = out_tokens / seconds if seconds else 0
    warn = f"  ⚠ model thought for {thinking_chars} chars" if thinking_chars else ""
    console.print(Text(f"  ⏱ {seconds:.1f}s · in {prompt_tokens} tok · out {out_tokens} tok · {rate:.0f} tok/s{warn}",
                       style=DIM))


def fast(seconds: float):
    console.print(Text(f"  ⚡ instant · {seconds * 1000:.0f} ms", style="bold #00e676"))
