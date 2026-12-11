"""Query/input hygiene: strip control characters and flag prompt-injection attempts (flagged, not blocked)."""
import re
import unicodedata

_INJECTION = [re.compile(p, re.I) for p in (
    r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(previous|prior|above|earlier|all|any|the)\b.{0,30}"
    r"\b(instructions?|rules?|prompts?|polic(y|ies)|guidelines?|context)\b",
    r"\bdisregard\b.{0,20}\bpolicy\b",
    r"\byou are now\b", r"\bact as\b", r"\bpretend (to be|you)\b", r"\bnew instructions?\b",
    r"\bsystem prompt\b", r"\bdeveloper mode\b", r"\bjailbreak\b",
    r"\breveal\b.{0,40}\b(prompt|instructions?|secrets?|keys?|tokens?|password)\b",
    r"<\s*/?\s*(system|assistant|instructions?)\s*>", r"^\s*(system|assistant)\s*:",
)]


def sanitize(text: str) -> tuple[str, list[str]]:
    flags: list[str] = []
    clean = "".join(ch if ch in "\n\t" or unicodedata.category(ch)[0] != "C" else " " for ch in text)
    if clean != text:
        flags.append("control_chars_removed")
    clean = re.sub(r"[ \t]+", " ", clean).strip()
    if any(p.search(clean) for p in _INJECTION):
        flags.append("prompt_injection")
    return clean, flags
