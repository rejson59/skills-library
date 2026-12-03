#!/usr/bin/env python3
"""Static regression checks for the zero-dependency website.

Catches the failure modes that make a deployed static site look broken:
missing referenced files, a catalog.js that disagrees with catalog.json,
undefined translation keys, hardcoded localhost URLs and unparsable JSON.

Run: python3 scripts/check_site.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
failures: list[str] = []


def fail(message: str) -> None:
    failures.append(message)


def check_referenced_files(html: str) -> None:
    refs = re.findall(r'(?:src|href)="([^"#][^"]*)"', html)
    for ref in refs:
        if ref.startswith(("http://", "https://", "mailto:", "data:", "//")):
            continue
        target = ROOT / ref.split("?")[0].split("#")[0]
        if not target.exists():
            fail(f"index.html references a missing file: {ref}")


def check_catalog() -> None:
    js_path = ROOT / "data/catalog.js"
    json_path = ROOT / "data/catalog.json"
    if not js_path.exists() or js_path.stat().st_size < 1000:
        fail("data/catalog.js is missing or suspiciously small")
        return
    js = js_path.read_text(encoding="utf-8")
    prefix = "window.__SKILLS_LIBRARY__ = "
    if not js.startswith(prefix) or not js.rstrip().endswith(";"):
        fail("data/catalog.js does not use the expected window.__SKILLS_LIBRARY__ wrapper")
        return
    try:
        from_js = json.loads(js[len(prefix):].rstrip().rstrip(";"))
    except json.JSONDecodeError as exc:
        fail(f"data/catalog.js is not valid JSON: {exc}")
        return
    try:
        from_json = json.loads(json_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        fail(f"data/catalog.json is not valid JSON: {exc}")
        return
    if from_js != from_json:
        fail("data/catalog.js and data/catalog.json disagree — run scripts/build_catalog.py")
    for key in ("meta", "categories", "packs", "spotlight", "collections", "skills"):
        if key not in from_json:
            fail(f"catalog is missing the top-level key: {key}")
    if not from_json.get("skills"):
        fail("catalog contains no skills")


def parse_i18n(app: str) -> dict[str, set[str]]:
    start = app.find("const I18N = {")
    if start < 0:
        fail("assets/app.js does not define I18N")
        return {}
    body = app[start:]
    languages: dict[str, set[str]] = {}
    for lang in ("pl", "en"):
        marker = f"\n    {lang}: {{"
        begin = body.find(marker)
        if begin < 0:
            fail(f"missing {lang} translation block")
            continue
        end = body.find("\n    },", begin)
        block = body[begin:end if end > 0 else len(body)]
        languages[lang] = set(
            re.findall(r"(?:^|[,{]\s*|\n\s*)([A-Za-z][A-Za-z0-9_]*):\s*['\"]", block, re.MULTILINE)
        )
    return languages


def check_i18n(html: str) -> None:
    app = (ROOT / "assets/app.js").read_text(encoding="utf-8")
    langs = parse_i18n(app)
    if len(langs) != 2:
        return
    used = set(re.findall(r'data-i18n(?:-placeholder|-aria)?="([^"]+)"', html))
    used |= set(re.findall(r"\bt\('([A-Za-z0-9_]+)'", app))
    used |= set(re.findall(r'\bt\("([A-Za-z0-9_]+)"', app))
    for lang, keys in langs.items():
        missing = sorted(used - keys)
        if missing:
            fail(f"{lang} translations are missing keys: {', '.join(missing[:8])}")
    only_pl = sorted(langs["pl"] - langs["en"])
    only_en = sorted(langs["en"] - langs["pl"])
    if only_pl:
        fail(f"keys only present in pl: {', '.join(only_pl[:8])}")
    if only_en:
        fail(f"keys only present in en: {', '.join(only_en[:8])}")


def check_source_hygiene() -> None:
    for rel in ("assets/app.js", "index.html", "assets/styles.css"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        if re.search(r"https?://(localhost|127\.0\.0\.1)", text):
            fail(f"{rel} contains a hardcoded localhost URL")
        if "TODO" in text or "FIXME" in text:
            fail(f"{rel} still contains a TODO/FIXME marker")


def check_meta() -> None:
    for rel in ("robots.txt", "sitemap.xml", "site.webmanifest", "404.html", "assets/og.png", "assets/icon-192.png"):
        if not (ROOT / rel).exists():
            fail(f"missing {rel}")
    manifest = ROOT / "site.webmanifest"
    if manifest.exists():
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            fail(f"site.webmanifest is not valid JSON: {exc}")
        else:
            for icon in data.get("icons", []):
                if not (ROOT / icon["src"]).exists():
                    fail(f"manifest references a missing icon: {icon['src']}")


def main() -> int:
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    check_referenced_files(html)
    check_catalog()
    check_i18n(html)
    check_source_hygiene()
    check_meta()
    if failures:
        for message in failures:
            print("ERROR:", message)
        print(f"\n{len(failures)} site check(s) failed")
        return 1
    print("site checks passed · assets, catalog parity, i18n, metadata")
    return 0


if __name__ == "__main__":
    sys.exit(main())
