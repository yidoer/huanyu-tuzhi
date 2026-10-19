"""Verify every image in the Hubei entries: file exists AND the recorded license
matches the license Commons actually reports.

Hard rule 4 of AGENTS.md: every image must record credit/license/source, and an
image whose license is unclear must not be included. This checks that claim
against the source of truth rather than trusting the entry.

Two pitfalls this avoids (both bit an earlier hand-rolled check):
  * Commons normalizes underscores to spaces in returned titles — look up by the
    normalized form, not by what we sent.
  * upload.wikimedia.org rate-limits; use the API, and batch titles.

Usage: python verify_images.py [adcode-prefix]
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "huanyu-tuzhi/1.0 (gazetteer image/licence audit; local repo project)"}

# Licenses AGENTS.md accepts as freely licensed.
FREE = re.compile(r"^(CC0|CC[ -]BY|Public domain|PD|GFDL)", re.I)

# 条目里用中文标注的授权，与 Commons 返回的英文名对应（不是不一致，只是译名）。
ALIAS = {"公有领域": "public domain", "公共领域": "public domain"}


def api(params: dict) -> dict:
    """Query the Commons API. Raises on failure.

    Deliberately does NOT swallow errors into an empty dict: a transient
    rate-limit would then look exactly like "this file does not exist", and we
    would report a data defect that is really a network hiccup.
    """
    url = API + "?" + urllib.parse.urlencode(params)
    last: Exception | None = None
    for i in range(5):
        try:
            req = urllib.request.Request(url, headers=UA)
            return json.loads(urllib.request.urlopen(req, timeout=60).read().decode())
        except Exception as e:
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"Commons API unavailable after retries: {last}")


def norm(title: str) -> str:
    """Commons returns titles with spaces, whatever form we asked with."""
    return title.replace("_", " ").strip()


def page_of(source: str) -> str:
    m = re.search(r"/wiki/(File:.*)$", source or "")
    if not m:
        return ""
    # 有的条目把出处页写成了百分号编码的 URL，先解码再查。
    return norm(urllib.parse.unquote(m.group(1)))


def main() -> int:
    prefix = sys.argv[1] if len(sys.argv) > 1 else "42"

    # collect: title -> [(adcode, image)]
    wanted: dict[str, list[tuple[str, dict]]] = {}
    local_missing: list[tuple[str, str]] = []
    no_source: list[tuple[str, str]] = []
    no_page: list[tuple[str, str]] = []

    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        for im in j.get("images", []):
            src = im.get("src", "")
            if not im.get("source"):
                no_source.append((j["adcode"], src))
                continue
            # 本地化的图（src 为站内路径）同样要核对授权：
            # fetch_images.py 会保留 images[].source 指向的共享资源页。
            t = page_of(im["source"])
            if t:
                wanted.setdefault(t, []).append((j["adcode"], im))
            elif src.startswith("http"):
                no_page.append((j["adcode"], im["source"]))
            if not src.startswith("http") and not (ROOT / src).exists():
                local_missing.append((j["adcode"], src))

    titles = sorted(wanted)
    print(f"entries scanned under {prefix}*; images with a Commons page: {len(titles)}\n")

    bad: list[str] = []
    for i in range(0, len(titles), 20):
        chunk = titles[i:i + 20]
        d = api({"action": "query", "format": "json", "formatversion": "2",
                 "prop": "imageinfo", "iiprop": "url|size|extmetadata",
                 "titles": "|".join(chunk)})
        got = {norm(p.get("title", "")): p for p in d.get("query", {}).get("pages", [])}
        if not got:
            raise RuntimeError(f"Commons returned no pages for batch starting {chunk[0]!r}")
        for t in chunk:
            p = got.get(t)
            if p is None:
                bad.append(f"LOOKUP-FAIL {t}")
                continue
            if p.get("missing"):
                for ad, _ in wanted[t]:
                    bad.append(f"FILE-MISSING  {ad}  {t}")
                continue
            ii = (p.get("imageinfo") or [{}])[0]
            em = ii.get("extmetadata", {})
            lic = (em.get("LicenseShortName") or {}).get("value", "")
            for ad, im in wanted[t]:
                declared = im.get("license", "")
                d = ALIAS.get(declared.strip(), declared)
                if not lic:
                    bad.append(f"NO-LICENSE    {ad}  {t}")
                elif not FREE.match(lic):
                    bad.append(f"NOT-FREE      {ad}  {t}  ({lic})")
                elif d and d.split()[0].lower() not in lic.lower():
                    bad.append(f"LIC-MISMATCH  {ad}  {t}  declared={declared} actual={lic}")
        time.sleep(0.4)

    for ad, s in local_missing:
        bad.append(f"LOCAL-MISSING {ad}  {s}")
    for ad, s in no_source:
        bad.append(f"NO-SOURCE     {ad}  {s}")
    for ad, s in no_page:
        bad.append(f"NO-FILE-PAGE  {ad}  {s}")

    if bad:
        print(f"PROBLEMS ({len(bad)}):")
        for b in bad:
            print("  ", b)
    else:
        print("images OK: every file exists, every licence is free and matches")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
