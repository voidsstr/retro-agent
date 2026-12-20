"""A game's text config, read and written back in the encoding the GAME used.

The favourites agent (sync.py) and the V5 bench (scripts/benchmarks/v56k_bench.py)
both edit configs that a game also rewrites itself. Until 2026-12-20 both
decoded every file as latin-1 and split it with str.splitlines(). That is right
for an ANSI file. It is wrong for the one other encoding these games write:

* **Unreal engine 1 saves an ini as UTF-16LE with a byte-order mark (FF FE) once
  it holds a character outside 7-bit ASCII.** Measured on .124 (Unreal Gold
  226, 2026-12-20). The favourites agent had written internet server names
  such as "\xff Tom's \xff Sniper Deathmatch" into Unreal.ini, and the game's
  next save was UTF-16. Every non-ASCII character in that save was latin-1, so
  one latin-1 character in a label is enough. (Why the engine does this for a
  latin-1 character is INFERRED, not measured: its round-trip test casts each
  character through a signed `char`, so 0x80-0xFF never compare equal.)
* **Read as latin-1, that file's CR LF is the four bytes 0D 00 0A 00.**
  splitlines() breaks them TWICE, at the CR and at the LF. Joining the pieces
  with CR LF then writes 0D 0A 00 0D 0A 00. The BOM still says UTF-16 and
  nothing after it parses. Our own section, which a byte search cannot find in
  UTF-16 text, was appended in ASCII. Unreal Gold then lost `FirstRun` and
  opened its first-run video wizard instead of the game. That stopped H8's
  first benchmark cell on .124.

So decode() picks the codec from the BOM, encode() writes the merged text back
in the codec it came in, and mixed() names a file that is not cleanly one
encoding. Never write such a file: no merge can repair it, and every rewrite
makes it worse.
"""

UTF16LE_BOM = b"\xff\xfe"
UTF8_BOM = b"\xef\xbb\xbf"

ANSI = "latin-1"        # one byte = one character, so any byte round-trips
UTF16LE = "utf-16-le"   # always written back WITH its BOM
UTF8 = "utf-8"          # always written back WITH its BOM

# Code units that a UTF-16 file only holds if something rewrote it as bytes:
# 0D 0A / 0A 0D / 0D 00 0D 0A read in pairs. (U+0D0A is a real Malayalam
# letter; no game config here holds Malayalam, and a false refusal is loud.)
_BYTE_PAIR_DAMAGE = ("\u0a0d", "\u0d0a", "\u0d00", "\u0a00")


def decode(raw):
    """(text, codec) for a config file's exact bytes. Never raises.

    Each codec is lossless both ways: latin-1 maps every byte, and UTF-16 and
    UTF-8 keep a lone surrogate or a bad byte as itself (surrogatepass /
    surrogateescape), so encode(*decode(b)) == b for any b that decode() did
    not mark with a replacement character.
    """
    raw = bytes(raw or b"")
    if raw.startswith(UTF16LE_BOM):
        body = raw[len(UTF16LE_BOM):]
        text = body[:len(body) & ~1].decode("utf-16-le", "surrogatepass")
        if len(body) & 1:
            text += "\ufffd"   # a dangling byte: mixed() reports it
        return text, UTF16LE
    if raw.startswith(UTF8_BOM):
        return raw[len(UTF8_BOM):].decode("utf-8", "surrogateescape"), UTF8
    return raw.decode("latin-1"), ANSI


def encode(text, codec):
    """`text` as the bytes a game reading `codec` expects, BOM included."""
    if codec == UTF16LE:
        return UTF16LE_BOM + text.encode("utf-16-le", "surrogatepass")
    if codec == UTF8:
        return UTF8_BOM + text.encode("utf-8", "surrogateescape")
    # latin-1 cannot hold a character above U+00FF. Only a label we chose can
    # carry one, never a byte read from the file, so '?' loses nothing of the
    # player's.
    return text.encode("latin-1", "replace")


def mixed(text, codec):
    """Why `text` (from decode()) is not cleanly one encoding, or None."""
    if codec == UTF16LE:
        if text.endswith("\ufffd"):
            return ("a UTF-16 file (byte-order mark FF FE) with an odd number "
                    "of bytes")
        if any(ch in text for ch in _BYTE_PAIR_DAMAGE) or \
                text.replace("\r\n", "").count("\r") or \
                text.replace("\r\n", "").count("\n"):
            return ("a UTF-16 file (byte-order mark FF FE) whose line breaks "
                    "are not CR LF pairs - something rewrote it as latin-1 "
                    "bytes, and a merge cannot repair that")
        if "\x00" in text:
            return "a UTF-16 file (byte-order mark FF FE) holding NUL characters"
        return None
    if codec == ANSI and ("\r\x00\n\x00" in text or "\x00\r\x00\n" in text):
        return ("UTF-16 text with no byte-order mark - a game would read it as "
                "ANSI, and so would we")
    return None


def describe(codec):
    """A short name for logs: 'ANSI', 'UTF-16LE' or 'UTF-8'."""
    return {ANSI: "ANSI", UTF16LE: "UTF-16LE", UTF8: "UTF-8"}.get(codec, codec)
