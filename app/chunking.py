"""Splits knowledge-base markdown into heading-sized chunks for search."""

from __future__ import annotations

import re

_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_SECTION_SPLIT_RE = re.compile(r"(?m)^(?=#{1,2} )")
_UNSAFE_KEY_CHARS = re.compile(r"[^A-Za-z0-9_-]")


def chunk_markdown(text: str, source: str) -> list[dict]:
    """Return one chunk per H1/H2 section. Drops HTML comments (TODO notes)
    and headings with no body."""
    text = _COMMENT_RE.sub("", text)
    key_prefix = _UNSAFE_KEY_CHARS.sub("-", source)
    chunks: list[dict] = []
    for section in _SECTION_SPLIT_RE.split(text):
        section = section.strip()
        if not section:
            continue
        first_line, _, body = section.partition("\n")
        if first_line.startswith("#"):
            title = first_line.lstrip("#").strip()
            if not body.strip():
                continue
        else:
            title = source
        chunks.append(
            {
                "id": f"{key_prefix}-{len(chunks)}",
                "source": source,
                "title": title,
                "content": section,
            }
        )
    return chunks
