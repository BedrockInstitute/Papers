"""Check routing and feed behavior without requiring the paper submodules."""
import datetime as dt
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
                for name in [*paper["pdf"].values(), paper.get("bibtex")]:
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
                for text in ("Blogtrottr", "CC BY-NC-SA 4.0", "Apache-2.0", self.cfg["site"]["source"]):
                    self.assertIn(text, footer)
            for prefix in ("", "zh/"):
                home = (out / prefix / "index.html").read_text()
                works = (out / prefix / "our-works/index.html").read_text()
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
