"""The LAN party site's rules for the bridge's backend list, ported for tests.

A test helper, not a test. It is a line-by-line port of what the live site
(retro-agent-private lanparty/src/brain.ts, commit 8f9b5da - the Chat tab's
SPARK | RTX 5090 | Claude switch) does with a poll body: backendsOf(v, strict=true)
and the defaultBackend check. The site answers 400 to the WHOLE poll when any
row breaks a rule, which would take the Chat tab's model list down - so the
bridge must never send one, and these tests hold it to that.

    problem(body) -> "" when the site would accept the poll's backend fields,
                     else the site's own message for the first rule broken.

It judges what the site would DECODE: the body is serialised exactly as the
bridge's http_post_json() sends it (ensure_ascii=False, UTF-8 with "replace")
and parsed back first. Lengths are JavaScript's (UTF-16 code units), and
whitespace is JavaScript's \\s.
"""

import json
import re

BACKEND_RE = re.compile(r"^[a-z0-9:._/-]{0,80}$")
BACKEND_ID_RE = re.compile(r"^[a-z0-9:._/-]{1,80}$")
KIND_RE = re.compile(r"^[a-z0-9_-]{1,20}$")
GROUP_RE = re.compile(r"^[a-z0-9_-]{1,40}$")
MAX_BACKENDS = 40
# JavaScript's \s (ECMAScript WhiteSpace + LineTerminator)
_JS_WS = re.compile("[\t\n\u000b\u000c\r \u00a0\u1680\u2000-\u200a\u2028\u2029"
                    "\u202f\u205f\u3000\ufeff]+")
_CONTROL = re.compile("[\u0000-\u001f\u007f]")


class Bad(ValueError):
    pass


def js_len(text):
    """String.prototype.length: UTF-16 code units."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def _test(regex, value):
    # JS RegExp.test with ^...$ and no m flag: $ matches only at the very end
    return isinstance(value, str) and regex.fullmatch(value) is not None and "\n" not in value


def line_of(value, field, max_len):
    """The site's lineOf(): '' when absent; text only; control characters ->
    spaces; whitespace runs -> one space, trimmed; then at most max_len."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise Bad(f"{field} must be text.")
    s = _JS_WS.sub(" ", _CONTROL.sub(" ", value)).strip(" ")
    if js_len(s) > max_len:
        raise Bad(f"{field} is too long (max {max_len}).")
    return s


def backends_of(value):
    """backendsOf(v, strict=true): the stored rows, or Bad."""
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_BACKENDS:
        raise Bad(f"backends must be a list of at most {MAX_BACKENDS}.")
    out = []
    for x in value:
        o = x if isinstance(x, dict) else {}
        ok = _test(BACKEND_ID_RE, o.get("id")) and _test(KIND_RE, o.get("kind"))
        label = line_of(o.get("label"), "A backend label", 80)
        if not ok:
            raise Bad("Each backend must be {id, label, kind}: id 1-80 of a-z 0-9 : . _ / -, "
                      "kind 1-20 of a-z 0-9 _ -.")
        row = {"id": o["id"], "label": label or o["id"], "kind": o["kind"]}
        if o.get("group") is not None:
            if not _test(GROUP_RE, o["group"]):
                raise Bad("A backend group must be 1-40 of a-z 0-9 _ -.")
            row["group"] = o["group"]
        if o.get("groupLabel") is not None:
            gl = line_of(o["groupLabel"], "A backend groupLabel", 40)
            if gl:
                row["groupLabel"] = gl
        if o.get("model") is not None:
            m = line_of(o["model"], "A backend model", 80)
            if m:
                row["model"] = m
        if o.get("available") is not None:
            if not isinstance(o["available"], bool):
                raise Bad("A backend available must be true or false.")
            row["available"] = o["available"]
        if not any(b["id"] == row["id"] for b in out):
            out.append(row)
    return out


def on_the_wire(body):
    """The body as the site decodes it (the bridge's own serialisation)."""
    raw = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "replace")
    return json.loads(raw.decode("utf-8"))


def problem(body):
    """'' when the site accepts the poll body's backends/defaultBackend, else why not."""
    try:
        b = on_the_wire(body)
        backends_of(b.get("backends"))
        default = b.get("defaultBackend")
        default = "" if default is None else default
        if not isinstance(default, str) or not BACKEND_RE.fullmatch(default):
            raise Bad("defaultBackend is not a backend id.")
    except Bad as e:
        return str(e)
    return ""


def groups(rows):
    """The site's brainGroups(): [(group key, [row ids])] in first-appearance order."""
    out = []
    for r in rows:
        key = r.get("group") or r["id"]
        for k, ids in out:
            if k == key:
                ids.append(r["id"])
                break
        else:
            out.append((key, [r["id"]]))
    return out
