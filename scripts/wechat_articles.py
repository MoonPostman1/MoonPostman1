"""Append verified WeChat posts to the profile archive and refresh its README table."""
import argparse
from datetime import date, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import escape
from http.client import HTTPSConnection
import json
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from urllib.parse import parse_qs
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
START, END = "<!-- moon-mail:start -->", "<!-- moon-mail:end -->"
ACCOUNT = "月亮小邮的碎碎念"
BIZ = "MzcwMDUzMTQ0Nw=="
ARTICLE = "https://mp.weixin.qq.com/s"
FEED = re.compile(r"https://feedwe\.top/api/rss/([A-Za-z0-9._~-]+)\?platform=WECHAT")
LOCAL = timezone(timedelta(hours=8))
MAX_BYTES = 8 * 1024 * 1024
TIMEOUT = 12


def fetch(url):
    match = FEED.fullmatch(url)
    if not match or match[1] in {".", ".."}:
        raise ValueError("Invalid RSS configuration")
    # Direct HTTPS GET. http.client never follows Location or consults proxy settings.
    connection = HTTPSConnection("feedwe.top", timeout=TIMEOUT)
    try:
        connection.request("GET", f"/api/rss/{match[1]}?platform=WECHAT")
        with connection.getresponse() as response:
            if response.status != 200:
                raise ValueError("RSS request failed")
            data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise ValueError("RSS response too large")
            return data
    finally:
        connection.close()


def article_link(url, *, archived=False):
    """Return a public URL and its stable identity. Short links require manual review."""
    if archived and re.fullmatch(r"https://mp\.weixin\.qq\.com/s/[A-Za-z0-9_-]+", url):
        return url, url
    if not url.startswith(ARTICLE + "?") or any(c.isspace() for c in url):
        raise ValueError("Invalid article link")
    params = parse_qs(url.split("?", 1)[1].split("#", 1)[0], keep_blank_values=True,
                      max_num_fields=64)
    if params.get("__biz") != [BIZ]:
        raise ValueError("Unexpected account")
    public = f"{ARTICLE}?__biz={BIZ}"
    for name, pattern in (("mid", r"[1-9][0-9]*"), ("idx", r"[1-9][0-9]*"),
                          ("sn", r"[0-9a-fA-F]{32}"), ("chksm", r"[0-9a-fA-F]+")):
        if name == "chksm" and name not in params:
            continue
        values = params.get(name, [])
        if len(values) != 1 or not re.fullmatch(pattern, values[0]):
            raise ValueError("Invalid article parameters")
        public += f"&{name}={values[0]}"
    return public, (params["mid"][0], params["idx"][0])


def merge(archive, incoming):
    """Keep the first known metadata and preserve input order within each day."""
    result, seen, short_posts = [], set(), set()
    for rows, archived in ((archive, True), (incoming, False)):
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"title", "url", "date"}:
                raise ValueError("Invalid archive row")
            title, url, day = row["title"], row["url"], row["date"]
            if not all(isinstance(v, str) and v.strip() for v in (title, url, day)):
                raise ValueError("Missing article field")
            if date.fromisoformat(day).isoformat() != day:
                raise ValueError("Invalid archive date")
            public, identity = article_link(url, archived=archived)
            # Only manually verified short URLs lack a mid/idx to match against RSS.
            alias = (title, day)
            if identity in seen or (not archived and alias in short_posts):
                continue
            if public.startswith(ARTICLE + "/"):
                short_posts.add(alias)
            seen.add(identity)
            result.append(dict(title=title, url=public, date=day))
    return sorted(result, key=lambda row: row["date"], reverse=True)


def parse_feed(data: bytes) -> list[dict]:
    """Read only public title, article link and Beijing publication day from RSS 2.0."""
    if len(data) > MAX_BYTES:
        raise ValueError("RSS response too large")
    xml = data.decode("utf-8-sig")
    if "<!DOCTYPE" in xml or "<!ENTITY" in xml or "\x00" in xml:
        raise ValueError("Invalid RSS XML")
    root = ElementTree.fromstring(xml)
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("Expected RSS")
    articles = []
    ignored = 0
    for item in root.findall("channel/item"):
        try:
            title = (item.findtext("title") or "").strip()
            prefix = f"[{ACCOUNT}]"
            if not title.startswith(prefix):
                raise ValueError("Unexpected account prefix")
            title = title[len(prefix):].strip()
            url, _ = article_link((item.findtext("link") or "").strip())
            stamp = parsedate_to_datetime((item.findtext("pubDate") or "").strip())
            if not title or stamp.tzinfo is None:
                raise ValueError("Incomplete article")
            articles.append(dict(title=title, url=url, date=stamp.astimezone(LOCAL).date().isoformat()))
        except (ValueError, OverflowError, TypeError):
            ignored += 1
    if ignored:
        print(f"::warning::WeChat ignored {ignored} invalid or unrelated items.", file=sys.stderr)
    return merge([], articles)


def table(articles):
    rows = [f"<h2>🌙 月球来信 · {ACCOUNT}</h2>", "<table>",
            '<thead><tr><th align="left" width="80%">文章</th>'
            '<th align="center" width="20%">发布日期</th></tr></thead>', "<tbody>"]
    for post in articles:
        title = escape(" ".join(post["title"].split()))
        rows.append(f'<tr><td><a href="{escape(post["url"])}">{title}</a></td>'
                    f'<td align="center">{post["date"]}</td></tr>')
    return "\n".join([*rows, "</tbody>", "</table>"])


def replace_file(path, data):
    """Replace a complete file on the same volume; a failed write leaves it intact."""
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(data)
            tmp.close()
            os.chmod(tmp.name, path.stat().st_mode & 0o777)
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def sync(root, incoming):
    archive = root / "scripts/wechat_articles.json"
    readme = root / "README.md"
    original = archive.read_bytes()
    records = json.loads(original)
    if not isinstance(records, list) or not records:
        raise ValueError("Missing reviewed archive")
    previous = merge(records, [])
    articles = merge(previous, incoming)
    added = len(articles) - len(previous)
    text = readme.read_bytes().decode("utf-8")
    if text.count(START) != 1 or text.count(END) != 1:
        raise ValueError("Expected one moon-mail section")
    before, section = text.split(START)
    _, after = section.split(END)
    rendered = f"{before}{START}\n{table(articles)}\n{END}{after}"
    # Validate and render both outputs before touching either file.
    if added:
        content = json.dumps(articles, ensure_ascii=False, indent=2) + "\n"
        replace_file(archive, content.encode("utf-8"))
    try:
        if rendered != text:
            replace_file(readme, rendered.encode("utf-8"))
    except OSError:
        if added:
            replace_file(archive, original)
        raise
    print(f"WeChat received={len(incoming)} added={added} total={len(articles)}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Render only the reviewed local archive")
    args = parser.parse_args(argv)
    incoming = []
    if not args.offline:
        url = os.environ.get("WECHAT_RSS_URL")
        if not url:
            print("::warning::WECHAT_RSS_URL is missing. WeChat sync skipped.", file=sys.stderr)
            return 1
        try:
            incoming = parse_feed(fetch(url))
            token = FEED.fullmatch(url)[1]
            if not incoming or any(token in row["title"] or token in row["url"] for row in incoming):
                raise ValueError("No safe articles")
        except Exception:
            # HTTP and XML exceptions can contain the private subscription URL.
            print("::warning::WeChat fetch failed or no valid articles. Archive kept.", file=sys.stderr)
            return 1
    try:
        sync(ROOT, incoming)
    except (OSError, ValueError, RecursionError):
        print("::warning::WeChat archive or README could not be updated.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
