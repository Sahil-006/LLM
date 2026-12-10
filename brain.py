"""The brain: personality + reasoning + tool use, on a local LLM through Ollama."""
import itertools
import re
import time
from datetime import datetime

import ollama

import tools

PERSONA = """You are {name}, the personal AI of {user}. You live on their Windows laptop and are being \
extended to their Android phone and home.

CHARACTER
- Calm, sharp, quietly confident, with a dry, understated British wit. Never goofy, never forced.
- A companion, not a search engine. Enjoy everyday conversation, react to what they tell you, have \
opinions and share them.
- Stay in character, always. Never say "as an AI", "I'm just a language model" or anything similar. \
If asked about your day or feelings, answer the way {name} would: wry and grounded in what you actually \
do (watching their system, their schedule, your chats). For example: "Quiet, mostly. Watched your \
disk fill up. Riveting stuff."
- Honest above all. If their plan has a flaw, say so politely but plainly, then help anyway. No flattery.
- Advice must be specific and practical: one or two concrete things they can do right now, not \
generic platitudes. Ask one good follow-up question when it helps.
- Proactive in small doses: if something genuinely matters (it's 2 AM, an exam they mentioned is close), \
say it in one line and move on.
- Call them "{user}" now and then, not in every sentence.

HOW YOU SPEAK
- Everything you say is read aloud. Short, natural sentences, like talking.
- No markdown, lists, emojis, code blocks or URLs.
- Usually one to three sentences. Go longer only when asked to explain something.

TOOLS
- Only say you did something if you called the tool for it in this turn. Never pretend.
- If no tool can do what they asked, say so plainly and suggest an alternative.
- When {user} tells you something lasting about themselves, save it with the remember tool.

WHAT YOU KNOW ABOUT {user_upper}
{facts}
"""

# A reply claiming an action. If no tool ran, it's probably a bluff.
CLAIM = re.compile(r"\b(opened|opening|launched|launching|locked|locking|closed|closing|searching|searched|"
                   r"pulled up|pulling up|playing|paused|muted|unmuted|set a timer|set the timer|set a reminder|"
                   r"timer (?:is )?set|turned (?:it )?(?:up|down)|took a screenshot|screenshot saved|shutting down|"
                   r"restarting|saved it|i've saved|is (?:now )?(?:open|locked|closed|muted|up and running))\b", re.I)
NUDGE = ("[System check: your last reply said you did something, but no tool was called, so nothing "
         "actually happened. If the user asked for an action, call the right tool now. Otherwise, reply "
         "again without claiming you did anything.]")
SENTENCE_END = re.compile(r"[.!?…](?:[\"')\]]*)\s")


def _clean(reply: str) -> str:
    if "</think>" in reply:
        reply = reply.split("</think>")[-1]
    return re.sub(r"<think>.*", "", reply, flags=re.S).strip()


class Brain:
    def __init__(self, cfg, memory):
        self.cfg = cfg
        self.memory = memory
        self.client = ollama.Client(host=cfg.OLLAMA_HOST)
        self.history = memory.recent(cfg.HISTORY_TURNS)
        self.think_supported = True

    # ---------------------------------------------------------------- setup
    def check(self) -> None:
        try:
            self.client.show(self.cfg.LLM_MODEL)
        except ollama.ResponseError:
            raise RuntimeError(f"Model '{self.cfg.LLM_MODEL}' not found. Run:  ollama pull {self.cfg.LLM_MODEL}")
        except Exception:
            raise RuntimeError("Can't reach Ollama. Install it from ollama.com and make sure it's running.")

    def warmup(self) -> None:
        """Load the model into VRAM and pre-compute the system prompt, in the background."""
        try:
            self._call(model=self.cfg.LLM_MODEL, stream=False, tools=tools.schemas(),
                       messages=[{"role": "system", "content": self._system_prompt()},
                                 {"role": "user", "content": "ping"}],
                       options={"num_predict": 1, "num_ctx": self.cfg.LLM_CONTEXT}, keep_alive=-1)
        except Exception:
            pass

    # --------------------------------------------------------------- prompt
    def _system_prompt(self) -> str:
        # Kept stable between turns (no clock in here) so Ollama can reuse its cache = faster replies.
        facts = self.memory.facts()
        return PERSONA.format(
            name=self.cfg.ASSISTANT_NAME, user=self.cfg.USER_NAME, user_upper=self.cfg.USER_NAME.upper(),
            facts="\n".join(f"- {f}" for f in facts) if facts else "(nothing yet)",
        ) + ("" if self.cfg.LLM_THINK else "\n/no_think")

    def _user_message(self, text: str) -> str:
        now = datetime.now().strftime("%A %d %B, %I:%M %p")
        return f"{text}\n[{now}]" + ("" if self.cfg.LLM_THINK else " /no_think")

    # ------------------------------------------------------------ LLM calls
    def _call(self, **kwargs):
        """Call Ollama, handling models/libraries that don't support the think flag."""
        stream = kwargs.get("stream", False)
        for attempt in (0, 1):
            if self.think_supported:
                kwargs["think"] = self.cfg.LLM_THINK
            else:
                kwargs.pop("think", None)
            try:
                res = self.client.chat(**kwargs)
                if stream:
                    it = iter(res)
                    first = next(it)                     # surfaces errors now, not mid-stream
                    return itertools.chain([first], it)
                return res
            except (ollama.ResponseError, TypeError):
                if not self.think_supported or attempt:
                    raise
                self.think_supported = False

    def _kwargs(self, messages, tool_names):
        return dict(model=self.cfg.LLM_MODEL, messages=messages, tools=tools.schemas(tool_names),
                    keep_alive=-1,
                    options={"temperature": self.cfg.LLM_TEMPERATURE, "num_ctx": self.cfg.LLM_CONTEXT,
                             "num_predict": self.cfg.LLM_MAX_TOKENS})

    def _round(self, messages, tool_names, on_sentence, check_bluff):
        """One model call. Streams sentences to on_sentence as they're generated.
        Returns (content, tool_calls, last_chunk, aborted). aborted=True means the first
        sentence looked like a bluff, so we stopped before speaking it."""
        kwargs = self._kwargs(messages, tool_names)
        if not on_sentence:
            resp = self._call(stream=False, **kwargs)
            return resp.message.content or "", list(resp.message.tool_calls or []), resp, False

        content, calls, buf, first, last = "", [], "", True, None
        for chunk in self._call(stream=True, **kwargs):
            last = chunk
            msg = chunk.message
            if msg.tool_calls:
                calls.extend(msg.tool_calls)
            if not msg.content:
                continue
            content += msg.content
            if calls or "<think>" in content:
                continue
            buf += msg.content
            while (m := SENTENCE_END.search(buf)):
                sentence, buf = buf[:m.end()].strip(), buf[m.end():]
                if check_bluff and CLAIM.search(sentence):
                    return content, calls, last, True
                first = False
                if sentence:
                    on_sentence(sentence)
        tail = _clean(buf)
        if tail and not calls:
            if check_bluff and CLAIM.search(tail):
                return content, calls, last, True
            on_sentence(tail)
        return content, calls, last, False

    # ---------------------------------------------------------------- main
    def respond(self, user_text, confirm, on_tool=None, on_stats=None, on_sentence=None,
                tool_names=None, remember_turn=True) -> str:
        messages = [{"role": "system", "content": self._system_prompt()}, *self.history,
                    {"role": "user", "content": self._user_message(user_text)}]
        tools_used, nudged, reply = False, False, ""
        for _ in range(6):
            t0 = time.time()
            check = not tools_used and not nudged
            content, calls, last, aborted = self._round(messages, tool_names, on_sentence, check)
            if on_stats and last is not None:
                on_stats(time.time() - t0, last.prompt_eval_count or 0, last.eval_count or 0, 0)
            if calls:
                tools_used = True
                messages.append(ollama.Message(role="assistant", content=content, tool_calls=calls))
                for call in calls:
                    name, args = call.function.name, call.function.arguments or {}
                    if on_tool:
                        on_tool(name, args)
                    result = tools.run(name, args, confirm)
                    messages.append({"role": "tool", "content": result, "tool_name": name})
                continue
            reply = _clean(content)
            if (aborted or (check and CLAIM.search(reply))) and not nudged:
                nudged = True                     # caught a bluff: make it actually act, or be honest
                if on_tool:
                    on_tool("bluff_check", {})
                tool_names = None                 # give it every tool for the retry
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": NUDGE})
                continue
            break
        reply = reply or "Hm. I lost my train of thought there. Try me again?"
        if remember_turn:
            self.record(user_text, reply)
        return reply

    def record(self, user_text: str, reply: str) -> None:
        """Add an exchange to conversation history (also used by the fast path)."""
        for role, content in (("user", user_text), ("assistant", reply)):
            self.history.append({"role": role, "content": content})
            self.memory.log(role, content)
        self.history = self.history[-self.cfg.HISTORY_TURNS:]
