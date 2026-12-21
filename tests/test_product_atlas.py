import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from scripts import product_atlas as atlas


def repo(rid, **overrides):
    fields = dict(id=rid, name=f"project-{rid}", private=False, archived=False, fork=False,
                  pushed_at="2026-12-20T16:30:00Z", stargazers_count=0)
    return {**fields, **overrides}


class AtlasTests(unittest.TestCase):
    def test_two_directories_and_planets_stay_in_sync(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = ["README.md", "docs/index.html", "docs/planets/index.html"]
            for file in files:
                path = root / file
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(f"original header\n{atlas.START}\nold\n{atlas.END}\nfooter\n")

            items = [repo(rid) for rid in atlas.CATALOG]
            new = repo(1, name="new-tool", description='<b>Test</b> & "demo"', stargazers_count=27)
            items.extend([new, repo(2, private=True), repo(3, archived=True),
                          repo(4, fork=True), repo(5, name=".github")])
            atlas.sync(root, "MoonPostman1", items)
            for file in files:
                data = (root / file).read_text()
                self.assertTrue(data.startswith("original header\n"))
                self.assertTrue(data.endswith("\nfooter\n"))
                self.assertIn("https://github.com/MoonPostman1/new-tool", data)
                self.assertIn("&lt;b&gt;Test&lt;/b&gt; &amp; &quot;demo&quot;", data)
                self.assertNotIn("/.github", data)
                for rid in (2, 3, 4):
                    self.assertNotIn(f"/project-{rid}\"", data)
                if file == files[-1]:
                    self.assertEqual(data.count("<article "), len(atlas.CATALOG) + 1)
                    self.assertIn('href="#new-tool"', data)
                    self.assertIn('id="new-tool"', data)
                else:
                    self.assertIn("updated-2026-12-21.svg", data)
                    self.assertIn("stars-0.svg", data)
                    self.assertIn("stars-27.svg", data)
            for badge in (root / atlas.BADGES).glob("*.svg"):
                ElementTree.parse(badge)

            def snapshot():
                return {f: f.read_bytes() for f in root.rglob("*") if f.is_file()}

            first = snapshot()
            atlas.sync(root, "MoonPostman1", reversed(items))
            self.assertEqual(first, snapshot())
            new["private"] = True
            atlas.sync(root, "MoonPostman1", items)
            self.assertFalse((root / atlas.BADGES / "stars-27.svg").exists())
            for file in files:
                self.assertNotIn("new-tool", (root / file).read_text())

    @patch("scripts.product_atlas.subprocess.check_output")
    def test_automated_commits_do_not_change_profile_date(self, api):
        def entry(title):
            return {"commit": {"message": title, "committer": {"date": "2026-12-01T09:00:00Z"}}}

        api.side_effect = [json.dumps([entry("Refresh contribution artwork")] * 100),
                           json.dumps([entry("Sync lunar product atlas"), entry("Change header")])]
        self.assertEqual(atlas.profile_update("MoonPostman1"), "2026-12-01T09:00:00Z")
        self.assertIn("page=2", api.call_args.args[0][-1])


if __name__ == "__main__":
    unittest.main()
