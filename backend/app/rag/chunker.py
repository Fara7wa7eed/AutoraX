"""Split the policy markdown into one chunk per rule (### LD-n) or section block (## S<n> / ## APPX-x)."""
import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

_SECTION = re.compile(r"^##\s+(\S+)\s*(.*)$")
_RULE = re.compile(r"^###\s+(LD-\d+)\s*(.*)$")


@dataclass(frozen=True)
class Chunk:
    chunk_id: str  # f"{doc_id}:{version}:{block_id}"
    doc_id: str
    doc_version: str
    block_id: str
    rule_id: str | None
    section: str
    title: str
    text: str
    sha256: str
    metadata: dict = field(default_factory=dict)


def _front_matter(raw: str) -> tuple[dict, str]:
    if raw.startswith("---"):
        _, fm, body = raw.split("---", 2)
        return yaml.safe_load(fm) or {}, body
    return {}, raw


def load_chunks(path: str | Path) -> list[Chunk]:
    meta, body = _front_matter(Path(path).read_text(encoding="utf-8"))
    doc_id, version = str(meta.get("doc_id") or Path(path).stem), str(meta.get("version", "0"))
    blocks: list[list] = []  # [block_id, rule_id, section, title, lines]
    section = None
    for line in body.splitlines():
        if m := _RULE.match(line):
            blocks.append([m[1], m[1], section or m[1], m[2].strip(), [line]])
        elif m := _SECTION.match(line):
            section = m[1]
            blocks.append([m[1], None, m[1], m[2].strip(), [line]])
        elif blocks:  # text before the first section (doc title/preamble) is not a block
            blocks[-1][4].append(line)
    out = []
    for block_id, rule_id, sec, title, lines in blocks:
        text = "\n".join(lines).strip()
        out.append(Chunk(f"{doc_id}:{version}:{block_id}", doc_id, version, block_id, rule_id, sec, title, text,
                         hashlib.sha256(text.encode()).hexdigest()))
    return out
