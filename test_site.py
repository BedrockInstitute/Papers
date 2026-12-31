"""Check routing and feed behavior without requiring the paper submodules."""
import base64
import datetime as dt
import hashlib
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote_plus

import build
import iir_chart


class SiteTest(unittest.TestCase):
    def setUp(self):
        self.cfg = build.load(build.ROOT / "papers.toml")
        self.cfg["selections"] = build.load(build.ROOT / "selections.toml")
        self.items = self.cfg["selections"]["selection"]

    def test_routes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "site"
            for paper in self.cfg["paper"]:
                for name in build.paper_sources(paper).values():
                    if name:
                        file = root / paper["submodule"] / name
                        file.parent.mkdir(parents=True, exist_ok=True)
                        file.write_bytes(b"test fixture")
            with patch.object(build, "ROOT", root):
                build.build(self.cfg, out)
            base = self.cfg["site"]["base_url"]
            subprocess.run([sys.executable, "check_links.py", str(out), "--base-url", base], check=True)
            for page in out.rglob("index.html"):
                footer = page.read_text().split("<footer>")[1].split("</footer>")[0]
                zh = page.relative_to(out).parts[0] == "zh"
                self.assertIn("个人信息" if zh else "personal information", footer)
                self.assertIn("© 2027 Bedrock Institute", footer)
                for text in ("Blogtrottr", "CC BY-NC-SA 4.0", "Apache-2.0", self.cfg["site"]["source"]):
                    self.assertIn(text, footer)
            for prefix in ("", "zh/"):
                home = (out / prefix / "index.html").read_text()
                works = (out / prefix / "our-works/index.html").read_text()
                dest = (out / prefix / "dest-inconsistency/index.html").read_text()
                iir = (out / prefix / "iir/index.html").read_text()
                for page in (works, dest):
                    self.assertIn("https://hexagonmath.org/2611.00997v1", page)
                    self.assertNotIn("<script>", page)
                self.assertEqual(works.count('class="work"'), len(self.cfg["paper"]))
                self.assertEqual(works.count('class="records"'), len(self.cfg["paper"]))
                for page, count in ((iir, 4), (dest, 2)):
                    group = page.split('<ul class="downloads">')[1].split("</ul>")[0]
                    self.assertEqual(group.count('<span class="size">'), count)
                    self.assertEqual(group.count('type="application/pdf"'), count)
                    self.assertEqual(group.count('</span></a></li>'), count)
                    lang = "zh-Hans" if prefix else "en"
                    self.assertIn(f'hreflang="{lang}"', group.split("</li>")[0])
                    self.assertIn('aria-current="location"', page)
                split = '证明论强度：</span><span class="subtitle">按宇宙层级'
                self.assertIn(split, iir)
                if prefix:
                    self.assertIn(split, works)
                    self.assertIn("证明论强度：按宇宙层级", iir.split("</head>")[0])
                self.assertNotIn("2611.00997v1", iir)
                for page in (works, iir):
                    self.assertIn('href="https://hexagonmath.org/2612.13271"', page)
                    self.assertIn('href="https://aixiv.online/abs/2612.13782#verification"', page)
                self.assertIn('href="https://aixiv.online/abs/2611.03170"', dest)
                abstract = iir.split('aria-labelledby="abstract">')[1].split("</section>")[0]
                self.assertIn("Lean 源码" if prefix else "Lean sources", abstract)
                self.assertIn('href="https://www.apache.org/licenses/LICENSE-2.0"', abstract)
                self.assertIn('href="https://github.com/BedrockInstitute/IIR"', abstract)
                self.assertEqual(iir.count('<button type="button"'), 20)
                self.assertIn('<th scope="col">≥4</th>', iir)
                self.assertIn('<span>2</span> <span>5</span> <span>8</span>', iir)
                self.assertNotIn('class="bounds"', iir)
                words = iir.split('data-words="')[1].split('"')[0].split(";")
                self.assertEqual([row.split(",") for row in words],
                                 [[iir_chart.prefix(h, b) for b in range(8)] for h in range(2, 9)])
                style = iir.split("<style>")[1].split("</style>")[0]
                style_id = base64.b64encode(hashlib.sha256(style.encode()).digest()).decode()
                self.assertIn(f"style-src 'self' 'sha256-{style_id}'", iir)
                for control in ("height", "budget"):
                    self.assertIn(f'</label> <output for="{control}">', iir)
                    self.assertIn(f'<input id="{control}" type="range"', iir)
                self.assertIn('id="powers">M<sup>2</sup>I</i>', iir)
                script = iir.split("<script>")[1].split("</script>")[0]
                digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
                self.assertIn(f"script-src 'sha256-{digest}'", iir)
                for lang in ("en", "zh"):
                    self.assertIn(f"supplement.{lang}.pdf", iir)
                self.assertIn(quote_plus(base + "/" + prefix + "rss.xml"), home)
                self.assertIn('type="application/rss+xml"', home)
                feed = ET.parse(out / prefix / "rss.xml").findall("channel/item")
                self.assertEqual(len({item.findtext("guid") for item in feed}), len(self.items))
                for s in self.items:
                    self.assertEqual(home.count(f'id="{s["id"]}"'), 1)
                    self.assertNotIn(s["url"], works)
                for paper in self.cfg["paper"]:
                    self.assertIn("../" + paper["slug"] + "/", works)
                    self.assertTrue((out / prefix / paper["slug"] / "index.html").is_file())

    def test_iir_spectrum(self):
        expected = [
            ["", "M", "M", "M", "M"],
            ["II", "MI", "MM", "MM", "MM"],
            ["III", "MII", "MMI", "MMM", "MMM"],
            ["IIII", "MIII", "MMII", "MMMI", "MMMM"],
        ]
        for height, row in enumerate(expected, 2):
            self.assertEqual([iir_chart.prefix(height, b) for b in range(5)], row)
        for h in range(2, 9):
            for b in range(8):
                word = iir_chart.prefix(h, b)
                self.assertEqual(word.count("M"), min(h - 1, b))
                self.assertEqual(len(word), 0 if (h, b) == (2, 0) else h - 1)

    def test_long_catalog(self):
        files = {}
        for n in range(65):
            self.items.append(dict(self.items[0], id=f"result-{n}", date=dt.date(2019 + n % 5, 6, 1)))
        for lang, prefix in (("zh", "zh/"), ("en", "")):
            build.render_selections(self.cfg, lang, files.__setitem__)
            page = files[prefix + "index.html"]
            self.assertIn('class="filters" hidden', page)
            self.assertIn('<option value="2019">2019</option>', page)
            self.assertLess(page.index('value="2023"'), page.index('value="2019"'))
            self.assertEqual(page.count('<li id="'), len(self.items))
            self.assertIn('id="result-64"', page)
            self.assertEqual(len(ET.fromstring(files[prefix + "rss.xml"]).findall("channel/item")), len(self.items))
            script = page.split("<script>")[1].split("</script>")[0]
            digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
            self.assertIn(f"script-src 'sha256-{digest}'", page)

    def test_mixed_spacing(self):
        files = {}
        build.render_selections(self.cfg, "zh", files.__setitem__)
        home = files["zh/index.html"]
        for text in re.findall(r"<(?:p|h2|nav)\b[^>]*>(.*?)</(?:p|h2|nav)>", home, re.S):
            self.assertNotRegex(re.sub(r"<[^>]+>", "", text),
                                r"[一-鿿][A-Za-z0-9]|[A-Za-z0-9][一-鿿]")
        self.assertIn("AI 辅助复审", home)
        self.assertIn("Lean 形式化", home)

    def test_backfill(self):
        files = {}
        old = dict(self.items[0], id="older-result", date=dt.date(1900, 1, 1),
                   added=max(s["added"] for s in self.items) + dt.timedelta(days=1))
        self.items.append(old)
        build.render_selections(self.cfg, "en", files.__setitem__)
        home = files["index.html"]
        self.assertLess(home.index(self.items[0]["id"]), home.index(old["id"]))
        guid = ET.fromstring(files["rss.xml"]).findtext("channel/item/guid")
        self.assertTrue(guid.endswith("#older-result"))
        old["title"] = "Revised title"
        build.render_selections(self.cfg, "en", files.__setitem__)
        self.assertEqual(ET.fromstring(files["rss.xml"]).findtext("channel/item/guid"), guid)


if __name__ == "__main__":
    unittest.main()
