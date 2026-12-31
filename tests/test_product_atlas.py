from contextlib import redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree

from scripts import product_atlas as atlas


def repo(rid, **overrides):
    fields = dict(id=rid, name=f"project-{rid}", private=False, archived=False, fork=False,
                  pushed_at="2026-12-20T16:30:00Z", stargazers_count=0)
    return {**fields, **overrides}


def profile_tree(root):
    docs = [root / name for name in ("README.md", "docs/index.html", "docs/planets/index.html")]
    for i, document in enumerate(docs):
        document.parent.mkdir(parents=True, exist_ok=True)
        mail = f"{atlas.MAIL_START}\r\n原有来信\r\n{atlas.MAIL_END}"
        main = f"{atlas.START}\n原有目录\n{atlas.END}"
        document.write_bytes([main + mail, main, mail + main][i].encode())
    (root / atlas.BADGES).mkdir()
    (root / atlas.BADGES / "stars-99.svg").write_bytes(b"old badge")
    (root / "scripts").mkdir()
    (root / atlas.README_CACHE).write_bytes(b"{}\n")
    return docs


def snapshot(root):
    return {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}


class AtlasTests(unittest.TestCase):
    def test_curated_order_grouping_and_stable_identity(self):
        expected = {
            1505265563: ("product", "ocean"), 1485425088: ("product", "dune"),
            1505602351: ("product", "rift"), 1507237226: ("product", "jade"),
            1515163917: ("product", "storm"), 1480954133: ("studio", "tide"),
            1481012131: ("studio", "lilac"), 1489775312: ("tools", "ember"),
            1488649585: ("tools", "frost"), 1507381507: ("tools", "ruby"),
            1484575922: ("home", "pearl"),
        }
        items = [repo(rid, description="旧描述", readme="# 旧名\n不能覆盖精选的文案。")
                 for rid in reversed(expected)]
        items += [repo(1507381507, name="renamed", updated_at="2026-12-25T00:00:00Z")]
        loader = Mock()
        projects = list(atlas.collect("MoonPostman1", items, readme_loader=loader))
        loader.assert_not_called()
        self.assertEqual([p["id"] for p in projects], list(expected))
        page = atlas.orbit(projects)
        for p in projects:
            system, art = expected[p["id"]]
            self.assertEqual((p["system"], p["planet"]), (system, art))
            self.assertEqual(len(p["features"]), 3)
            self.assertIn(f'href="#project/{p["slug"]}"', page)
            self.assertIn(f'src="art/{art}.webp"', page)
            attrs = f'data-system="{system}" data-id="{p["id"]}" data-art="{art}"'
            self.assertEqual(page.count(attrs), 2)
        self.assertIn('href="#project/renamed"', page)
        self.assertIn('>龙虾脑</span>', page)
        for obsolete in ("旧描述", "旧名", "主要语言", "项目文档", "更多项目"):
            self.assertNotIn(obsolete, page)

    def test_themes_include_future_projects_without_splitting_groups(self):
        items = [repo(8, topics=["macos", "education"]),
                 repo(1, description="为短视频写分镜。"),
                 repo(7, name="clipboard-manager"),
                 repo(4, name="MyOwner"),
                 repo(10, language="Python"),
                 repo(11, readme="# 测试\n老师按教学目标快速整理教案。"),
                 repo(1505602351)]
        projects = list(atlas.collect("myowner", items))
        self.assertEqual([p["id"] for p in projects], [1505602351, 8, 11, 1, 7, 4, 10])
        self.assertEqual([p["system"] for p in projects],
                         ["product"]*3 + ["studio", "tools", "home", "other"])
        self.assertEqual(projects[-1]["features"], [])
        self.assertNotIn("Python", atlas.orbit(projects))
        self.assertEqual(atlas.orbit(projects).count('data-art="nova"'), 12)
        directory = atlas.directory(projects, "badges")
        for title in atlas.SYSTEMS.values():
            self.assertEqual(directory.count(title), 1)

    def test_ingest_text_only_from_intro_and_documented_features(self):
        readme = """# Project
![badge](https://example.invalid/render)
<!-- internal: ignore -->
<script>run_untrusted_code()</script>
教师核对 [学生作业](https://example.invalid/redirect) 和交卷记录。
## 安装
- 下载安装包。
## 功能
```sh
echo "不要执行"
```
- [ ] 计划支持手写识别
- **核对名单**：检查姓名与学号。
- 批量导入：一次导入多份作业。
- 批量导入：一次导入多份作业。
3. 对照 &lt;img src=x&gt; 检查异常记录。
- 此行超过展示上限。
## Roadmap
- 尚未交付的新能力。
"""
        result, = atlas.collect("owner", [repo(1, readme=readme)])
        self.assertEqual(result["summary"], "教师核对 学生作业 和交卷记录。")
        self.assertEqual(result["features"], [["核对名单", "检查姓名与学号。"],
                                              ["批量导入", "一次导入多份作业。"],
                                              ["要点 3", "对照 <img src=x> 检查异常记录。"]])
        page = atlas.orbit([result])
        self.assertIn("&lt;img src=x&gt;", page)
        self.assertNotIn("example.invalid", page)
        self.assertNotIn("run_untrusted_code", page)

    def test_table_excludes_header_and_sections_without_evidence(self):
        readme = """# Doc
## 使用场景
整理照片，查找同一拍摄地点的原片。
## 核心功能
| 处理环节 | 用户能做什么 |
| :-- | --: |
| 搜索 | 按地点筛选照片。 |
| 归档 | 保存已选的原图。 |
## 计划功能
- 自动配乐。
"""
        result, = atlas.collect("owner", [repo(44, readme=readme)])
        self.assertEqual(result["features"], [["搜索", "按地点筛选照片。"], ["归档", "保存已选的原图。"]])

    def test_nested_roadmap_features_and_navigation_are_not_claims(self):
        readme = """# Project
- [快速开始](#quick-start)
1. <a href="#usage">使用手册</a>
## Roadmap
### Features
- 未来自动发布全部稿件。
#### 使用场景
支持跨平台发布。
## 未实现的功能
### 主要能力
- 自动排版。
## Features
- [回到顶部](#top)
- [阅读文档][docs]
- [下一页](a) · [上一页](b)
- 未实现：智能汇总。
- 未来：一键发布。
- **Upcoming**: Export the entire archive.
| 功能 | 状态 | 操作 |
| --- | --- | --- |
| 推送 | 待开发 | 自动转发给订阅者。 |
- [搜索](#search)：按标题查询草稿。
"""
        project, = atlas.collect("owner", [repo(1, readme=readme)])
        self.assertEqual(project["features"], [["搜索", "按标题查询草稿。"]])
        self.assertEqual(project["summary"], "按标题查询草稿。")

    def test_name_collisions_keep_native_links_and_headings_unique(self):
        names = ["worlds", "mail", "overview", "details", "title-mail"]
        page = atlas.orbit(atlas.collect("owner", [repo(i, name=n) for i, n in enumerate(names, 1)]))
        for name in names:
            self.assertEqual(page.count(f'href="#project/{name}"'), 1)
            self.assertEqual(page.count(f'id="project/{name}"'), 1)
            self.assertEqual(page.count(f'aria-labelledby="title/{name}"'), 1)
            self.assertEqual(page.count(f'id="title/{name}"'), 1)
            self.assertNotIn(f'<article id="{name}"', page)

    def test_sparse_readme_uses_only_available_evidence(self):
        readme = """# Small tool
## Features
### 1. 导入
从表格导入清单。
### 2. 检查
检查空白的必填项。
## Setup
- Copy the API Key.
"""
        result, = atlas.collect("owner", [repo(1, readme=readme)])
        self.assertEqual(result["summary"], "导入、检查")
        self.assertEqual(result["features"], [["导入", "从表格导入清单。"], ["检查", "检查空白的必填项。"]])
        fallback, = atlas.collect("owner", [repo(2, topics=["desktop", "clipboard"])])
        self.assertEqual(fallback["summary"], "desktop · clipboard")
        self.assertEqual(fallback["features"], [])

    def test_intro_prose_excludes_setup_and_reuses_no_summary_sentences(self):
        readme = """# 教案
双击打开项目。
为教师整理备课资料。
可以预览课件。支持导出教案。
## 安装
可以在此安装开发依赖。
"""
        result, = atlas.collect("owner", [repo(1, readme=readme)])
        self.assertEqual(result["summary"], "为教师整理备课资料。")
        self.assertEqual([text for _, text in result["features"]], ["可以预览课件。", "支持导出教案。"])

    def test_default_branch_change_and_empty_readme_are_not_fetch_failures(self):
        cache = {}
        item = repo(1, description="公开项目描述。", default_branch="dev")
        loader = Mock(side_effect=["可核实的项目简介。", ""])
        original, = atlas.collect("owner", [item], cache=cache, readme_loader=loader)
        item["default_branch"] = "main"
        revised, = atlas.collect("owner", [item], cache=cache, readme_loader=loader)
        self.assertEqual(original["summary"], "可核实的项目简介。")
        self.assertEqual(revised["summary"], item["description"])
        self.assertEqual(loader.call_count, 2)

    def test_filter_before_fetch_and_remove_stale_cache(self):
        items = [repo(1, private=True), repo(2, archived=True), repo(3, fork=True),
                 repo(4, name=".github"), repo(5, owner={"login": "elsewhere"}),
                 repo(6, visibility="internal"), repo(7, name="../outside"),
                 repo(8, private=None), repo(9, private=True), repo(9), repo(11, owner=None), repo(10)]
        cache = {str(i): {"summary": "旧介绍"} for i in range(1, 10)}
        loader = Mock(return_value="公开功能简介。")
        projects = list(atlas.collect("owner", items, cache=cache, readme_loader=loader))
        loader.assert_called_once_with("owner", items[-1])
        self.assertEqual([p["id"] for p in projects], [10])
        self.assertEqual(list(cache), ["10"])
        self.assertEqual(cache["10"]["summary"], "公开功能简介。")

    def test_refresh_failure_keeps_excerpts_and_is_retried_after_restart(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ["README.md", "docs/index.html", "docs/planets/index.html"]:
                document = root / name
                document.parent.mkdir(parents=True, exist_ok=True)
                document.write_text(atlas.START + atlas.END)
            cache = root / atlas.README_CACHE
            first = repo(1, name="first", default_branch="main")
            loader = Mock(return_value="为教师整理教案。\n## 功能\n- 导出教案。\n## 安装\n不缓存安装内容。")
            atlas.sync(root, "owner", [first], readme_loader=loader)
            old = cache.read_bytes()
            self.assertNotIn("不缓存安装内容", old.decode())
            first.update(name="new-name", stargazers_count=8)
            atlas.sync(root, "owner", [first], readme_loader=loader)
            loader.assert_called_once()
            first["pushed_at"] = "2026-12-22T00:00:00Z"
            loader.side_effect = [subprocess.TimeoutExpired("gh", 6), "另一款工具的说明。", "更新后的教案介绍。"]
            atlas.sync(root, "owner", [first, repo(2)], readme_loader=loader)
            page = (root / "docs/planets/index.html").read_text()
            self.assertIn('href="#project/new-name"', page)
            self.assertIn("导出教案", page)
            self.assertIn("另一款工具的说明", page)
            self.assertEqual(json.loads(old)["1"], json.loads(cache.read_text())["1"])
            atlas.sync(root, "owner", [first, repo(2, private=True)], readme_loader=loader)
            self.assertIn("更新后的教案介绍", cache.read_text())
            self.assertNotIn("另一款工具", cache.read_text())
            atlas.sync(root, "owner", [repo(1, archived=True)], readme_loader=loader)
            self.assertEqual(json.loads(cache.read_text()), {})

    @patch("scripts.product_atlas.subprocess.check_output")
    def test_gh_reads_only_public_repository_readme(self, api):
        api.return_value = "HTTP/2.0 200 OK\r\nContent-Type: text/plain\r\n\r\n从本地记录生成用量看板。".encode()
        project, = atlas.collect("owner", [repo(12, name="dashboard")], readme_loader=atlas.fetch_readme)
        self.assertEqual(project["summary"], "从本地记录生成用量看板。")
        self.assertEqual(api.call_args.args[0][-1], "repos/owner/dashboard/readme")
        self.assertIn("-i", api.call_args.args[0])
        self.assertGreater(api.call_args.kwargs["timeout"], 0)

    @patch("scripts.product_atlas.subprocess.check_output")
    def test_only_confirmed_404_retires_old_readme_and_retries_after_push(self, api):
        cache = {}
        item = repo(1, description="项目公开说明。")
        list(atlas.collect("owner", [{**item, "readme": "之前的项目简介。\n## 功能\n- 生成报表。"}],
                           cache=cache))
        old = dict(cache)
        item["pushed_at"] = "2026-12-23T00:00:00Z"
        for status in (403, 429, 500, 503):
            api.side_effect = subprocess.CalledProcessError(
                1, "gh", output=f"HTTP/2.0 {status} Error\n\n404 Not Found".encode())
            with redirect_stderr(StringIO()):
                result, = atlas.collect("owner", [item], cache=cache, readme_loader=atlas.fetch_readme)
            self.assertEqual(result["summary"], "之前的项目简介。")
            self.assertEqual(old, cache)
        api.side_effect = subprocess.CalledProcessError(1, "gh", output=b"HTTP/2.0 404 Not Found\n\n{}")
        result, = atlas.collect("owner", [item], cache=cache, readme_loader=atlas.fetch_readme)
        self.assertEqual(result["summary"], "项目公开说明。")
        self.assertEqual(result["features"], [])
        self.assertEqual(cache["1"]["summary"], "")
        api.reset_mock()
        list(atlas.collect("owner", [item], cache=cache, readme_loader=atlas.fetch_readme))
        api.assert_not_called()
        item["pushed_at"] = "2026-12-24T00:00:00Z"
        api.side_effect = None
        api.return_value = "HTTP/1.1 200 OK\n\n恢复后的项目介绍。".encode()
        result, = atlas.collect("owner", [item], cache=cache, readme_loader=atlas.fetch_readme)
        self.assertEqual(result["summary"], "恢复后的项目介绍。")

    def test_any_invalid_marker_keeps_all_documents_badges_and_cache_intact(self):
        a, b, c, d = atlas.START, atlas.END, atlas.MAIL_START, atlas.MAIL_END
        invalid = [a+c+b+d, c+a+d+b, a+c+d+b, c+a+b+d, a+b+c, a+b+d, c+d+a, c+d+b,
                   b+a, a+b+d+c, a+b+a+b, a+b+c+d+c+d]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            loader = Mock()
            for document in profile_tree(root):
                original = document.read_bytes()
                for markers in invalid:
                    with self.subTest(document=document.name, markers=markers):
                        document.write_text(markers)
                        previous = snapshot(root)
                        with self.assertRaises(ValueError):
                            atlas.sync(root, "owner", [repo(1)], readme_loader=loader)
                        self.assertEqual(snapshot(root), previous)
                document.write_bytes(original)
            loader.assert_not_called()

    def test_cache_write_failure_restores_pages_and_created_and_removed_badges(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            profile_tree(root)
            before = snapshot(root)
            real_replace = os.replace

            def fail_cache(source, target):
                if target == root / atlas.README_CACHE:
                    raise OSError("simulated failure")
                real_replace(source, target)

            with patch("scripts.product_atlas.os.replace", side_effect=fail_cache):
                with self.assertRaises(OSError):
                    atlas.sync(root, "owner", [repo(1, readme="整理会议记录和纪要。")])
            self.assertEqual(snapshot(root), before)

    @patch.dict(os.environ, {}, clear=True)
    @patch("scripts.product_atlas.subprocess.check_output")
    def test_offline_flat_and_paginated_snapshots_skip_all_network_and_preserve_mail(self, api):
        with TemporaryDirectory() as tmp, patch.object(atlas, "ROOT", Path(tmp)):
            root = Path(tmp)
            docs = profile_tree(root)
            path = root / "repos.json"
            items = [repo(1, name="worlds", owner={"login": "TestOwner"}, readme="自动整理课堂笔记。"),
                     repo(2, private=True)]
            for rows in (items, [[items[0]], [items[1]]]):
                path.write_text(json.dumps(rows))
                self.assertEqual(atlas.main(["--offline", str(path)]), 0)
                self.assertEqual((root / atlas.README_CACHE).read_bytes(), b"{}\n")
                self.assertEqual((root / atlas.BADGES / "stars-99.svg").read_bytes(), b"old badge")
                for page in docs:
                    self.assertIn("github.com/TestOwner/worlds", page.read_text())
                    self.assertNotIn("project-2", page.read_text())
                for page in (docs[0], docs[2]):
                    self.assertIn("\r\n原有来信\r\n".encode(), page.read_bytes())
            api.assert_not_called()

    @patch.dict(os.environ, {}, clear=True)
    def test_empty_or_filtered_preview_cannot_replace_existing_catalog(self):
        with TemporaryDirectory() as tmp, patch.object(atlas, "ROOT", Path(tmp)):
            root = Path(tmp)
            profile_tree(root)
            path = root / "repos.json"
            for rows in ([], [[]], [repo(1, private=True)], [repo(2, archived=True)]):
                path.write_text(json.dumps(rows))
                before = snapshot(root)
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as raised:
                    atlas.main(["--offline", str(path)])
                self.assertEqual(raised.exception.code, 2)
                self.assertEqual(snapshot(root), before)

    @patch.dict(os.environ, {}, clear=True)
    def test_missing_snapshot_or_owner_prints_usage(self):
        for argv in ([], ["--offline"]):
            with redirect_stderr(StringIO()) as err, self.assertRaises(SystemExit) as raised:
                atlas.main(argv)
            self.assertEqual(raised.exception.code, 2)
            self.assertIn("usage:", err.getvalue())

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
                    self.assertIn('href="#project/new-tool"', data)
                    self.assertIn('id="project/new-tool"', data)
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
