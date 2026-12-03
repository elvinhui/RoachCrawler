"""Strip malformed JSON-LD <script> blocks from Markdown content.

LLM-generated posts embed a raw FAQPage JSON-LD block. If the JSON is invalid
(hallucinated syntax or truncated output), Hugo's minifier aborts the whole
site build. This module validates each block and drops any that fail to parse.
"""
import json
import re
from pathlib import Path
from typing import List, Tuple

_OPEN_RE = re.compile(
    r"""<script\b[^>]*type\s*=\s*["']application/ld\+json["'][^>]*>""",
    re.IGNORECASE,
)
_CLOSE_RE = re.compile(r"</script\s*>", re.IGNORECASE)


def _is_valid_json(payload: str) -> bool:
    try:
        json.loads(payload)
        return True
    except (ValueError, TypeError):
        return False


def sanitize_json_ld(text: str) -> Tuple[str, int]:
    """Return (new_text, removed_count) with invalid JSON-LD blocks removed."""
    parts: List[str] = []
    removed = 0
    pos = 0
    while True:
        open_match = _OPEN_RE.search(text, pos)
        if not open_match:
            parts.append(text[pos:])
            break
        close_match = _CLOSE_RE.search(text, open_match.end())
        if not close_match:
            # Truncated block: drop everything from the opening tag onward.
            parts.append(text[pos:open_match.start()].rstrip() + "\n")
            removed += 1
            break
        payload = text[open_match.end():close_match.start()]
        if _is_valid_json(payload):
            parts.append(text[pos:close_match.end()])
        else:
            parts.append(text[pos:open_match.start()])
            removed += 1
        pos = close_match.end()
    return "".join(parts), removed


def sanitize_directory(root, pattern: str = "*.md") -> List[Path]:
    """Sanitize all matching files under root in place; return fixed paths."""
    fixed: List[Path] = []
    for path in sorted(Path(root).rglob(pattern)):
        original = path.read_text(encoding="utf-8")
        cleaned, removed = sanitize_json_ld(original)
        if removed:
            path.write_text(cleaned, encoding="utf-8")
            fixed.append(path)
    return fixed
