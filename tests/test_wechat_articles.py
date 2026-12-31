from contextlib import redirect_stderr, redirect_stdout
from html import escape
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import wechat_articles as mail


TOKEN = "mock-subscription_123"
FEED = f"https://feedwe.top/api/rss/{TOKEN}?platform=WECHAT"
STAMP = "Mon, 28 Dec 2026 16:05:00 GMT"


def link(mid, idx=1):
    return f"{mail.ARTICLE}?__biz={mail.BIZ}&mid={mid}&idx={idx}&sn={'a' * 32}"


def item(mid, title="新文章", *, url=None, account=mail.ACCOUNT, stamp=STAMP,
         excerpt="<description>private summary</description>"):
    return (f"<item><author>笔名</author><title>[{account}] {escape(title)}</title>"
            f"<link>{escape(url or link(mid))}</link><pubDate>{stamp}</pubDate>"
            f"{excerpt}<guid>private guid</guid></item>")


def feed(*items):
    return ('<rss version="2.0"><channel>' + "".join(items) + "</channel></rss>").encode()


class FeedTests(unittest.TestCase):
    def test_optional_plain_text_summary_and_description_fallback(self):
        posts = mail.parse_feed(feed(
            item(1, excerpt="<summary> 你好\n 月亮 &amp; 星星 </summary><description>备用</description>"),
            item(2, excerpt="<description><![CDATA[来自地球的信。]]></description>"),
            item(3, excerpt='<summary type="html">略</summary><description>安全的备用摘要</description>'),
            item(4, excerpt="<text>不要收录正文</text>")))
        self.assertEqual([post.get("summary") for post in posts],
                         ["你好 月亮 & 星星", "来自地球的信。", "安全的备用摘要", None])
        self.assertNotIn("private", str(posts))

    def test_discard_unsafe_summary_without_losing_post_or_logging_content(self):
        fields = [
            "<summary>正文前缀<script>hidden</script></summary>",
            "<description><![CDATA[<img src='test'>]]></description>",
            '<description type="html">hidden</description>',
            '<summary private="true">hidden</summary>',
            "<summary>hidden&#x202E;txt</summary>",
        ]
        for text in ("javascript:alert(1)", "https://example.org/r", "//example.org/s",
                     "联系 someone@example.org", "网址 example.org请看", "订阅链接 feedwe.top",
                     "访问ＨＴＴＰＳ：／／example.org", "https%3A%2F%2Fhidden", "&lt;script&gt;",
                     "私密内容", "private summary", "API_KEY=hidden", "token=hidden",
                     "密码 hidden", "x" * 36, "文" * (mail.MAX_SUMMARY + 1)):
            fields.append(f"<description>{escape(text)}</description>")
        with redirect_stderr(StringIO()) as log:
            posts = mail.parse_feed(feed(*(item(i, excerpt=field)
                                           for i, field in enumerate(fields, 1))))
        self.assertEqual(len(posts), len(fields))
        self.assertTrue(all(set(post) == {"title", "url", "date"} for post in posts))
        self.assertEqual(log.getvalue(), "")

    def test_all_posts_beijing_date_stable_ties_and_url_dedup(self):
        items = [item(i, f"文章 {i}", url=link(i) + "&chksm=da34&key=private#rd")
                 for i in range(1, 9)]
        posts = mail.parse_feed(feed(item(9, stamp="Mon, 28 Dec 2026 15:59:00 GMT"),
                                     *items, item(1, "新标题"), item(1, "另一篇", url=link(1, 2))))
        self.assertEqual(len(posts), 10)
        self.assertEqual(posts[0], {"title": "文章 1", "url": link(1) + "&chksm=da34",
                                    "date": "2026-12-29"})
        self.assertEqual([p["title"] for p in posts[:8]], [f"文章 {i}" for i in range(1, 9)])
        self.assertEqual(posts[8]["url"], link(1, 2))
        self.assertEqual(posts[-1]["date"], "2026-12-28")
        self.assertNotIn("private", str(posts))

    def test_reject_foreign_sources_bad_urls_and_incomplete_items(self):
        urls = [link(2).replace(mail.BIZ, "foreign"),
                link(2).replace(".com/", ".com.invalid/"),
                link(2).replace("https:", "http:"),
                link(2).replace("mp.", "other@mp."),
                link(2) + "&__biz=other", link(2) + "&mid=45", link(2) + "&idx=3",
                link(2).replace("idx=1", "idx=x"), link(2).replace("sn=", "sn=!"),
                mail.ARTICLE + "/opaque", link(2) + "&chksm=bad!"]
        invalid = [item(2, url=url) for url in urls]
        invalid.extend([item(2, account="他人"), item(2, ""), item(2, stamp=""),
                        item(2, stamp="Mon, 28 Dec 2026 16:05:00"), "<item/>"])
        with redirect_stderr(StringIO()) as log:
            posts = mail.parse_feed(feed(*invalid, item(1)))
        self.assertEqual([p["url"] for p in posts], [link(1)])
        self.assertIn(f"ignored {len(invalid)}", log.getvalue())
        self.assertNotIn("foreign", log.getvalue())

    def test_only_one_https_get_no_redirect_and_size_limit(self):
        with patch.object(mail, "HTTPSConnection") as client:
            for url in [FEED + "&x=y", FEED + "#f", FEED.replace("https:", "http:"),
                        FEED.replace(".top/", ".top.evil/"), FEED.replace(TOKEN, ".."),
                        FEED.replace(TOKEN, "id/child"), FEED.replace("WECHAT", "OTHER")]:
                with self.assertRaises(ValueError):
                    mail.fetch(url)
            client.assert_not_called()
            connection = client.return_value
            response = connection.getresponse.return_value.__enter__.return_value
            response.status = 302
            with self.assertRaises(ValueError):
                mail.fetch(FEED)
            client.assert_called_once_with("feedwe.top", timeout=mail.TIMEOUT)
            connection.request.assert_called_once_with("GET", f"/api/rss/{TOKEN}?platform=WECHAT")
            connection.close.assert_called_once()
            response.read.assert_not_called()
            response.status = 200
            response.read.return_value = b"012345678"
            with patch.object(mail, "MAX_BYTES", 8), self.assertRaises(ValueError):
                mail.fetch(FEED)
            response.read.assert_called_once_with(9)
            response.read.return_value = feed(item(1))
            self.assertEqual(mail.fetch(FEED), response.read.return_value)


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "scripts").mkdir()
        self.archive = self.root / "scripts/wechat_articles.json"
        self.readme = self.root / "README.md"
        self.old = [{"title": "早期文章", "url": mail.ARTICLE + "/_short-Link", "date": "2026-12-25"},
                    {"title": "保留标题", "url": link(1), "date": "2026-12-29"}]
        self.archive.write_text(json.dumps(self.old), encoding="utf-8")
        self.readme.write_bytes(f"header\r\n{mail.START}\nold\n{mail.END}\r\nfooter".encode())

    def snapshot(self):
        return {file: file.read_bytes() for file in self.root.rglob("*") if file.is_file()}

    def add_page(self):
        page = self.root / "docs/planets/index.html"
        page.parent.mkdir(parents=True)
        page.write_bytes((f'<main><!-- product-atlas:start -->planets<!-- product-atlas:end -->\r\n'
                          f'<section id="mail">{mail.START}old{mail.END}</section>\r\n</main>').encode())
        return page

    def run_cli(self, data=None, *, offline=False, url=FEED, error=None):
        log = StringIO()
        with patch.object(mail, "ROOT", self.root), patch.dict(os.environ, {"WECHAT_RSS_URL": url}), \
                patch.object(mail, "fetch", return_value=data, side_effect=error) as fetch, \
                redirect_stdout(log), redirect_stderr(log):
            status = mail.main(["--offline"] if offline else [])
            if offline or not url:
                fetch.assert_not_called()
        self.assertNotIn(TOKEN, log.getvalue())
        return status, log.getvalue()

    def test_offline_read_only_archive_escaped_full_table_and_marker_boundaries(self):
        self.old[0]["title"] = '<script> & "文字"\n下一行'
        self.archive.write_text(json.dumps(self.old), encoding="utf-8")
        previous = self.archive.read_bytes()
        status, log = self.run_cli(offline=True)
        self.assertEqual(status, 0)
        self.assertIn("received=0 added=0 total=2", log)
        self.assertEqual(self.archive.read_bytes(), previous)
        text = self.readme.read_bytes().decode()
        self.assertTrue(text.startswith(f"header\r\n{mail.START}\n<h2>🌙 月球来信 · {mail.ACCOUNT}</h2>"))
        self.assertTrue(text.endswith(f"\n{mail.END}\r\nfooter"))
        self.assertIn(">文章</th>", text)
        self.assertIn(">发布日期</th>", text)
        self.assertIn("&lt;script&gt; &amp; &quot;文字&quot; 下一行", text)
        self.assertIn(escape(link(1)), text)
        self.assertLess(text.index("保留标题"), text.index("&lt;script&gt;"))
        self.assertNotIn("<details", text)

    def test_offline_reader_is_static_escaped_and_keeps_original_table(self):
        page = self.add_page()
        self.old[1].update(title='新信 <svg onload="x">', summary="月球 & 星系")
        self.archive.write_text(json.dumps(self.old), encoding="utf-8")
        original = self.archive.read_bytes()
        self.assertEqual(self.run_cli(offline=True)[0], 0)
        reader = page.read_bytes().decode()
        self.assertTrue(reader.startswith('<main><!-- product-atlas:start -->planets<!-- product-atlas:end -->\r\n'))
        self.assertTrue(reader.endswith(f"{mail.END}</section>\r\n</main>"))
        self.assertIn(mail.ACCOUNT, reader)
        self.assertIn("共 2 篇", reader)
        self.assertIn("新信 &lt;svg onload=&quot;x&quot;&gt;", reader)
        self.assertIn("月球 &amp; 星系", reader)
        self.assertEqual(reader.count('<option value="2026-12">'), 1)
        self.assertEqual(reader.count('<details name="moon-letter" open>'), 1)
        self.assertLess(reader.index("新信"), reader.index("早期文章"))
        self.assertEqual(reader.count("微信阅读全文"), 2)
        self.assertEqual(reader.count('target="_blank" rel="noopener noreferrer"'), 2)
        self.assertIn('<time datetime="2026-12-29">2026.12.29</time>', reader)
        self.assertNotIn("<script", reader)
        self.assertNotIn(" style=", reader)
        self.assertIn(escape(link(1)), reader)
        self.assertEqual(self.archive.read_bytes(), original)
        self.assertNotIn("月球 &amp; 星系", self.readme.read_text(encoding="utf-8"))
        before = self.snapshot()
        self.assertEqual(self.run_cli(offline=True)[0], 0)
        self.assertEqual(before, self.snapshot())

    def test_summary_backfill_requires_matching_account_link_title_date_and_signature(self):
        page = self.add_page()
        excerpt = "<summary>原摘要</summary>"
        first = self.snapshot()
        for conflicting_item in (
            item(1, "改过标题", excerpt=excerpt),
            item(1, "保留标题", excerpt=excerpt, stamp="Mon, 28 Dec 2026 14:00:00 GMT"),
            item(1, "保留标题", excerpt=excerpt, url=link(1).replace("a" * 32, "b" * 32)),
            item(2, "早期文章", excerpt=excerpt, stamp="Fri, 25 Dec 2026 03:00:00 GMT"),
        ):
            self.assertEqual(self.run_cli(feed(conflicting_item))[0], 0)
            self.assertEqual(self.archive.read_bytes(), first[self.archive])
            self.assertNotIn("原摘要", page.read_text(encoding="utf-8"))
        readme = self.readme.read_bytes()
        status, log = self.run_cli(feed(item(1, "保留标题", excerpt=excerpt, url=link(1) + "&chksm=da34")))
        self.assertEqual(status, 0)
        self.assertIn("added=0", log)
        self.assertEqual(json.loads(self.archive.read_bytes()), [dict(self.old[1], summary="原摘要"), self.old[0]])
        self.assertEqual(self.readme.read_bytes(), readme)
        self.assertIn("原摘要", page.read_text(encoding="utf-8"))
        previous = self.snapshot()
        self.assertEqual(self.run_cli(feed(item(1, "保留标题", excerpt="<summary>改过摘要</summary>")))[0], 0)
        self.assertEqual(previous, self.snapshot())

    def test_safe_new_article_and_subscription_token_in_otherwise_plain_text(self):
        page = self.add_page()
        self.assertEqual(self.run_cli(feed(
            item(2, excerpt="<description>新来信摘要</description>", stamp="Mon, 30 Nov 2026 14:00:00 GMT"),
            item(3, excerpt=f"<summary>不公开 {TOKEN}</summary>")))[0], 0)
        posts = json.loads(self.archive.read_bytes())
        self.assertEqual(posts[-1]["summary"], "新来信摘要")
        self.assertNotIn("summary", next(post for post in posts if post["url"] == link(3)))
        self.assertNotIn(TOKEN.encode(), b"".join(self.snapshot().values()))
        html = page.read_text(encoding="utf-8")
        self.assertIn('<option value="2026-11">', html)
        self.assertIn("新来信摘要", html)
        self.assertNotIn("新来信摘要", self.readme.read_text(encoding="utf-8"))

    def test_append_only_short_link_match_replay_and_shrinking_feed(self):
        data = feed(item(1, "被修改"), item(2, "第二篇"),
                    item(3, "早期文章", stamp="Fri, 25 Dec 2026 03:00:00 GMT"))
        status, log = self.run_cli(data)
        self.assertEqual(status, 0)
        self.assertIn("received=3 added=1 total=3", log)
        self.assertEqual(json.loads(self.archive.read_bytes()), [
            self.old[1], {"title": "第二篇", "url": link(2), "date": "2026-12-29"}, self.old[0]])
        self.assertNotIn(TOKEN.encode(), self.archive.read_bytes() + self.readme.read_bytes())
        first = self.snapshot()
        for sample in [data, feed(item(2, "另一个标题"))]:
            self.assertEqual(self.run_cli(sample)[0], 0)
            self.assertEqual(first, self.snapshot())

    def test_fetch_failure_empty_and_untrusted_feeds_keep_both_files(self):
        before = self.snapshot()
        for args in [{"url": ""}, {"error": TimeoutError(FEED)}, {"data": b"not XML"},
                     {"data": feed()}, {"data": feed(item(2, account="others"))},
                     {"data": b"<!DOCTYPE rss>" + feed(item(1))}, {"data": feed(item(1, TOKEN))}]:
            status, log = self.run_cli(**args)
            self.assertNotEqual(status, 0)
            self.assertIn("::warning::", log)
            self.assertEqual(before, self.snapshot())

    def test_invalid_archive_or_markers_do_not_write(self):
        for value in [[], {}, [None], [dict(self.old[0], date="2026-02-31")],
                      [dict(self.old[0], url="https://example.com/")], [dict(self.old[0], key=TOKEN)],
                      [dict(self.old[1], summary=["invalid"])], [dict(self.old[1], summary="<script>")]]:
            self.archive.write_text(json.dumps(value), encoding="utf-8")
            before = self.snapshot()
            self.assertNotEqual(self.run_cli(feed(item(2)))[0], 0)
            self.assertEqual(before, self.snapshot())
        self.archive.write_text(json.dumps(self.old), encoding="utf-8")
        for marks in ["", mail.END + mail.START, mail.START * 2 + mail.END]:
            self.readme.write_text(marks, encoding="utf-8")
            before = self.snapshot()
            self.assertNotEqual(self.run_cli(feed(item(2)))[0], 0)
            self.assertEqual(before, self.snapshot())

    def test_rollback_after_readme_replace_fails(self):
        before = self.snapshot()
        replace = os.replace

        def fail_readme(source, target):
            if target == self.readme:
                raise OSError(FEED)
            replace(source, target)

        with patch.object(mail.os, "replace", side_effect=fail_readme):
            self.assertNotEqual(self.run_cli(feed(item(2)))[0], 0)
        self.assertEqual(before, self.snapshot())

    def test_invalid_page_markers_stop_every_write_and_page_failure_rolls_back(self):
        page = self.add_page()
        original = page.read_bytes()
        for marks in ["", mail.END + mail.START, mail.START * 2 + mail.END,
                      mail.START + "<!-- product-atlas:start -->" + mail.END,
                      "<!-- product-atlas:start -->" + mail.START + mail.END + "<!-- product-atlas:end -->"]:
            page.write_text(marks, encoding="utf-8")
            before = self.snapshot()
            self.assertNotEqual(self.run_cli(feed(item(2)))[0], 0)
            self.assertEqual(before, self.snapshot())
        page.write_bytes(original)
        before = self.snapshot()
        replace = os.replace

        def fail_page(source, target):
            if target == page:
                raise OSError(FEED)
            replace(source, target)

        with patch.object(mail.os, "replace", side_effect=fail_page):
            self.assertNotEqual(self.run_cli(feed(item(2)))[0], 0)
        self.assertEqual(before, self.snapshot())

    def test_partial_rollback_failure_still_restores_archive_and_warns(self):
        page = self.add_page()
        before = self.snapshot()
        replace = os.replace

        def fail_page_and_readme_restore(source, target):
            if target == page or (target == self.readme and Path(source).read_bytes() == before[self.readme]):
                raise OSError(FEED)
            replace(source, target)

        with patch.object(mail.os, "replace", side_effect=fail_page_and_readme_restore):
            status, log = self.run_cli(feed(item(2)))
        self.assertNotEqual(status, 0)
        self.assertIn("rollback incomplete", log)
        self.assertEqual(self.archive.read_bytes(), before[self.archive])
        self.assertEqual(page.read_bytes(), before[page])


if __name__ == "__main__":
    unittest.main()
