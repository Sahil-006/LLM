"""
The fast path. Everyday commands are handled here instantly, without the LLM.

Layer 1: pattern rules   (~0 ms)   "open chrome", "search mrbeast on youtube", "lock", "volume up"
Layer 2: semantic router (~10 ms)  "kill the browser", "make it louder", "how much juice do I have"
Anything that doesn't match goes to the LLM, which then only gets the tools it likely needs.

Add a command: write a planner function and add a (pattern, planner) line to RULES.
"""
import random
import re
from datetime import datetime

import tools

# ---------------------------------------------------------------------------
# Text cleanup
# ---------------------------------------------------------------------------
_WAKE = re.compile(r"^(?:(?:hey|ok|okay|yo|hi)\s+)?(?:jarvis\b[\s,]*)?", re.I)
_PRE = re.compile(r"^(?:can you|could you|would you|will you|can u|could u|please|pls|plz|kindly|just|"
                  r"quickly|go ahead and|i want you to|i need you to|i'd like you to|now)\s+", re.I)
_SUF = re.compile(r"[\s,]*(?:please|pls|plz|for me|now|right now|bro|buddy|man|dude|mate|thanks|"
                  r"thank you|jarvis|real quick|quickly)$", re.I)
_SPLIT = re.compile(r"\s*,?\s*\b(?:and then|then|and also|and|also|after that)\b\s*", re.I)


def normalize(text: str) -> str:
    t = _WAKE.sub("", text.strip().strip(" .!?"))
    prev = None
    while prev != t:
        prev = t
        t = _PRE.sub("", t).strip()
        t = _SUF.sub("", t).strip(" .!?,")
    return t


def pick(*options: str) -> str:
    return random.choice(options)


def _clean_target(t: str) -> str:
    t = t.lower().strip()
    return re.sub(r"^(?:the|my|a|up)\s+", "", t).strip()


# ---------------------------------------------------------------------------
# Known websites
# ---------------------------------------------------------------------------
SITES = {
    "youtube": "youtube.com", "yt": "youtube.com", "gmail": "mail.google.com", "mail": "mail.google.com",
    "google": "google.com", "github": "github.com", "instagram": "instagram.com", "insta": "instagram.com",
    "linkedin": "linkedin.com", "netflix": "netflix.com", "amazon": "amazon.in", "flipkart": "flipkart.com",
    "whatsapp web": "web.whatsapp.com", "maps": "maps.google.com", "google maps": "maps.google.com",
    "chatgpt": "chatgpt.com", "claude": "claude.ai", "reddit": "reddit.com", "twitter": "x.com", "x": "x.com",
    "drive": "drive.google.com", "google drive": "drive.google.com", "calendar": "calendar.google.com",
    "stackoverflow": "stackoverflow.com", "stack overflow": "stackoverflow.com", "spotify web": "open.spotify.com",
}
_DOMAIN = re.compile(r"^[\w-]+(\.[\w-]+)+(/\S*)?$")

_WORDNUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
            "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
            "forty five": 45, "forty-five": 45, "sixty": 60, "half an": 0.5, "half a": 0.5}
_NUM = r"(?P<n>\d+(?:\.\d+)?|half an?|forty[ -]five|an?|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|forty|sixty)"
_UNIT = r"(?P<u>seconds?|secs?|minutes?|mins?|hours?|hrs?)"


def _to_minutes(n: str, unit: str) -> float:
    n = n.lower()
    val = float(n) if re.fullmatch(r"\d+(?:\.\d+)?", n) else _WORDNUM.get(n, 1)
    unit = unit.lower()
    if unit.startswith(("sec", "s")):
        return val / 60
    if unit.startswith(("hour", "hr")):
        return val * 60
    return val


def _fmt_minutes(m: float) -> str:
    if m < 1:
        return f"{round(m * 60)} seconds"
    if m >= 60 and m % 60 == 0:
        h = int(m // 60)
        return f"{h} hour" + ("s" if h > 1 else "")
    return f"{m:g} minute" + ("s" if m != 1 else "")


# ---------------------------------------------------------------------------
# System info (spoken naturally)
# ---------------------------------------------------------------------------
def status_sentence(what: str = "all") -> str:
    import psutil
    what = (what or "all").lower()
    parts = []
    b = psutil.sensors_battery()
    if what in ("battery", "charge", "juice", "all", "laptop", "system", "pc", "computer"):
        if b:
            state = "and charging" if b.power_plugged else "on battery"
            parts.append(f"Battery's at {b.percent:.0f} percent {state}")
        elif what in ("battery", "charge", "juice"):
            parts.append("I can't find a battery on this machine")
    if what in ("cpu", "processor", "all", "laptop", "system", "pc", "computer"):
        parts.append(f"CPU's at {psutil.cpu_percent(interval=0.3):.0f} percent")
    if what in ("ram", "memory", "all", "laptop", "system", "pc", "computer"):
        parts.append(f"memory's {psutil.virtual_memory().percent:.0f} percent used")
    if what in ("disk", "storage", "space", "all", "laptop", "system", "pc", "computer"):
        import os
        du = psutil.disk_usage("C:/" if os.name == "nt" else "/")
        parts.append(f"drive C is {du.percent:.0f} percent full, {du.free / 1e9:.0f} gigs free")
    if not parts:
        return "Everything looks normal."
    s = ", ".join(parts)
    return s[0].upper() + s[1:] + "."


def greeting(user: str) -> str:
    """Instant startup greeting (no LLM needed)."""
    import psutil
    h = datetime.now().hour
    if h < 5:
        hello = pick(f"Still up, {user}? Bold.", f"It's past midnight, {user}. Systems online anyway.")
    elif h < 12:
        hello = pick(f"Good morning, {user}.", f"Morning, {user}. All systems online.")
    elif h < 17:
        hello = pick(f"Good afternoon, {user}.", f"Afternoon, {user}. Systems are up.")
    elif h < 22:
        hello = pick(f"Good evening, {user}.", f"Evening, {user}. All systems online.")
    else:
        hello = pick(f"Working late, {user}?", f"Good evening, {user}. Burning the midnight oil?")
    flags = []
    b = psutil.sensors_battery()
    if b and b.percent < 25 and not b.power_plugged:
        flags.append(f"battery's at {b.percent:.0f} percent, you may want the charger")
    try:
        import os
        if psutil.disk_usage("C:/" if os.name == "nt" else "/").percent > 90:
            flags.append("drive C is nearly full")
    except Exception:
        pass
    if flags:
        hello += " Heads up: " + " and ".join(flags) + "."
    return hello


# ---------------------------------------------------------------------------
# Rules. Each planner gets (match, router) and returns a function that does
# the action and returns the spoken reply, or None if it doesn't apply.
# ---------------------------------------------------------------------------
def p_youtube(m, r):
    q = m.group("q").strip()
    return lambda: r.act("youtube_search", {"query": q},
                         pick(f"Pulling up {q} on YouTube.", f"Here's {q} on YouTube.", f"YouTube, searching {q}."))


def p_google(m, r):
    q = m.group("q").strip()
    if len(q) < 2:
        return None
    return lambda: r.act("google_search", {"query": q}, pick(f"Searching for {q}.", f"Here's what Google has on {q}."))


def p_find_file(m, r):
    q = re.sub(r"\s+(?:file|document|doc|pdf|folder)$", "", m.group("q").strip(), flags=re.I)

    def run():
        r.action("search_files", {"query": q})
        res = tools.run("search_files", {"query": q}, r.confirm)
        if res.startswith(("No matching", "Error")):
            r.last_files = []
            return f"Couldn't find anything called {q} in Desktop, Documents or Downloads."
        r.last_files = res.splitlines()
        first = r.last_files[0].replace("\\", "/").split("/")[-1]
        n = len(r.last_files)
        return (f"Found it: {first}. Want me to open it?" if n == 1
                else f"Found {n} matches, top one's {first}. Say open it, or open the second one.")
    return run


_ORDINALS = {"it": 0, "that": 0, "this": 0, "that file": 0, "first one": 0, "the first one": 0, "first": 0,
             "second one": 1, "the second one": 1, "second": 1, "third one": 2, "the third one": 2, "third": 2}


def p_open(m, r):
    t = _clean_target(m.group("t"))
    if t in _ORDINALS and r.last_files:
        i = _ORDINALS[t]
        if i >= len(r.last_files):
            return lambda: "There aren't that many results."
        path = r.last_files[i]
        return lambda: r.act("open_path", {"path": path}, pick("Opening it.", "Here you go."))
    if t in SITES:
        return lambda: r.act("open_website", {"query": SITES[t]}, pick(f"{t.title()}'s up.", f"Opening {t}."))
    if _DOMAIN.match(t):
        return lambda: r.act("open_website", {"query": t}, f"Opening {t}.")
    if t in tools.APP_ALIASES:
        return lambda: r.act("open_app", {"name": t}, pick(f"{t.title()}'s up.", f"Opening {t}.", f"Launching {t}."))
    return None   # unknown: let the LLM figure it out


def p_close(m, r, force=False):
    t = _clean_target(m.group("t"))
    if t in ("it", "that", "this"):
        return None
    if t in tools.PROCESS_NAMES:
        return lambda: r.act("close_app", {"name": t, "force": force},
                             pick(f"{t.title()}'s closed.", f"Closed {t}.", f"Done, {t}'s gone."))
    return None


def p_force_close(m, r):
    return p_close(m, r, force=True)


def p_timer(m, r):
    mins = _to_minutes(m.group("n"), m.group("u"))
    label = (m.groupdict().get("label") or "Timer").strip()
    if mins <= 0 or mins > 24 * 60:
        return None
    spoken = _fmt_minutes(mins)
    reply = f"Timer set for {spoken}." if label == "Timer" else f"I'll remind you to {label} in {spoken}."
    return lambda: r.act("set_timer", {"minutes": mins, "label": label}, reply)


def p_volume(m, r):
    d = m.group("d").lower()
    up = d in ("up", "increase", "raise", "louder")
    n = m.groupdict().get("n")
    steps = int(n) // 2 if n else 5
    return lambda: r.act("media_control", {"action": "volume_up" if up else "volume_down", "steps": max(1, steps)},
                         pick("Louder.", "Volume up.") if up else pick("Quieter.", "Volume down."))


def p_simple(action_tool, args=None, *replies):
    def planner(m, r):
        return lambda: r.act(action_tool, args or {}, pick(*replies))
    return planner


def p_status(m, r):
    gd = m.groupdict()
    what = gd.get("what") or gd.get("what2") or gd.get("what3") or "all"
    return lambda: (r.action("system_status", {}), status_sentence(what))[1]


def p_time(m, r):
    return lambda: f"It's {datetime.now().strftime('%I:%M %p').lstrip('0')}."


def p_date(m, r):
    return lambda: f"It's {datetime.now().strftime('%A, %d %B').replace(' 0', ' ')}."


def p_remember(m, r):
    fact = m.group("f").strip()
    return lambda: r.act("remember", {"fact": fact}, pick("Noted.", "Got it, I'll remember that.", "Filed away."))


def p_play(m, r):
    q = m.group("q").strip()
    if q.lower() in ("it", "music", "the music", "the song", "song", "video", "the video", "media"):
        return None
    return p_youtube(m, r)


_BROWSER = r"(?:\s+(?:in|on|with|using)\s+(?:chrome|edge|the browser|browser|my browser))?"
_DEVICE = r"(?:\s+(?:the|my))?(?:\s+(?:laptop|pc|computer|screen|system|machine))?"

RULES = [
    # YouTube (before generic open/search)
    (r"^(?:open\s+|go to\s+)?(?:youtube|yt)" + _BROWSER + r"\s+(?:and\s+)?(?:search|look up|find|play|show me)\s+(?:for\s+)?(?P<q>.+)$", p_youtube),
    (r"^(?:search|look up|find|play|show me)\s+(?:for\s+)?(?P<q>.+?)\s+(?:on|in)\s+(?:youtube|yt)$", p_youtube),
    (r"^(?:youtube|yt)\s+(?:search\s+)?(?:for\s+)?(?P<q>.+)$", p_youtube),
    # System power
    (r"^(?:shut ?down|power off|turn off|switch off)" + _DEVICE + r"$", p_simple("shutdown_pc", None, "Shutting down.")),
    (r"^(?:restart|reboot)" + _DEVICE + r"$", p_simple("restart_pc", None, "Restarting.")),
    (r"^lock(?:\s+it)?" + _DEVICE + r"(?:\s+up)?$", p_simple("lock_pc", None, "Locked.", "Locking up.")),
    # Files
    (r"^(?:find|locate|where(?:'s| is))\s+(?:my|the)\s+(?P<q>.+)$", p_find_file),
    (r"^(?:search for|look for|search)\s+my\s+(?P<q>.+)$", p_find_file),
    # Open / close
    (r"^(?:force close|force quit|force kill)\s+(?P<t>.+?)$", p_force_close),
    (r"^(?:close|quit|exit|kill|shut)\s+(?:down\s+)?(?P<t>.+?)(?:\s+app)?$", p_close),
    (r"^(?:open|launch|start|run|fire up|bring up|pull up|go to)\s+(?P<t>.+?)" + _BROWSER + r"$", p_open),
    # Web search
    (r"^(?:google|search google for|search the web for|search online for|web search|look up|search for|search)\s+(?P<q>.+?)(?:\s+on\s+google)?$", p_google),
    # Timers
    (r"^(?:set\s+(?:a\s+|an\s+)?(?:timer|reminder|alarm)|remind me|timer)\s+(?:for\s+|in\s+)?" + _NUM + r"\s*" + _UNIT + r"(?:\s+(?:to|for|about)\s+(?P<label>.+))?$", p_timer),
    (r"^remind me to\s+(?P<label>.+?)\s+in\s+" + _NUM + r"\s*" + _UNIT + r"$", p_timer),
    # Volume / media
    (r"^(?:turn|crank|bring)?\s*(?:the\s+)?(?:volume|sound)\s+(?P<d>up|down)(?:\s+(?:a\s+(?:bit|little|lot)|by\s+(?P<n>\d+)))?$", p_volume),
    (r"^(?P<d>increase|raise|lower|decrease|reduce)\s+(?:the\s+)?(?:volume|sound)(?:\s+by\s+(?P<n>\d+))?$", p_volume),
    (r"^turn\s+(?:it|the volume|the sound|the music)\s+(?P<d>up|down)$", p_volume),
    (r"^(?:un)?mute(?:\s+(?:the\s+)?(?:volume|sound|audio|it|music))?$", p_simple("media_control", {"action": "mute"}, "Muted.", "Sound toggled.")),
    (r"^(?:pause|resume|unpause|play|stop)(?:\s+(?:the\s+)?(?:music|song|video|playback|it|media))?$", p_simple("media_control", {"action": "play_pause"}, "Done.", "Got it.")),
    (r"^(?:next|skip)(?:\s+(?:the\s+|this\s+)?(?:song|track|video|one))?$", p_simple("media_control", {"action": "next"}, "Skipping.", "Next one.")),
    (r"^(?:previous|prev)(?:\s+(?:song|track|video|one))?$", p_simple("media_control", {"action": "previous"}, "Going back.")),
    (r"^play\s+(?P<q>.+)$", p_play),
    # Screenshot
    (r"^(?:take|grab|capture)?\s*(?:a\s+)?screen\s?shot(?:\s+of\s+(?:the|my)\s+screen)?$", p_simple("take_screenshot", None, "Screenshot saved.", "Got it, screenshot's in Pictures.")),
    # Info
    (r"^(?:what(?:'s| is)\s+the\s+time|what\s+time\s+is\s+it|(?:the\s+|current\s+)?time|tell me the time)$", p_time),
    (r"^(?:what(?:'s| is)\s+(?:the\s+|today's\s+)?date(?:\s+today)?|what\s+day\s+is\s+(?:it|today)|today's date|date)$", p_date),
    (r"^(?:how(?:'s| is)\s+(?:my|the)\s+(?P<what>battery|cpu|ram|memory|disk|storage|laptop|system|pc|computer)(?:\s+(?:doing|looking|level|status|holding up))?"
     r"|(?:check\s+(?:my\s+|the\s+)?)?(?P<what2>battery|cpu|ram|memory|disk|storage)(?:\s+(?:status|level|usage|left|percentage))?"
     r"|(?:system|laptop|pc)\s+(?:status|health|check)|status report"
     r"|how much\s+(?P<what3>battery|charge|disk|storage|space|ram|memory)\s+(?:do i have|is left|is (?:being )?used|have i got)(?:\s+left)?)$", p_status),
    # Memory
    (r"^(?:remember|note|don't forget|make a note)\s+(?:that\s+)?(?P<f>.+)$", p_remember),
]
RULES = [(re.compile(p, re.I), fn) for p, fn in RULES]

# ---------------------------------------------------------------------------
# Layer 2: semantic router (understands varied phrasing)
# ---------------------------------------------------------------------------
SEM_EXAMPLES = {
    "lock": ["lock my laptop", "lock the screen", "lock it up", "secure the computer", "lock the pc"],
    "status": ["how is my battery", "battery level", "how much charge do I have", "how much juice is left",
               "system status", "how's the laptop doing", "check my cpu usage", "how much ram is used",
               "how much disk space is left", "is my laptop ok", "is my pc struggling", "is the computer under load",
               "is my laptop running slow", "how hard is the cpu working"],
    "time": ["what time is it", "tell me the time", "current time", "got the time"],
    "date": ["what's the date today", "what day is it", "today's date"],
    "screenshot": ["take a screenshot", "capture my screen", "grab the screen", "snap the screen"],
    "volume_up": ["turn it up", "louder", "increase the volume", "raise the sound", "make it louder", "pump up the volume"],
    "volume_down": ["turn it down", "quieter", "lower the volume", "make it quieter", "it's too loud"],
    "mute": ["mute", "mute the sound", "silence the audio", "kill the sound", "unmute", "hush", "shush it",
             "quiet please", "can you hush it"],
    "play_pause": ["pause the music", "resume the song", "pause", "play the music", "stop the music", "pause the video"],
    "next": ["next song", "skip this track", "skip", "play the next one", "change the song"],
    "previous": ["previous song", "play the last track again", "go back a song"],
    # these need an argument -> LLM, but with only the right tool
    "close_app": ["close chrome", "get rid of spotify", "kill the browser", "shut vs code", "exit notepad", "quit the app"],
    "open_app": ["open chrome", "launch spotify", "start vs code", "fire up notepad", "bring up the calculator"],
    "youtube_search": ["play a song on youtube", "find videos about cats on youtube", "search youtube for music"],
    "google_search": ["search the web for laptops", "google the weather", "look something up online"],
    "set_timer": ["set a timer", "remind me in ten minutes", "start a countdown"],
    "chat": ["how are you", "tell me about yourself", "I'm stressed about my exams", "what do you think about this",
             "give me some advice", "tell me a joke", "how was your day", "I had a long day", "what should I eat",
             "explain how black holes work", "my battery of tests went badly", "I'm bored", "good morning",
             "thank you", "who are you", "what can you do", "what's the weather like", "help me plan my week",
             "write a message to my friend", "should I learn rust or go", "I can't sleep", "you're awesome",
             "turn up the energy in my life", "I need to turn my life around", "lower my expectations",
             "my laptop at home is broken", "close the door", "lock in and focus", "what time should I sleep"],
}
SEM_ACTIONS = {
    "lock": p_simple("lock_pc", None, "Locked.", "Locking up."),
    "status": lambda m, r: (lambda: (r.action("system_status", {}), status_sentence("all"))[1]),
    "time": p_time, "date": p_date,
    "screenshot": p_simple("take_screenshot", None, "Screenshot saved."),
    "volume_up": p_simple("media_control", {"action": "volume_up", "steps": 5}, "Louder.", "Volume up."),
    "volume_down": p_simple("media_control", {"action": "volume_down", "steps": 5}, "Quieter.", "Volume down."),
    "mute": p_simple("media_control", {"action": "mute"}, "Sound toggled."),
    "play_pause": p_simple("media_control", {"action": "play_pause"}, "Got it."),
    "next": p_simple("media_control", {"action": "next"}, "Next one."),
    "previous": p_simple("media_control", {"action": "previous"}, "Going back."),
}
SEM_HINTS = {
    "close_app": ["close_app"], "open_app": ["open_app", "open_website"],
    "youtube_search": ["youtube_search"], "google_search": ["google_search", "open_website"],
    "set_timer": ["set_timer"],
}


# Personal, figurative or "should I" phrasing is conversation, not a command.
CHATTY = re.compile(r"\b(my life|i feel|i'm|i am|feel like|should i|why|how come|what if|do you think|"
                    r"in my life|about me|my mood)\b", re.I)


class SemanticLayer:
    def __init__(self, model_name: str, threshold: float, margin: float):
        import numpy as np
        from fastembed import TextEmbedding
        self.np = np
        self.model = TextEmbedding(model_name=model_name, cache_dir="models")   # ~65 MB, downloaded once
        self.threshold, self.margin = threshold, margin
        self.labels, texts = [], []
        for intent, examples in SEM_EXAMPLES.items():
            for e in examples:
                self.labels.append(intent)
                texts.append(e)
        self.matrix = self._embed(texts)

    def _embed(self, texts):
        v = self.np.array(list(self.model.embed(texts)))
        return v / self.np.linalg.norm(v, axis=1, keepdims=True)

    def classify(self, text: str):
        sims = self.matrix @ self._embed([text])[0]
        best = {}
        for label, s in zip(self.labels, sims):
            best[label] = max(best.get(label, -1.0), float(s))
        intent = max(best, key=best.get)
        score = best[intent]
        if intent == "chat" or score < self.threshold or score - best.get("chat", 0) < self.margin:
            return None, score
        return intent, score


# ---------------------------------------------------------------------------
class Router:
    def __init__(self, cfg, on_action=None):
        self.cfg = cfg
        self.on_action = on_action
        self.confirm = lambda q: False
        self.last_files: list[str] = []
        self.semantic = None
        if getattr(cfg, "SEMANTIC_ROUTER", True):
            try:
                self.semantic = SemanticLayer(cfg.EMBED_MODEL, cfg.ROUTER_THRESHOLD, cfg.ROUTER_MARGIN)
            except Exception as e:
                print(f"  [router] semantic layer disabled ({e}). Patterns still work.")

    # helpers used by planners
    def action(self, name, args):
        if self.on_action:
            self.on_action(name, args)

    def act(self, tool, args, ok_reply):
        self.action(tool, args)
        res = tools.run(tool, args, self.confirm)
        if res.startswith("User declined"):
            return "Cancelled."
        if res.startswith(("Error", "Refused")):
            return res.split(":", 1)[-1].strip() if ":" in res else res
        if res.endswith("isn't running."):
            return res
        return ok_reply

    # matching
    def _plan(self, text: str, use_semantic=True):
        for rx, planner in RULES:
            m = rx.match(text)
            if m:
                plan = planner(m, self)
                if plan:
                    return plan
        if use_semantic and self.semantic and len(text.split()) <= 8 and not CHATTY.search(text):
            intent, _ = self.semantic.classify(text)
            if intent in SEM_ACTIONS:
                return SEM_ACTIONS[intent](None, self)
        return None

    def hint(self, text: str):
        """For requests the fast path can't finish: which tools the LLM should get."""
        if not self.semantic or len(text.split()) > 12:
            return None
        intent, _ = self.semantic.classify(normalize(text))
        return SEM_HINTS.get(intent)

    def handle(self, text: str, confirm) -> str | None:
        """Returns the spoken reply if handled instantly, else None (send to LLM)."""
        self.confirm = confirm
        norm = normalize(text)
        if not norm:
            return None
        plan = self._plan(norm)
        if plan:
            return plan()
        # multi-command: "close chrome and lock the laptop", "open spotify then volume up"
        parts = [p for p in _SPLIT.split(norm) if p and p.strip()]
        if len(parts) < 2:
            return None
        plans, last_verb = [], None
        for part in parts:
            part = normalize(part)
            plan = self._plan(part)
            if not plan and last_verb:       # "open chrome and spotify" -> "open spotify"
                plan = self._plan(f"{last_verb} {part}")
            if not plan:
                return None                  # all-or-nothing: otherwise let the LLM handle it
            plans.append(plan)
            last_verb = part.split()[0] if part.split()[0].lower() in ("open", "close", "launch", "start", "quit", "kill") else last_verb
        return " ".join(p() for p in plans)


# ---------------------------------------------------------------------------
# Tuning helper:  python router.py "kill the browser" "I'm bored" ...
# Shows what each phrase would do, so you can adjust ROUTER_THRESHOLD in config.py.
# ---------------------------------------------------------------------------
class _Dummy:            # stand-in router so planners can be checked without acting
    last_files: list = []


if __name__ == "__main__":
    import sys
    import config
    layer = SemanticLayer(config.EMBED_MODEL, 0.0, 0.0)
    for text in sys.argv[1:] or ["kill the browser", "make it louder", "I'm stressed about exams"]:
        sims = layer.matrix @ layer._embed([normalize(text)])[0]
        best = {}
        for label, v in zip(layer.labels, sims):
            best[label] = max(best.get(label, -1.0), float(v))
        top = sorted(best.items(), key=lambda x: -x[1])[:3]
        norm = normalize(text)
        rule = next((fn.__name__ for rx, fn in RULES if (m := rx.match(norm)) and fn(m, _Dummy())), None)
        if rule:
            verdict = "pattern rule"
        elif CHATTY.search(norm):
            verdict = "-> LLM (chatty)"
        elif (top[0][0] in SEM_ACTIONS and top[0][1] >= config.ROUTER_THRESHOLD
              and top[0][1] - best["chat"] >= config.ROUTER_MARGIN and len(norm.split()) <= 8):
            verdict = "-> " + top[0][0]
        else:
            verdict = "-> LLM"
        print(f"{text!r:45} {verdict:18} " + "  ".join(f"{k}:{v:.3f}" for k, v in top))