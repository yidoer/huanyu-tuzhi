"""Scratch: dump the readable text of a fetched corpus HTML page.

Usage: python -I _h2t.py <file.html> [maxchars]
"""
from __future__ import annotations

import html
import pathlib
import re
import sys


def to_text(s: str) -> str:
    s = re.sub(r"<script.*?</script>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<style.*?</style>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<!--.*?-->", " ", s, flags=re.S)
    s = re.sub(r"<(br|/p|/div|/tr|/h[1-6]|/li)\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\r\f\v ]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()


def main() -> int:
    p = pathlib.Path(sys.argv[1])
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 100000
    t = to_text(p.read_text(encoding="utf-8", errors="replace"))
    print(t[:n])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
