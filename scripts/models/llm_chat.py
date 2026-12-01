#!/usr/bin/env python3
"""llm_chat.py - a terminal client for the LAN model server (SPARK's llama-server).

SPARK (192.168.1.217, RTX Spark N1X) is a model-only host: one llama-server on
:9931 serving DeepSeek-V4.1-Flash (alias deepseek-v4.1-flash) through the
OpenAI /v1/chat/completions and Anthropic /v1/messages APIs, behind a bearer
key. llama.cpp ships no client for a running server (llama-cli loads its own
copy of the model, which cannot fit next to the server), so this is the way
to send it prompts by hand from either host. Stdlib only.

Usage:
  python3 scripts/models/llm_chat.py                  interactive, multi-turn
  python3 scripts/models/llm_chat.py "prompt"         one answer, then exit
  some-cmd | python3 scripts/models/llm_chat.py -     prompt from stdin
  python3 scripts/models/llm_chat.py --health         server + model check

Options:
  --effort N               reasoning effort 1-100 (default: the server's, 50 -
                           the level DeepSeek's makers benchmarked). Thinking is
                           ON by default because code, tool use and multi-step
                           answers need it. It does NOT fix missing facts: this
                           build kept the code/agentic experts, and on 2026-12-01
                           it named the wrong maker of Descent at effort 50, 75
                           and 100 alike (more effort = more time, same miss).
                           Check trivia elsewhere.
  --no-think / --fast      skip reasoning: answers in seconds, least reliable
  --show-thinking          print the reasoning (dimmed) as it streams
  --system TEXT            system prompt (--system-file PATH reads one)
  --max-tokens N           cap the answer length
  --url URL                server (default $RETRO_LLM_URL or http://192.168.1.217:9931)
  --model NAME             model alias (default: whatever the server serves)
  --raw                    print the final JSON response instead of text

Interactive commands:
  /think [on|off|N]  reasoning on/off, or an effort 1-100
  /show              toggle showing the reasoning
  /system TEXT       set the system prompt (empty clears it)
  /reset             forget the conversation
  /save PATH         write the conversation as JSON
  /quit              exit (Ctrl-D works too; Ctrl-C stops the current answer)

The key: $RETRO_LLM_KEY_FILE, else ~/.config/retro-chat-brain/spark-llm.key
(on .132), else ~/.config/llama-server/api-keys (on SPARK). Only its first line
is used and it is never printed or put on a command line.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

DEFAULT_URL = "http://192.168.1.217:9931"
KEY_FILES = ("~/.config/retro-chat-brain/spark-llm.key",
             "~/.config/llama-server/api-keys")


def load_key(explicit=None):
    """First line of the first key file that exists, or "" (server may be open)."""
    for p in ([explicit] if explicit else []) + list(KEY_FILES):
        path = os.path.expanduser(p)
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        return line
    return ""


def build_request(messages, *, model=None, think=False, effort=None,
                  max_tokens=None, stream=True):
    """The /v1/chat/completions body. DeepSeek's template reads enable_thinking
    and reasoning_effort from chat_template_kwargs."""
    kwargs = {"enable_thinking": bool(think)}
    if think and effort is not None:
        kwargs["reasoning_effort"] = int(effort)
    body = {"messages": messages, "stream": stream, "chat_template_kwargs": kwargs}
    if stream:
        body["stream_options"] = {"include_usage": True}
    if model:
        body["model"] = model
    if max_tokens:
        body["max_tokens"] = int(max_tokens)
    return body


def iter_sse(lines):
    """Yield the JSON objects of an OpenAI-style server-sent-event stream."""
    for raw in lines:
        line = raw.decode("utf-8", "replace").strip() if isinstance(raw, bytes) else raw.strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            return
        try:
            yield json.loads(data)
        except ValueError:
            continue


class Client:
    def __init__(self, url, key, timeout=1800):
        self.url = url.rstrip("/")
        self.key = key
        self.timeout = timeout

    def _req(self, path, body=None):
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        data = json.dumps(body).encode() if body is not None else None
        return urllib.request.urlopen(
            urllib.request.Request(self.url + path, data, headers), timeout=self.timeout)

    def get_json(self, path):
        with self._req(path) as r:
            return json.load(r)

    def chat(self, body, on_reasoning=None, on_content=None):
        """Send one request. Streams through the callbacks when body["stream"].
        Returns (content, reasoning, info) where info has timings and the
        seconds to the first token."""
        t0 = time.time()
        first = None
        content, reasoning, timings, final = [], [], {}, None
        with self._req("/v1/chat/completions", body) as r:
            if not body.get("stream"):
                final = json.load(r)
                msg = final["choices"][0]["message"]
                content.append(msg.get("content") or "")
                reasoning.append(msg.get("reasoning_content") or "")
                timings = final.get("timings", {})
            else:
                for ev in iter_sse(r):
                    timings = ev.get("timings", timings)
                    for ch in ev.get("choices", []):
                        delta = ch.get("delta") or {}
                        rc, c = delta.get("reasoning_content"), delta.get("content")
                        if rc:
                            first = first or time.time()
                            reasoning.append(rc)
                            if on_reasoning:
                                on_reasoning(rc)
                        if c:
                            first = first or time.time()
                            content.append(c)
                            if on_content:
                                on_content(c)
        info = {"total_s": time.time() - t0,
                "first_token_s": (first - t0) if first else None,
                "timings": timings, "response": final}
        return "".join(content), "".join(reasoning), info


class Printer:
    """Terminal output: dim reasoning, a one-line spinner when it is hidden."""
    DIM, RST, CLR = "\033[2m", "\033[0m", "\r\033[K"

    def __init__(self, show_thinking, out=None):
        self.show = show_thinking
        self.out = out or sys.stdout
        self.color = self.out.isatty()
        self.waiting = False

    def _dim(self, s):
        return f"{self.DIM}{s}{self.RST}" if self.color else s

    def reasoning(self, text):
        if self.show:
            self.out.write(self._dim(text))
        elif not self.waiting:
            self.out.write(self._dim("(thinking...)"))
            self.waiting = True
        self.out.flush()

    def content(self, text):
        if self.waiting:
            self.out.write(self.CLR if self.color else "\n")
            self.waiting = False
        self.out.write(text)
        self.out.flush()

    def stats(self, info):
        t = info["timings"] or {}
        parts = [f"{info['total_s']:.1f}s"]
        if info["first_token_s"] is not None:
            parts.append(f"first token {info['first_token_s']:.1f}s")
        if t.get("prompt_n"):
            parts.append(f"prompt {t['prompt_n']} tok")
        if t.get("predicted_per_second"):
            parts.append(f"{t['predicted_per_second']:.1f} tok/s")
        self.out.write("\n" + self._dim("[" + ", ".join(parts) + "]") + "\n")
        self.out.flush()


def health(client):
    try:
        h = client.get_json("/health")
    except Exception as e:  # noqa: BLE001 - report any transport error plainly
        print(f"{client.url}: unreachable ({e})")
        return 1
    print(f"{client.url}: health {h.get('status', h)}")
    try:
        models = client.get_json("/v1/models")
        for m in models.get("data", []):
            print(f"  model: {m.get('id')}")
    except urllib.error.HTTPError as e:
        print(f"  /v1/models: HTTP {e.code}" + (" (bad or missing key)" if e.code == 401 else ""))
        return 1
    return 0


class Session:
    def __init__(self, client, args):
        self.client = client
        self.model = args.model
        self.think = args.think
        self.effort = args.effort
        self.max_tokens = args.max_tokens
        self.system = args.system
        self.printer = Printer(args.show_thinking)
        self.history = []

    def messages(self):
        sys_msg = [{"role": "system", "content": self.system}] if self.system else []
        return sys_msg + self.history

    def send(self, prompt, raw=False):
        self.history.append({"role": "user", "content": prompt})
        body = build_request(self.messages(), model=self.model, think=self.think,
                             effort=self.effort, max_tokens=self.max_tokens,
                             stream=not raw)
        try:
            content, _, info = self.client.chat(
                body, on_reasoning=self.printer.reasoning, on_content=self.printer.content)
        except BaseException:
            self.history.pop()
            raise
        if raw:
            print(json.dumps(info["response"], indent=2))
        else:
            self.printer.stats(info)
        self.history.append({"role": "assistant", "content": content})
        return content

    def command(self, line):
        """Handle a /command. Returns False to quit."""
        cmd, _, arg = line[1:].partition(" ")
        arg = arg.strip()
        if cmd in ("quit", "exit", "q"):
            return False
        if cmd == "reset":
            self.history = []
            print("(conversation cleared)")
        elif cmd == "think":
            if arg in ("on", ""):
                self.think = True if arg == "on" else not self.think
            elif arg == "off":
                self.think = False
            elif arg.isdigit() and 1 <= int(arg) <= 100:
                self.think, self.effort = True, int(arg)
            else:
                print("usage: /think [on|off|1-100]")
            print(f"(reasoning {'on' if self.think else 'off'}"
                  + (f", effort {self.effort}" if self.think and self.effort else "") + ")")
        elif cmd == "show":
            self.printer.show = not self.printer.show
            print(f"(show reasoning {'on' if self.printer.show else 'off'})")
        elif cmd == "system":
            self.system = arg or None
            print("(system prompt " + ("set" if arg else "cleared") + ")")
        elif cmd == "save":
            if not arg:
                print("usage: /save PATH")
            else:
                with open(os.path.expanduser(arg), "w", encoding="utf-8") as f:
                    json.dump(self.messages(), f, indent=2)
                print(f"(saved {len(self.history)} messages to {arg})")
        else:
            print("commands: /think [on|off|N]  /show  /system TEXT  /reset  /save PATH  /quit")
        return True

    def repl(self):
        print(f"llm_chat -> {self.client.url}  reasoning {'on' if self.think else 'off'}"
              "  (/think toggles, /reset, /quit; Ctrl-C stops an answer)")
        while True:
            try:
                line = input("\nyou> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
            if not line:
                continue
            if line.startswith("/"):
                if not self.command(line):
                    return 0
                continue
            sys.stdout.write("ai> ")
            try:
                self.send(line)
            except KeyboardInterrupt:
                print("\n(stopped)")
            except urllib.error.HTTPError as e:
                print(f"\nHTTP {e.code}: {e.read()[:300].decode('utf-8', 'replace')}")
            except Exception as e:  # noqa: BLE001
                print(f"\nerror: {e}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Chat with the LAN model server (SPARK llama-server).")
    ap.add_argument("prompt", nargs="*", help='prompt text, or "-" to read stdin')
    ap.add_argument("--url", default=os.environ.get("RETRO_LLM_URL", DEFAULT_URL))
    ap.add_argument("--key-file", default=os.environ.get("RETRO_LLM_KEY_FILE"))
    ap.add_argument("--model")
    ap.add_argument("--no-think", "--fast", dest="think", action="store_false",
                    help="skip reasoning (fast, unreliable)")
    ap.add_argument("--effort", type=int, choices=range(1, 101), metavar="1-100")
    ap.add_argument("--show-thinking", action="store_true")
    ap.add_argument("--system")
    ap.add_argument("--system-file")
    ap.add_argument("--max-tokens", type=int)
    ap.add_argument("--raw", action="store_true")
    ap.add_argument("--health", action="store_true")
    args = ap.parse_args(argv)
    if args.system_file:
        with open(os.path.expanduser(args.system_file), encoding="utf-8") as f:
            args.system = f.read()

    client = Client(args.url, load_key(args.key_file))
    if args.health:
        return health(client)
    session = Session(client, args)
    if not args.prompt:
        return session.repl()
    prompt = sys.stdin.read() if args.prompt == ["-"] else " ".join(args.prompt)
    try:
        session.send(prompt, raw=args.raw)
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code}: {e.read()[:300].decode('utf-8', 'replace')}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
