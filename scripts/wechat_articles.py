"""Merge public WeChat posts and refresh the profile table and lunar reader."""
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
from unicodedata import normalize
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
MAX_SUMMARY = 240
UNSAFE_SUMMARY = re.compile(
    r"[<>@\\]|//|(?:https?|ftp|file|javascript|data|mailto|tel)\s*:|"
    r"[a-z0-9-]+\.[a-z]{2,}|(?:\d{1,3}\.){3}\d{1,3}|"
    r"&(?:#\d+|#x[\da-f]+|[a-z]+);|%[\da-f]{2}|"
    r"private|confidential|secret|password|passwd|api[_ -]?key|access[_ -]?token|"
    r"feedwe|bearer\s|(?:key|token|auth|cookie|session|sign)\s*[:=]|"
    r"私密|机密|密钥|秘钥|密码|验证码|仅限内部|内部资料|禁止外传|仅自己可见|"
    r"[a-z0-9_-]{32,}|\d{11,}", re.IGNORECASE)


def plain_summary(value):
    """Only short, public plain text. Never salvage markup, URLs or credential-like data."""
    if not isinstance(value, str) or len(value) > MAX_SUMMARY:
        return ""
    text = " ".join(value.split())
    if not text.isprintable() or UNSAFE_SUMMARY.search(normalize("NFKC", text)):
        return ""
    return text


def feed_summary(item):
    for name in ("summary", "description"):
        field = item.find(name)
        if (field is None or len(field) or set(field.attrib) - {"type"}
                or field.get("type", "text") not in ("text", "text/plain")):
            continue
        summary = plain_summary(field.text)
        if summary:
            return summary
    return ""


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
    """Keep reviewed metadata. Only backfill a missing summary on an exact match."""
    result, seen, short_posts = [], {}, set()
    for rows, archived in ((archive, True), (incoming, False)):
        for row in rows:
            if not isinstance(row, dict) or set(row) - {"summary"} != {"title", "url", "date"}:
                raise ValueError("Invalid archive row")
            title, url, day = row["title"], row["url"], row["date"]
            if not all(isinstance(v, str) and v.strip() for v in (title, url, day)):
                raise ValueError("Missing article field")
            if date.fromisoformat(day).isoformat() != day:
                raise ValueError("Invalid archive date")
            public, identity = article_link(url, archived=archived)
            summary = plain_summary(row.get("summary"))
            if archived and "summary" in row and not summary:
                raise ValueError("Invalid archive summary")
            # Only manually verified short URLs lack a mid/idx to match against RSS.
            alias = (title, day)
            if not archived and alias in short_posts:
                continue
            if identity in seen:
                known = seen[identity]
                if (summary and "summary" not in known and alias == (known["title"], known["date"])
                        and public.partition("&chksm=")[0] == known["url"].partition("&chksm=")[0]):
                    known["summary"] = summary
                continue
            if public.startswith(ARTICLE + "/"):
                short_posts.add(alias)
            post = dict(title=title, url=public, date=day)
            if summary:
                post["summary"] = summary
            seen[identity] = post
            result.append(post)
    return sorted(result, key=lambda row: row["date"], reverse=True)


def parse_feed(data: bytes) -> list[dict]:
    """Read only public title, link, Beijing publication day and optional plain summary."""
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
            post = dict(title=title, url=url, date=stamp.astimezone(LOCAL).date().isoformat())
            summary = feed_summary(item)
            if summary:
                post["summary"] = summary
            articles.append(post)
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


def reader(articles):
    """The complete archive remains readable with native disclosures and no JS."""
    months = dict.fromkeys(post["date"][:7] for post in articles)
    options = ['<option value="">全部月份</option>']
    for month in months:
        options.append(f'<option value="{month}">{month[:4]} 年 {month[5:]} 月</option>')
    letters = []
    for number, post in enumerate(articles, 1):
        day = post["date"]
        title = escape(" ".join(post["title"].split()))
        summary = plain_summary(post.get("summary"))
        excerpt = f'\n          <p>{escape(summary)}</p>' if summary else ""
        opened = " open" if number == 1 else ""
        letters.append(f'''    <li data-month="{day[:7]}">
      <details name="moon-letter"{opened}>
        <summary>
          <span class="mail-number" aria-hidden="true">{number:02d}</span>
          <span class="mail-title">{title}</span>
          <time datetime="{day}">{day.replace("-", ".")}</time>
          <span class="mail-toggle" aria-hidden="true"></span>
        </summary>
        <div class="mail-preview">{excerpt}
          <a href="{escape(post["url"])}" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer"
             aria-label="在微信公众平台阅读全文（新窗口）">微信阅读全文
            <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 13 13 3M4 3h9v9"/></svg>
          </a>
        </div>
      </details>
    </li>''')
    return '\n'.join([f'''<div class="mail-reader">
  <div class="mail-head">
    <div class="mail-meta">
      <p class="mail-caption" aria-hidden="true">
        <svg viewBox="0 0 30 22"><path d="M19 4H2v16h24V10M2 4l12 9 7-5M25 1v6m-3-3h6"/></svg>
        LUNAR LETTERS
      </p>
      <div class="mail-filter" hidden>
        <select aria-label="按月份筛选来信">{"".join(options)}</select>
        <svg viewBox="0 0 14 8" aria-hidden="true"><path d="m1 1 6 6 6-6"/></svg>
      </div>
    </div>
    <div class="mail-heading">
      <h2 tabindex="-1">{ACCOUNT}</h2>
      <output aria-live="polite" aria-atomic="true">共 {len(articles)} 篇</output>
    </div>
  </div>
  <ol class="mail-list" role="list" aria-label="按发布日期倒序排列的来信">''',
        *letters, '  </ol>', '</div>'])


def replace_section(original, body):
    text = original.decode("utf-8")
    if text.count(START) != 1 or text.count(END) != 1:
        raise ValueError("Expected one moon-mail section")
    before, section = text.split(START)
    old, after = section.split(END)
    if ("<!-- product-atlas:" in old
            or before.rfind("<!-- product-atlas:start -->") > before.rfind("<!-- product-atlas:end -->")):
        raise ValueError("Overlapping page sections")
    return f"{before}{START}\n{body}\n{END}{after}".encode("utf-8")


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
    # Validate every target before writing. Offline rendering never rewrites the archive.
    changes = []
    if articles != previous:
        content = json.dumps(articles, ensure_ascii=False, indent=2) + "\n"
        changes.append((archive, original, content.encode("utf-8")))
    page = root / "docs/planets/index.html"
    for path, render in ((readme, table), (page, reader)):
        if path == page and not path.exists():
            continue
        source = path.read_bytes()
        rendered = replace_section(source, render(articles))
        if source != rendered:
            changes.append((path, source, rendered))
    written = []
    try:
        for path, source, rendered in changes:
            replace_file(path, rendered)
            written.append((path, source))
    except OSError:
        # A failed restoration of one view must not prevent restoring the remaining files.
        rollback_failed = False
        for path, source in reversed(written):
            try:
                replace_file(path, source)
            except OSError:
                rollback_failed = True
        if rollback_failed:
            print("::warning::WeChat file rollback incomplete. Check local changes.", file=sys.stderr)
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
            for row in incoming:
                if token in row.get("summary", ""):
                    del row["summary"]
        except Exception:
            # HTTP and XML exceptions can contain the private subscription URL.
            print("::warning::WeChat fetch failed or no valid articles. Archive kept.", file=sys.stderr)
            return 1
    try:
        sync(ROOT, incoming)
    except (OSError, ValueError, RecursionError):
        print("::warning::WeChat archive or its pages could not be updated.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
