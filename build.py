#!/usr/bin/env python3
"""Build the Papers site from papers.toml.

Usage:
    python3 build.py --check            validate the manifest and the PDFs, build nothing
    python3 build.py [--out _site]      validate, then build the site into --out

Standard library only; Python 3.11 or later (tomllib). Every internal link in the output is
relative, so the same build serves https://papers.bedrock.institute/ and the GitHub Pages
mirror under /Papers/.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import html
import posixpath
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from email.utils import format_datetime
from urllib.parse import urlencode, urlsplit

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    sys.exit("build.py needs Python 3.11 or later (for tomllib); try python3.11 build.py")
from html.parser import HTMLParser
from pathlib import Path

import iir_chart

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
SELECTION_SCRIPT = ROOT / "selections.js"
IIR_SCRIPT = ROOT / "iir.js"
IIR_STYLE = ROOT / "iir.css"
STYLE_REV = hashlib.sha256((STATIC / "style.css").read_bytes()).hexdigest()[:12]

# Repositories that must never appear in the manifest or in .gitmodules.  The list is kept
# out of this public repository: set PAPERS_PRIVATE_REPOS (comma-separated owner/name) in CI.
PRIVATE_REPOS = {r.strip() for r in os.environ.get("PAPERS_PRIVATE_REPOS", "").split(",") if r.strip()}

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ALLOWED_TAGS = {"i", "em", "b", "strong", "sub", "sup", "code", "a", "br", "span", "div"}

T = {
    "en": {
        "papers": "Our Works",
        "selections": "Research Selections",
        "textbook": "Textbook",
        "lang_name": "English",
        "html_lang": "en",
        "abstract": "Abstract",
        "read": "Read",
        "links": "Links",
        "pdf": "PDF",
        "code": "Code and formalization",
        "aixiv": "aiXiv",
        "palomar": "Palomar registry",
        "bibtex": "BibTeX",
        "version": "These files are taken from commit {commit} of the repository.",
        "license": "The paper is licensed under {license}.",
        "history": "History",
        "updated": "updated {date}",
        "no_abstract": "The abstract is available in {other}.",
        "site_license": "Site text uses CC BY-NC-SA 4.0 and code uses Apache-2.0.",
        "paper_license": "Each paper’s licence is listed in its repository.",
        "privacy": "We do not collect personal information on this site.",
        "subscriptions": "Blogtrottr handles email subscriptions.",
        "source": "Site source",
        "not_found": "Page not found",
        "not_found_body": "There is no page at this address.",
        "back": "Research Selections",
    },
    "zh": {
        "papers": "我们的研究",
        "selections": "研究选荐",
        "textbook": "教科书",
        "lang_name": "中文",
        "html_lang": "zh-Hans",
        "abstract": "摘要",
        "read": "阅读",
        "links": "链接",
        "pdf": "PDF",
        "code": "代码与形式化",
        "aixiv": "aiXiv",
        "palomar": "Palomar 登记",
        "bibtex": "BibTeX",
        "version": "这些文件取自仓库的提交 {commit}．",
        "license": "论文的许可为 {license}．",
        "history": "版本记录",
        "updated": "{date} 更新",
        "no_abstract": "摘要有{other}版．",
        "site_license": "本站文字采用 CC BY-NC-SA 4.0，代码采用 Apache-2.0。",
        "paper_license": "各论文的许可以其仓库所述为准。",
        "privacy": "我们不通过本站收集用户的个人信息。",
        "subscriptions": "邮箱订阅由第三方服务 Blogtrottr 处理。",
        "source": "本站源码",
        "not_found": "找不到页面",
        "not_found_body": "这个地址没有页面．",
        "back": "研究选荐",
    },
}
PDF_LANG_LABEL = {"en": {"en": "English", "zh": "Chinese"}, "zh": {"en": "英文", "zh": "中文"}}


# ---------------------------------------------------------------------------------------
# Loading and validation


def load(path: Path) -> dict:
    with path.open("rb") as f:
        return tomllib.load(f)


class _TagCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.problems: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag not in ALLOWED_TAGS:
            self.problems.append(f"tag <{tag}> is not allowed")
        if tag == "a" and not re.match(r"^https?://", a.get("href") or ""):
            self.problems.append("<a> needs an absolute http(s) href")
        if tag == "div" and a.get("class") != "math":
            self.problems.append('<div> is allowed only as <div class="math">')
        for k in a:
            if k.startswith("on") or k == "style":
                self.problems.append(f"attribute {k} is not allowed")


def check_fragment(text: str, where: str, errors: list[str]) -> None:
    p = _TagCollector()
    p.feed(text)
    p.close()
    errors.extend(f"{where}: {msg}" for msg in p.problems)


def git(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def gitmodules() -> dict[str, str]:
    """Map submodule path -> url, read from .gitmodules."""
    f = ROOT / ".gitmodules"
    if not f.exists():
        return {}
    r = git("config", "-f", str(f), "--get-regexp", r"^submodule\..*\.(path|url)$", cwd=ROOT)
    names: dict[str, dict[str, str]] = {}
    for line in r.stdout.splitlines():
        key, _, value = line.partition(" ")
        name, _, field = key[len("submodule."):].rpartition(".")
        names.setdefault(name, {})[field] = value
    return {v["path"]: v.get("url", "") for v in names.values() if "path" in v}


def repo_slug(url: str) -> str:
    m = re.match(r"^https://github\.com/([^/]+/[^/]+?)(?:\.git)?/?$", url)
    return m.group(1) if m else ""


def validate(cfg: dict) -> list[str]:
    errors: list[str] = []
    site = cfg.get("site", {})
    langs = site.get("languages", [])
    if not langs or any(l not in T for l in langs):
        errors.append(f"site.languages must be a non-empty subset of {sorted(T)}")
    for key in ("base_url", "publisher", "title"):
        if key not in site:
            errors.append(f"site.{key} is missing")

    cname = STATIC / "CNAME"
    domain = re.sub(r"^https?://", "", site.get("base_url", "")).split("/")[0]
    if not cname.exists() or cname.read_text().strip() != domain:
        errors.append(f"static/CNAME must contain exactly {domain!r}, the host of site.base_url")

    modules = gitmodules()
    for path, url in modules.items():
        if repo_slug(url) in PRIVATE_REPOS:
            errors.append(f".gitmodules: {path} points at the private repository {url}")

    papers = cfg.get("paper", [])
    if not papers:
        errors.append("papers.toml has no [[paper]] entries")
    seen = {"our-works", *langs}
    for i, p in enumerate(papers):
        slug = p.get("slug", "")
        where = f"paper[{i}] ({slug or 'no slug'})"
        if not SLUG_RE.match(slug):
            errors.append(f"{where}: slug must be lowercase letters, digits and hyphens")
        if slug in seen:
            errors.append(f"{where}: duplicate slug")
        seen.add(slug)
        for key in ("date", "authors", "repo", "submodule", "title", "abstract", "pdf"):
            if key not in p:
                errors.append(f"{where}: {key} is missing")
        if "date" in p and not isinstance(p["date"], dt.date):
            errors.append(f"{where}: date must be a TOML date such as 2026-11-18, without quotes")
        for key in ("title", "abstract", "pdf"):
            v = p.get(key, {})
            if not isinstance(v, dict) or not v:
                errors.append(f"{where}: {key} needs at least one language")
            elif bad := [l for l in v if l not in langs]:
                errors.append(f"{where}: {key} has languages {bad} not in site.languages")
        for l in p.get("supplement", {}):
            if l not in langs:
                errors.append(f"{where}: unknown supplement language {l}")
        for field in ("abstract", "abstract_note"):
            for l, text in p.get(field, {}).items():
                check_fragment(text, f"{where}: {field}.{l}", errors)
        for j, h in enumerate(p.get("history", [])):
            hw = f"{where}: history[{j}]"
            if not isinstance(h.get("date"), dt.date):
                errors.append(f"{hw}: date must be a TOML date")
            elif "date" in p and isinstance(p["date"], dt.date) and h["date"] < p["date"]:
                errors.append(f"{hw}: date is before the paper's date")
            if not any(l in h for l in langs):
                errors.append(f"{hw}: needs text in at least one language")
            for l in langs:
                if l in h:
                    check_fragment(h[l], f"{hw}.{l}", errors)

        repo = p.get("repo", "")
        rs = repo_slug(repo)
        if not rs:
            errors.append(f"{where}: repo must be https://github.com/<org>/<name>")
        if rs in PRIVATE_REPOS:
            errors.append(f"{where}: {repo} is private and must not be listed")
        sub = p.get("submodule", "")
        if sub:
            if sub not in modules:
                errors.append(f"{where}: {sub} is not in .gitmodules (run git submodule add)")
            elif repo_slug(modules[sub]) != rs:
                errors.append(f"{where}: .gitmodules url {modules[sub]} differs from repo {repo}")
            subdir = ROOT / sub
            if not (subdir / ".git").exists():
                errors.append(f"{where}: {sub} is not checked out (git submodule update --init)")
                continue
            files = paper_sources(p)
            for l, rel in files.items():
                f = subdir / rel
                if not f.is_file():
                    errors.append(f"{where}: {sub}/{rel} does not exist")
                    continue
                if l != "bibtex" and f.read_bytes()[:5] != b"%PDF-":
                    errors.append(f"{where}: {sub}/{rel} is not a PDF")
                if git("ls-files", "--error-unmatch", rel, cwd=subdir).returncode != 0:
                    errors.append(f"{where}: {sub}/{rel} is not committed in the paper repository")

    ids = set()
    for s in cfg["selections"]["selection"]:
        key = s.get("id", "")
        if not SLUG_RE.fullmatch(key) or key in ids:
            errors.append(f"Invalid or duplicate selection id: {key}")
        ids.add(key)
        if not s.get("title") or not s.get("author") or s.get("kind") not in ("lean", "paper", "group"):
            errors.append(f"{key}: missing title, author or valid kind")
        if "date" in s and type(s["date"]) is not dt.date:
            errors.append(f"{key}: date must be a TOML date")
        if not isinstance(s.get("added"), dt.datetime) or not s["added"].tzinfo:
            errors.append(f"{key}: added needs a timestamp with time zone")
        for field in ("url", "proof", "lean"):
            if field != "url" and field not in s:
                continue
            link = urlsplit(s.get(field, ""))
            if link.scheme != "https" or not link.hostname or (
                link.hostname == "github.com" and "/".join(link.path.split("/")[1:3]) in PRIVATE_REPOS
            ):
                errors.append(f"{key}: {field} must be a public HTTPS link")
    return errors


# ---------------------------------------------------------------------------------------
# Rendering helpers


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def pick(d: dict, lang: str, langs: list[str]) -> tuple[str, str]:
    """The value for lang, else the first available language; returns (value, its language)."""
    if lang in d:
        return d[lang], lang
    for l in langs:
        if l in d:
            return d[l], l
    return "", lang


def fmt_date(d: dt.date, lang: str) -> str:
    if lang == "zh":
        return f"{d.year} 年 {d.month} 月 {d.day} 日"
    return d.strftime("%B ") + f"{d.day}, {d.year}"


def paragraphs(text: str) -> str:
    out = []
    for para in re.split(r"\n\s*\n", text.strip()):
        para = " ".join(para.split()) if not re.search(r"[　-鿿]", para) else para.strip()
        out.append(para if para.startswith('<div class="math">') else f"<p>{para}</p>")
    return "\n".join(out)


def plain(text: str, limit: int = 300) -> str:
    s = re.sub(r"<[^>]+>", "", text)
    s = html.unescape(" ".join(s.split()))
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def page_path(lang: str, langs: list[str], rest: str = "") -> str:
    """Output path of a page, e.g. 'index.html', 'zh/dest/index.html'."""
    prefix = "" if lang == langs[0] else f"{lang}/"
    return f"{prefix}{rest}index.html"


def url_of(path: str) -> str:
    """Public URL path of an output file: 'zh/dest/index.html' -> 'zh/dest/'."""
    return path[: -len("index.html")] if path.endswith("index.html") else path


def rel(from_path: str, to_path: str) -> str:
    """Relative link from the page at from_path to the output file or directory to_path."""
    target = url_of(to_path)
    base = posixpath.dirname(from_path) or "."
    r = posixpath.relpath(target or ".", base)
    if target == "" or target.endswith("/"):
        r = r.rstrip("/") + "/" if r != "." else "./"
    return r


def human_size(n: int) -> str:
    return f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


def page(*, cfg, lang, path, title, description, main, alternates, extra_head="", script="", style=""):
    site = cfg["site"]
    langs = site["languages"]
    t = T[lang]
    base = site["base_url"].rstrip("/")
    head_alt = "\n".join(
        f'<link rel="alternate" hreflang="{T[l]["html_lang"]}" href="{base}/{url_of(p)}">'
        for l, p in alternates.items()
    )
    if langs[0] in alternates:
        head_alt += f'\n<link rel="alternate" hreflang="x-default" href="{base}/{url_of(alternates[langs[0]])}">'
    switch = " ".join(
        f'<a href="{rel(path, p)}" hreflang="{T[l]["html_lang"]}" lang="{T[l]["html_lang"]}">'
        f'{T[l]["lang_name"]}</a>'
        for l, p in alternates.items()
        if l != lang
    )
    home = page_path(lang, langs)
    nav = []
    for label, target in (("selections", home), ("papers", page_path(lang, langs, "our-works/"))):
        current = ' aria-current="page"' if path == target else ""
        if label == "papers" and path not in (home, target):
            current = ' aria-current="location"'
        nav.append(f'<a href="{rel(path, target)}"{current}>{t[label]}</a>')
    if site.get("textbook"):
        nav.append(f'<a href="{esc(site["textbook"])}">{t["textbook"]}</a>')
    footer_src = (
        f' <a href="{esc(site["source"])}">{t["source"]}</a>' if site.get("source") else ""
    )
    year = site["copyright_year"]
    style_hash = ""
    if style:
        digest = base64.b64encode(hashlib.sha256(style.encode()).digest()).decode()
        style_hash = f" 'sha256-{digest}'"
        extra_head += f"<style>{style}</style>\n"
    policy = ""
    if script:
        digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        policy = f"; script-src 'sha256-{digest}'"
    return f"""<!doctype html>
<html lang="{t["html_lang"]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self'; style-src 'self'{style_hash}; base-uri 'none'; form-action 'none'{policy}">
<meta name="color-scheme" content="light dark">
<meta name="referrer" content="strict-origin-when-cross-origin">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{base}/{url_of(path)}">
{head_alt}
<link rel="icon" href="{rel(path, "favicon.svg")}" type="image/svg+xml">
<link rel="stylesheet" href="{rel(path, "style.css")}?v={STYLE_REV}">
{extra_head}</head>
<body>
<header class="top">
<a class="brand" href="{rel(path, home)}"><img src="{rel(path, "favicon.svg")}" alt="" width="28" height="28">{esc(site["publisher"])}</a>
<nav>{" ".join(nav)} <span class="lang">{switch}</span></nav>
</header>
<main>
{main}
</main>
<footer>
<p class="credits"><span>© {year} {esc(site["publisher"])}</span>{footer_src}</p>
<p><span>{t["site_license"]}</span> <span>{t["paper_license"]}</span></p>
<p><span>{t["privacy"]}</span> <span>{t["subscriptions"]}</span></p>
</footer>{f'<script>{script}</script>' if script else ''}
</body>
</html>
"""


# ---------------------------------------------------------------------------------------
# Pages


def paper_sources(p):
    files = dict(p.get("pdf", {}))
    for lang, path in p.get("supplement", {}).items():
        files[f"supplement.{lang}"] = path
    if "bibtex" in p:
        files["bibtex"] = p["bibtex"]
    return files


def paper_files(p: dict) -> dict[str, str]:
    """Map main PDFs, technical supplements and BibTeX to their published paths."""
    files = {l: f"{p['slug']}/{p['slug']}.{l}.pdf" for l in p["pdf"]}
    for lang in p.get("supplement", {}):
        files[f"supplement.{lang}"] = f"{p['slug']}/supplement.{lang}.pdf"
    if "bibtex" in p:
        files["bibtex"] = f"{p['slug']}/{p['slug']}.bib"
    return files


def pdf_links(path: str, p: dict, lang: str, langs: list[str], sizes: dict[str, int],
              *, supplements: bool = False) -> str:
    """Keep the page language in the first column of each document row."""
    files = paper_files(p)
    items = []
    groups = ("pdf", "supplement") if supplements else ("pdf",)
    ordered = sorted(langs, key=lambda l: l != lang)
    for group in groups:
        for l in ordered:
            if l not in p.get(group, {}):
                continue
            key = l if group == "pdf" else f"supplement.{l}"
            label = PDF_LANG_LABEL[lang][l]
            if group == "supplement":
                label += "技术补充" if lang == "zh" else " supplement"
            elif supplements and p.get("supplement"):
                label += "主文" if lang == "zh" else " paper"
            items.append(
                f'<li><a href="{rel(path, files[key])}" type="application/pdf" hreflang="{T[l]["html_lang"]}">'
                '<svg width="16" height="16" viewBox="0 0 20 20" aria-hidden="true" fill="none" '
                'stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round">'
                '<path d="M4 2h8l4 4v12H4z M12 2v5h4 M7 10h6 M7 13h4"/></svg>'
                f'<span>{label} PDF</span> <span class="size">{human_size(sizes[key])}</span>'
                '</a></li>'
            )
    return f'<ul class="downloads">{"".join(items)}</ul>'


def aixiv_link(p):
    record = esc(p["aixiv"])
    fragment = "#verification" if p.get("aixiv_verification") else ""
    return f'<a href="https://aixiv.online/abs/{record}{fragment}">aiXiv: {record}</a>'


def last_update(p: dict) -> dt.date:
    return max([p["date"], *(h["date"] for h in p.get("history", []))])


def history_list(p: dict, lang: str, langs: list[str]) -> str:
    items = sorted(p.get("history", []), key=lambda h: h["date"], reverse=True)
    out = []
    for h in items:
        text, tl = pick(h, lang, langs)
        out.append(
            f'<li><time datetime="{h["date"].isoformat()}">{fmt_date(h["date"], lang)}</time> '
            f'<span lang="{T[tl]["html_lang"]}">{text}</span></li>'
        )
    return f'<ul class="history">{"".join(out)}</ul>'


def display_title(title, lang):
    """Keep the bibliographic title intact while breaking at the Chinese subtitle."""
    if lang != "zh" or "：" not in title:
        return esc(title)
    main, subtitle = title.split("：", 1)
    return f'<span class="main-title">{esc(main)}：</span><span class="subtitle">{esc(subtitle)}</span>'


def render_paper(cfg, p, lang, sizes, commit) -> tuple[str, str]:
    langs = cfg["site"]["languages"]
    t = T[lang]
    path = page_path(lang, langs, f"{p['slug']}/")
    alternates = {l: page_path(l, langs, f"{p['slug']}/") for l in langs}
    title, title_lang = pick(p["title"], lang, langs)
    abstract, abs_lang = pick(p["abstract"], lang, langs)
    other_titles = "".join(
        f'<p class="alt-title" lang="{T[l]["html_lang"]}">{display_title(v, l)}</p>'
        for l, v in p["title"].items()
        if l != title_lang
    )
    abs_note = (
        f'<p class="note">{t["no_abstract"].format(other=T[abs_lang]["lang_name"])}</p>'
        if abs_lang != lang
        else ""
    )
    if note := p.get("abstract_note", {}).get(lang):
        abs_note += f'<p class="note">{note}</p>'
    files = paper_files(p)
    links = [f'<dt>{t["code"]}</dt><dd><a href="{esc(p["repo"])}">{esc(p["repo"].removeprefix("https://"))}</a></dd>']
    if p.get("aixiv"):
        links.append(f'<dt>{t["aixiv"]}</dt><dd>{aixiv_link(p)}</dd>')
    if p.get("hexagon"):
        record = esc(p["hexagon"])
        links.append(f'<dt>Hexagon</dt><dd><a href="https://hexagonmath.org/{record}">{record}</a></dd>')
    if p.get("palomar"):
        links.append(f'<dt>{t["palomar"]}</dt><dd><a href="{esc(p["palomar"])}">{esc(p["palomar"])}</a></dd>')
    if "bibtex" in files:
        links.append(f'<dt>{t["bibtex"]}</dt><dd><a href="{rel(path, files["bibtex"])}" type="text/plain">{p["slug"]}.bib</a></dd>')
    for extra in p.get("links", []):
        label, _ = pick(extra, lang, langs)
        links.append(f'<dt>{esc(label)}</dt><dd><a href="{esc(extra["url"])}">{esc(extra["url"])}</a></dd>')
    version = ""
    if commit:
        version = '<p class="note">' + t["version"].format(
            commit=f'<a href="{esc(p["repo"])}/tree/{commit}"><code>{commit[:7]}</code></a>'
        ) + "</p>"
    lic = ""
    if p.get("license"):
        lic = '<p class="note">' + t["license"].format(
            license=f'<a href="{esc(p["license"]["url"])}">{esc(p["license"]["name"])}</a>'
        ) + "</p>"
    reads = pdf_links(path, p, lang, langs, sizes, supplements=True)
    chart = iir_chart.render(lang) if p["slug"] == "iir" else ""
    history = (
        f'<section aria-labelledby="history"><h2 id="history">{t["history"]}</h2>'
        f'{history_list(p, lang, langs)}</section>\n'
        if p.get("history") else ""
    )
    authors = ", ".join(esc(a) for a in p["authors"])
    main = f"""<article class="paper">
<h1 lang="{T[title_lang]['html_lang']}">{display_title(title, title_lang)}</h1>
{other_titles}
<p class="authors">{authors} <time datetime="{p['date'].isoformat()}">{fmt_date(p['date'], lang)}</time></p>
<section class="read" aria-labelledby="read"><h2 id="read">{t['read']}</h2>{reads}</section>
<section aria-labelledby="abstract"><h2 id="abstract">{t['abstract']}</h2>
<div class="abstract" lang="{T[abs_lang]['html_lang']}">
{paragraphs(abstract)}
</div>{abs_note}</section>
{chart}
<section aria-labelledby="links"><h2 id="links">{t['links']}</h2><dl>{''.join(links)}</dl>
{version}{lic}</section>
{history}</article>"""
    base = cfg["site"]["base_url"].rstrip("/")
    meta = [f'<meta name="citation_title" content="{esc(title)}">']
    meta += [f'<meta name="citation_author" content="{esc(a)}">' for a in p["authors"]]
    meta.append(f'<meta name="citation_publication_date" content="{p["date"].strftime("%Y/%m/%d")}">')
    if lang in files:
        meta.append(f'<meta name="citation_pdf_url" content="{base}/{files[lang]}">')
    html_text = page(
        cfg=cfg, lang=lang, path=path, title=f'{title} · {cfg["site"]["title"].get(lang, "")}',
        description=plain(abstract), main=main, alternates=alternates,
        extra_head="\n".join(meta) + "\n",
        style=IIR_STYLE.read_text(encoding="utf-8") if chart else "",
        script=IIR_SCRIPT.read_text(encoding="utf-8") if chart else "",
    )
    return path, html_text


def render_selections(cfg, lang, write):
    site = cfg["site"]
    data = cfg["selections"]
    copy = data[lang]
    paths = {l: page_path(l, site["languages"]) for l in site["languages"]}
    path = paths[lang]
    home = site["base_url"].rstrip("/") + "/" + url_of(path)
    title = f'{T[lang]["selections"]} · {site["publisher"]}'
    feed = home + "rss.xml"
    email = "https://blogtrottr.com/?" + urlencode({"subscribe": feed})
    entries = sorted(data["selection"], key=lambda s: (
        -s.get("date", dt.date.min).toordinal(), s["title"].casefold()
    ))

    def date_label(s):
        if "date" not in s:
            return copy["unknown"]
        date = s["date"].isoformat()
        return f'{copy["approx"]} {date}' if s.get("manuscript_date") else date

    rows = []
    years = set()
    for s in entries:
        date = esc(date_label(s))
        year = ""
        if "date" in s:
            year = str(s["date"].year)
            years.add(year)
            qualifier = f'<small>{esc(copy["approx"])}</small>' if s.get("manuscript_date") else ""
            date = f'<time datetime="{s["date"]}">{s["date"]}</time>{qualifier}'
        kind = esc(copy[s["kind"]])
        if "lean" in s:
            kind = f'<a href="{esc(s["lean"])}">{kind}</a>'
        if "proof" in s:
            kind += f' <a href="{esc(s["proof"])}">{esc(copy["proof"])}</a>'
        rows.append(
            f'<li id="{s["id"]}" data-year="{year}"><div class="selection-date">{date}</div>'
            f'<div><h2 lang="en"><a href="{esc(s["url"])}">{esc(s["title"])}</a></h2>'
            f'<p class="selection-meta"><span>{esc(s["author"])}</span> <span>{kind}</span></p></div></li>'
        )
    controls = bottom = script = ""
    count = copy["count"].format(n=len(rows))
    if len(rows) > 12:
        script = SELECTION_SCRIPT.read_text(encoding="utf-8")
        options = "".join(f'<option value="{y}">{y}</option>' for y in sorted(years, reverse=True))
        year_filter = (
            f'<select aria-label="{copy["year"]}"><option value="">{copy["year"]}</option>{options}</select>'
            if len(years) > 1 else ""
        )
        controls = f"""<div class="filters" hidden>
<input type="search" aria-label="{copy['search']}" placeholder="{copy['search']}" autocomplete="off">
{year_filter}
<button type="button" id="reset-filter">{copy['reset']}</button>
</div>"""
        bottom = f"""<div class="list-end">
<button type="button" id="more" hidden>{copy['more']}</button>
<a href="#catalog">{copy['top']} ↑</a></div>"""
    main = f"""<header class="selection-intro">
<h1>{T[lang]["selections"]}</h1>
<p>{esc(copy["intro"])}</p>
<p class="review-note">{esc(copy["notice"])}</p>
<div class="subscriptions">
<a href="{esc(email)}">{esc(copy["email"])}</a>
<a href="rss.xml" type="application/rss+xml">{esc(copy["rss"])}</a>
<p>{esc(copy["hint"])}</p>
</div></header>
<div id="catalog" tabindex="-1">
{controls}
<div class="list-status"><span role="status" data-count="{copy['count']}" data-empty="{copy['empty']}">{count}</span>
<span>{copy['order']}</span></div>
<ol class="selections" reversed>{''.join(rows)}</ol>
{bottom}</div>"""
    write(path, page(
        cfg=cfg, lang=lang, path=path, title=title, description=copy["intro"], main=main,
        alternates=paths, script=script, extra_head=f'<link rel="alternate" type="application/rss+xml" '
        f'title="{esc(title)}" href="rss.xml">\n',
    ))

    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = title
    ET.SubElement(channel, "link").text = home
    ET.SubElement(channel, "language").text = T[lang]["html_lang"]
    ET.SubElement(channel, "description").text = copy["intro"]
    for s in sorted(entries, key=lambda s: s["added"], reverse=True):
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = s["title"]
        ET.SubElement(item, "link").text = s["url"]
        ET.SubElement(item, "guid", isPermaLink="false").text = home + "#" + s["id"]
        ET.SubElement(item, "pubDate").text = format_datetime(s["added"])
        ET.SubElement(item, "description").text = esc(" · ".join((
            s["author"], copy[s["kind"]], date_label(s), f'{copy["added"]} {s["added"].date()}',
        ))) + f' · <a href="{home}">{T[lang]["selections"]}</a>'
    ET.indent(rss)
    write(url_of(path) + "rss.xml", ET.tostring(rss, encoding="unicode", xml_declaration=True))


def render_index(cfg, lang, sizes_by_slug) -> tuple[str, str]:
    site = cfg["site"]
    langs = site["languages"]
    t = T[lang]
    path = page_path(lang, langs, "our-works/")
    alternates = {l: page_path(l, langs, "our-works/") for l in langs}
    entries = []
    for p in sorted(cfg["paper"], key=lambda x: (last_update(x), x["date"]), reverse=True):
        title, tl = pick(p["title"], lang, langs)
        target = page_path(lang, langs, f"{p['slug']}/")
        downloads = pdf_links(path, p, lang, langs, sizes_by_slug[p["slug"]])
        extras = [f'<a href="{esc(p["repo"])}">{t["code"]}</a>']
        if p.get("aixiv"):
            extras.append(aixiv_link(p))
        if p.get("hexagon"):
            record = esc(p["hexagon"])
            extras.append(f'<a href="https://hexagonmath.org/{record}">Hexagon: {record}</a>')
        published = f'<time datetime="{p["date"]}">{fmt_date(p["date"], lang)}</time>'
        updated = ""
        latest = last_update(p)
        if latest > p["date"]:
            stamp = f'<time datetime="{latest}">{fmt_date(latest, lang)}</time>'
            updated = f'<span class="updated">{t["updated"].format(date=stamp)}</span>'
        entries.append(
            f'<li class="work"><div class="dates">{published}{updated}</div>'
            f'<div class="work-body"><h2 lang="{T[tl]["html_lang"]}">'
            f'<a href="{rel(path, target)}">{display_title(title, tl)}</a></h2>'
            f'<p class="byline">{", ".join(esc(a) for a in p["authors"])}</p>'
            f'{downloads}<div class="records">{" ".join(extras)}</div></div></li>'
        )
    tagline = site.get("tagline", {}).get(lang, "")
    main = f"""<h1>{t['papers']}</h1>
<p class="tagline">{esc(tagline)}</p>
<ol class="works" reversed>{''.join(entries)}</ol>"""
    return path, page(
        cfg=cfg, lang=lang, path=path, title=f'{t["papers"]} · {site["publisher"]}',
        description=tagline, main=main, alternates=alternates,
    )


def render_404(cfg) -> str:
    site = cfg["site"]
    base = site["base_url"].rstrip("/")
    langs = site["languages"]
    blocks = []
    for l in langs:
        t = T[l]
        blocks.append(
            f'<section lang="{t["html_lang"]}"><h1>{t["not_found"]}</h1><p>{t["not_found_body"]}</p>'
            f'<p><a href="{base}/{url_of(page_path(l, langs))}">{t["back"]}</a></p></section>'
        )
    # Served at arbitrary depths and also by the GitHub Pages mirror under /Papers/, so
    # the links are absolute and the stylesheet is inline, allowed by its hash.
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    css_hash = base64.b64encode(hashlib.sha256(css.encode("utf-8")).digest()).decode("ascii")
    return f"""<!doctype html>
<html lang="{T[langs[0]]['html_lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self'; style-src 'sha256-{css_hash}'; base-uri 'none'; form-action 'none'">
<meta name="robots" content="noindex">
<title>404 · {esc(site['title'].get(langs[0], ''))}</title>
<style>{css}</style>
</head>
<body>
<main>
{''.join(blocks)}
</main>
</body>
</html>
"""


def build(cfg: dict, out: Path) -> None:
    site = cfg["site"]
    langs = site["languages"]
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for f in STATIC.iterdir():
        if f.is_file():
            shutil.copy2(f, out / f.name)
    pages: list[str] = []

    def write(path: str, text: str) -> None:
        dest = out / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
        if path.endswith("index.html"):
            pages.append(path)

    sizes_by_slug: dict[str, dict[str, int]] = {}
    for p in cfg["paper"]:
        sub = ROOT / p["submodule"]
        sizes: dict[str, int] = {}
        files = paper_files(p)
        sources = paper_sources(p)
        for key, dest in files.items():
            src = sub / sources[key]
            (out / dest).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, out / dest)
            sizes[key] = src.stat().st_size
        sizes_by_slug[p["slug"]] = sizes
        r = git("rev-parse", "HEAD", cwd=sub)
        commit = r.stdout.strip() if r.returncode == 0 else ""
        for lang in langs:
            write(*render_paper(cfg, p, lang, sizes, commit))
    for lang in langs:
        render_selections(cfg, lang, write)
        write(*render_index(cfg, lang, sizes_by_slug))
    (out / "404.html").write_text(render_404(cfg), encoding="utf-8")

    base = site["base_url"].rstrip("/")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")
    urls = "".join(f"<url><loc>{base}/{url_of(p)}</loc></url>\n" for p in sorted(pages))
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n',
        encoding="utf-8",
    )
    print(f"built {len(pages)} pages and {sum(len(s) for s in sizes_by_slug.values())} files into {out}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="validate only")
    ap.add_argument("--out", default="_site", help="output directory (default: _site)")
    args = ap.parse_args()
    cfg = load(ROOT / "papers.toml")
    cfg["selections"] = load(ROOT / "selections.toml")
    errors = validate(cfg)
    if errors:
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
        print(f"{len(errors)} error(s)", file=sys.stderr)
        return 1
    print(f"manifest ok: {len(cfg['paper'])} paper(s)")
    if not args.check:
        build(cfg, (ROOT / args.out).resolve() if not Path(args.out).is_absolute() else Path(args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
