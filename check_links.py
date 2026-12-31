#!/usr/bin/env python3
"""Check the links of a built site.

    python3 check_links.py _site                       internal links and #fragments
    python3 check_links.py _site --base-url URL        also resolve absolute links under URL
                                                       (canonical, hreflang, 404 page) locally
    python3 check_links.py _site --external            also fetch every external http(s) link

Internal links must resolve to a file in the output (a directory means its index.html), and a
#fragment must name an id in the target page. Standard library only.
"""

from __future__ import annotations

import argparse
import sys
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urldefrag, urlsplit

ATTRS = {"a": "href", "link": "href", "img": "src", "script": "src", "source": "src"}


class Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        name = ATTRS.get(tag)
        if name and a.get(name):
            self.links.append(a[name])


def parse(path: Path) -> Collector:
    c = Collector()
    c.feed(path.read_text(encoding="utf-8"))
    c.close()
    return c


def resolve(root: Path, page: Path, target: str) -> Path:
    if target.startswith("/"):
        p = root / unquote(target.lstrip("/"))
    else:
        p = page.parent / unquote(target)
    p = p.resolve()
    if p.is_dir() or target.endswith("/") or target == "":
        p = p / "index.html"
    return p


def check_external(urls: set[str]) -> list[str]:
    bad = []
    headers = {"User-Agent": "papers-site-link-check/1.0"}
    for url in sorted(urls):
        status = None
        for method in ("HEAD", "GET"):
            try:
                req = urllib.request.Request(url, method=method, headers=headers)
                with urllib.request.urlopen(req, timeout=20) as r:
                    status = r.status
                break
            except urllib.error.HTTPError as e:
                status = e.code
                if method == "HEAD" and e.code in (403, 405, 501):
                    continue
                break
            except Exception as e:  # network errors, timeouts, TLS
                status = f"{type(e).__name__}: {e}"
                break
        ok = isinstance(status, int) and status < 400
        print(f"{'ok ' if ok else 'BAD'} {status} {url}")
        if not ok:
            bad.append(f"{url}: {status}")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("site")
    ap.add_argument("--base-url", default="", help="the deployed base URL, e.g. https://papers.bedrock.institute")
    ap.add_argument("--external", action="store_true", help="also fetch external links")
    args = ap.parse_args()
    root = Path(args.site).resolve()
    base = args.base_url.rstrip("/")
    pages = sorted(root.rglob("*.html"))
    parsed = {p: parse(p) for p in pages}
    errors: list[str] = []
    external: set[str] = set()
    checked = 0
    for page, c in parsed.items():
        for link in c.links:
            url, frag = urldefrag(link)
            if base and (url == base or url.startswith(base + "/")):
                url = "/" + url[len(base):].lstrip("/")
            scheme = urlsplit(url).scheme
            if scheme in ("http", "https"):
                external.add(link)
                continue
            if scheme:  # mailto:, data: and the like
                continue
            if page.name == "404.html" and url.startswith("/") and not base:
                continue
            checked += 1
            local_path = urlsplit(url).path
            target = resolve(root, page, local_path) if local_path else page
            rel = page.relative_to(root)
            if not str(target).startswith(str(root)):
                errors.append(f"{rel}: {link} leaves the site")
            elif not target.is_file():
                errors.append(f"{rel}: {link} -> missing {target.relative_to(root)}")
            elif frag:
                ids = parsed[target].ids if target in parsed else set()
                if frag not in ids:
                    errors.append(f"{rel}: {link} -> no id {frag!r}")
    print(f"{len(pages)} pages, {checked} internal links checked, {len(external)} external links")
    if args.external:
        errors += check_external(external)
    for e in errors:
        print(f"error: {e}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
