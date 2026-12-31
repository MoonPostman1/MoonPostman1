"""Offline checks for the published Pages tree and the next atlas refresh."""
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import unquote, urljoin, urlsplit

from scripts import product_atlas as atlas


SITE = "https://moonpostman1.github.io/MoonPostman1/"


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.tags = []
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_endtag(self, tag):
        if tag in ("head", "article", "nav", "a", "span"):
            self.tags.append(("/" + tag, {}))


def resources(tag, attrs):
    for key in ("src", "poster"):
        if key in attrs:
            yield attrs[key]
    if tag == "object":
        yield attrs.get("data")
    if tag in ("link", "image", "use"):
        yield attrs.get("href") or attrs.get("xlink:href")
    for key in ("srcset", "imagesrcset"):
        if key in attrs:
            for candidate in attrs[key].split(","):
                if candidate.strip():
                    yield candidate.split()[0]


class PagesTests(unittest.TestCase):
    def check_policy(self, content):
        policy = {}
        for rule in content.lower().split(";"):
            if rule.strip():
                name, *sources = rule.split()
                self.assertNotIn(name, policy)
                policy[name] = sources
                if "-src" in name:
                    self.assertIn(sources, (["'self'"], ["'none'"]), rule)
        for name in ("base-uri", "form-action"):
            self.assertEqual(policy.get(name), ["'none'"], name)
        self.assertIn("default-src", policy)
        for name in ("script-src", "style-src", "img-src"):
            self.assertEqual(policy.get(name, policy["default-src"]), ["'self'"], name)

    def check_page(self, docs, filename):
        page = Page(docs / filename)
        in_head = protected = False
        for tag, attrs in page.tags:
            if tag in ("head", "/head"):
                in_head = tag == "head"
            if tag == "meta":
                directive = attrs.get("http-equiv", "").strip().lower()
                self.assertNotEqual(directive, "refresh")
                if directive == "content-security-policy":
                    self.assertTrue(in_head)
                    self.check_policy(attrs["content"])
                    protected = True
            self.assertNotIn(tag, ("base", "style"))
            self.assertNotIn("style", attrs)
            self.assertFalse(any(key.startswith("on") for key in attrs), tag)
            if tag == "script":
                self.assertTrue(attrs.get("src"), "Inline script")
            for key in ("action", "formaction"):
                if key in attrs:
                    action = attrs[key].strip().replace("\\", "/")
                    self.assertTrue(urljoin(SITE, action).startswith(SITE), action)
            for src in resources(tag, attrs):
                self.assertTrue(protected, f"Missing CSP before {src}")
                self.assertTrue(src, tag)
                url = urljoin(SITE + filename, src)
                self.assertTrue(url.startswith(SITE), src)
                path = (docs / unquote(urlsplit(url[len(SITE):]).path)).resolve()
                self.assertIn(docs.resolve(), path.parents, src)
                self.assertTrue(path.is_file(), src)
        self.assertTrue(protected)
        self.assertTrue(any(t == "script" for t, a in page.tags))
        self.assertIn("stylesheet", [a.get("rel") for t, a in page.tags if t == "link"])

    def check_planets(self, root):
        profile = Page(root / "README.md")
        self.assertIn(SITE + "planets/", [a.get("href") for t, a in profile.tags if t == "a"])
        planets = Page(root / "docs/planets/index.html")
        anchors, panels, repos = [], [], []
        current = None
        for tag, attrs in planets.tags:
            if tag == "article":
                current = attrs["id"]
                panels.append(current)
            elif tag == "/article":
                current = None
            elif tag == "a":
                classes = attrs.get("class", "").split()
                if "planet" in classes:
                    anchors.append(attrs["href"])
                if "repo" in classes:
                    repos.append((current, attrs["href"]))
        self.assertTrue(panels)
        self.assertEqual(len(set(panels)), len(panels))
        self.assertCountEqual(anchors, ["#" + slug for slug in panels])
        for slug in panels:
            self.assertTrue(slug.startswith("project/"))
        self.assertCountEqual(repos, [(slug, f"https://github.com/MoonPostman1/{slug[8:]}") for slug in panels])

    def check_pages(self, root):
        for filename in ("index.html", "planets/index.html"):
            with self.subTest(filename=filename):
                self.check_page(root / "docs", filename)

    def test_static_pages(self):
        self.check_pages(atlas.ROOT)

    def test_galaxy_disks_have_distinct_art_with_alpha(self):
        folder = atlas.ROOT / "docs/planets"
        names = ("product", "studio", "tools", "home", "letters", "other")
        tags = Page(folder / "index.html").tags
        in_overview, cluster = False, None
        links, disks = [], []
        for i, (tag, attrs) in enumerate(tags):
            if tag in ("nav", "/nav"):
                in_overview = attrs.get("id") == "galaxies"
            if not in_overview:
                continue
            classes = attrs.get("class", "").split()
            self.assertFalse({"planet", "sphere", "globe"}.intersection(classes), cluster)
            if tag == "a":
                cluster = attrs["data-cluster"]
                links.append(cluster)
            elif tag == "/a":
                cluster = None
            elif tag == "img":
                self.assertIn("disk", tags[i - 1][1].get("class", "").split(), cluster)
                disks.append((cluster, unquote(urlsplit(attrs["src"]).path)))
        self.assertCountEqual(links, names)
        self.assertCountEqual(disks, [(name, f"art/{name}.webp") for name in names])

        seen = {sha256((folder / "art" / f"{name}.webp").read_bytes()).digest(): name
                for name in atlas.PLANETS}
        for name, src in disks:
            with self.subTest(cluster=name):
                data = (folder / src).read_bytes()
                digest = sha256(data).digest()
                self.assertIsNone(seen.get(digest), f"{src} duplicates another artwork")
                seen[digest] = name
                self.assertEqual(data[:4], b"RIFF")
                self.assertEqual(int.from_bytes(data[4:8], "little"), len(data) - 8)
                # Check the advertised alpha flag, not individual pixel values.
                if data[8:16] == b"WEBPVP8L":
                    self.assertEqual(data[20], 0x2F)
                    self.assertTrue(data[24] & 0x10, "VP8L alpha_is_used is unset")
                else:
                    self.assertEqual(data[8:16], b"WEBPVP8X")
                    self.assertTrue(data[20] & 0x10, "VP8X alpha flag is unset")

    def test_local_three_modules_and_textures(self):
        docs = (atlas.ROOT / "docs").resolve()
        # Follow the named and namespace imports used by the deck and Three.js.
        imports = re.compile(
            r"""^(?:import|export)\s*(?:\{[^}]*\}|\* as \w+)\s*from\s*['"]([^'"]+)""",
            re.MULTILINE,
        )
        pending, checked = [docs / "flight/deck.js"], set()
        while pending:
            module = pending.pop()
            if module in checked:
                continue
            checked.add(module)
            for src in imports.findall(module.read_text(encoding="utf-8")):
                self.assertTrue(src.startswith(("./", "../")), src)
                path = (module.parent / src).resolve()
                self.assertIn(docs, path.parents, src)
                pending.append(path)
        self.assertIn("three.core.js", {p.name for p in checked})
        for name in atlas.PLANETS:
            for suffix in ("", "-map", "-light"):
                path = docs / "planets/art" / f"{name}{suffix}.webp"
                with path.open("rb") as image:
                    self.assertEqual(image.read(12)[8:], b"WEBP", path.name)

    def test_profile_and_planet_links(self):
        self.check_planets(atlas.ROOT)

    def test_atlas_refresh_preserves_pages(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(atlas.ROOT / "docs", root / "docs")
            shutil.copy(atlas.ROOT / "README.md", root)
            (root / "assets").mkdir()
            pilot = root / "assets/pilot-id.svg"
            pilot.write_text('<svg xmlns="http://www.w3.org/2000/svg"><title>Updated</title></svg>')
            repo = dict(id=1, name="sample-project", private=False, archived=False, fork=False,
                        description='<img src="https://example.invalid/remote">',
                        pushed_at="2026-12-01T00:00:00Z", stargazers_count=1)
            atlas.sync(root, "MoonPostman1", [repo])
            self.assertEqual((root / atlas.BADGES / pilot.name).read_bytes(), pilot.read_bytes())
            self.assertIn("#project/sample-project", (root / "docs/planets/index.html").read_text())
            self.check_planets(root)
            self.check_pages(root)

    def test_distinct_planet_surfaces_and_details(self):
        folder = atlas.ROOT / "docs/planets"
        tags = Page(folder / "index.html").tags
        links = [a for t, a in tags if t == "a" and "planet" in a.get("class","").split()]
        panels = [a for t, a in tags if t == "article"]
        ids = [a["id"] for t, a in tags if "id" in a]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertEqual(len(links), len({a["data-id"] for a in links}))
        self.assertEqual(len(panels), len(links))
        for field in ("data-art","data-id","data-system"):
            self.assertEqual([a[field] for a in links], [a[field] for a in panels])
        themes = {a["data-cluster"] for t,a in tags if "data-cluster" in a}
        self.assertTrue({a["data-system"] for a in panels}.issubset(themes))
        self.assertIn("letters", themes)
        # Distinct filenames alone don't guarantee independent artwork.
        for suffix in ("", "-map", "-light"):
            artwork = [(folder / "art" / (project["planet"] + suffix + ".webp")).read_bytes()
                       for project in atlas.CATALOG.values()]
            self.assertEqual(len(set(map(lambda data: sha256(data).digest(), artwork))), len(artwork))
        for project in atlas.CATALOG.values():
            self.assertTrue(project["summary"].strip())
            self.assertEqual(len(project["features"]), 3)
        archive = json.loads((atlas.ROOT / "scripts/wechat_articles.json").read_bytes())
        self.assertEqual([a["href"] for t,a in tags if t == "a" and
                          a.get("href","").startswith("https://mp.weixin.qq.com/")],
                         [post["url"] for post in archive])


if __name__ == "__main__":
    unittest.main()
