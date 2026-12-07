"""Refresh the product atlas from the account's public repositories."""
from html import escape
import json
from pathlib import Path
from random import Random
import subprocess
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
PROJECTS = Path("assets/projects")
GENERATED = PROJECTS / "auto"
START, END = "<!-- product-atlas:start -->", "<!-- product-atlas:end -->"
# Repository IDs survive renames. Keep the hand-drawn stars for these projects.
ORIGINALS = {
    1484575922: ("atlas-flight-deck.svg", "γ 驾驶舱 · MoonPostman1。3D 飞船驾驶舱与产品星图。进入主页仓库。"),
    1480954133: ("atlas-imaging.svg", "α 影像舱 · 镜场。把一张商品照变成一组场景图。进入仓库。"),
    1481012131: ("atlas-writing.svg", "β 编辑舱 · 升维写作台。从零散素材到可导出的文章。进入仓库。"),
}
PALETTE = ("#79eee2", "#f5a3cd", "#abafff", "#8bcaff", "#f3cc92")


def shorten(text, budget):
    """Limit text width, counting East Asian wide characters as two cells."""
    widths = [2 if unicodedata.east_asian_width(char) in ("W", "F") else 1 for char in text]
    if sum(widths) <= budget:
        return text
    used = 0
    for index, width in enumerate(widths):
        used += width
        if used > budget - 2:
            return text[:index].rstrip() + "…"


def star_card(repo, description):
    rng = Random(repo["id"])
    color = rng.choice(PALETTE)
    points = [(226 + i * 27, rng.randint(27, 78)) for i in range(6)]
    route = " ".join(f"{x},{y}" for x, y in points)
    nodes = "".join(f'<circle cx="{x}" cy="{y}" r="2"/>' for x, y in points)
    dust = "".join(f'<circle cx="{rng.randrange(12,378)}" cy="{rng.randrange(10,128)}" r=".85"/>' for _ in range(35))
    x, y = points[3]
    name = escape(repo["name"])
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="390" height="180" viewBox="0 0 390 180" role="img" aria-labelledby="title desc">
<title id="title">{name}</title><desc id="desc">{escape(description)}</desc>
<defs><radialGradient id="glow" cx="80%" cy="20%" r="80%"><stop stop-color="{color}" stop-opacity=".19"/><stop offset="1" stop-color="{color}" stop-opacity="0"/></radialGradient></defs>
<rect width="390" height="180" fill="#0b1220"/><rect x="1" y="1" width="388" height="178" rx="12" fill="url(#glow)" stroke="#35465a"/>
<g fill="#c9dcec" opacity=".55">{dust}</g>
<polyline points="{route}" fill="none" stroke="{color}" stroke-opacity=".7"/><g fill="{color}">{nodes}</g>
<g transform="translate({x} {y})"><ellipse rx="33" ry="14" transform="rotate(-28)" fill="none" stroke="{color}" stroke-opacity=".26"/><circle r="10" fill="none" stroke="{color}" stroke-opacity=".5"/><path d="M0 -11 2 -2 11 0 2 2 0 11 -2 2 -11 0 -2 -2Z" fill="{color}"/></g>
<g font-family="system-ui,'PingFang SC','Microsoft YaHei',sans-serif">
<text x="20" y="34" fill="{color}" font-size="14">✦　产品舱</text>
<text x="20" y="82" fill="#f2f6fa" font-family="monospace" font-size="21" font-weight="700">{escape(shorten(repo["name"], 16))}</text>
<text x="20" y="115" fill="#c4d0dd" font-family="monospace" font-size="15">{escape(shorten(description, 36))}</text>
<path d="M20 135H370" stroke="#35465a"/>
<text x="20" y="161" font-family="monospace" font-size="11" fill="#9facbf" letter-spacing="1.3">LUNAR MAIL / ATLAS</text>
<text x="369" y="162" text-anchor="end" fill="{color}" font-size="14">进入仓库 ↗</text></g></svg>
'''


def replace_atlas(document, body):
    before, content = document.read_text().split(START)
    _, after = content.split(END)
    document.write_text(f'{before}{START}\n{body}\n{END}{after}')


def sync(root, owner, repositories):
    repos = [r for r in repositories if not (r["private"] or r["fork"] or r["archived"])
             and (r["id"] in ORIGINALS or r["name"].casefold() not in {owner.casefold(), ".github"})]
    repos.sort(key=lambda r: (r["id"] not in ORIGINALS, r["created_at"], r["id"]))
    links, site_links, cards = [], [], {}
    raw_assets = f"https://raw.githubusercontent.com/{owner}/{owner}/main/"
    for repo in repos:
        rid = repo["id"]
        if rid in ORIGINALS:
            filename, alt = ORIGINALS[rid]
            path = PROJECTS / filename
        else:
            description = " ".join((repo["description"] or "").split()) or repo["language"] or "公开项目"
            path = GENERATED / f"{rid}.svg"
            cards[path] = star_card(repo, description)
            alt = f'{repo["name"]} · {description}。进入仓库。'
        href = escape(repo["html_url"])
        for prefix, target in (("./", links), (raw_assets, site_links)):
            target.append(f'<a href="{href}"><img src="{prefix}{path.as_posix()}" width="390" alt="{escape(alt)}"></a>')
    if cards:
        (root / GENERATED).mkdir(parents=True, exist_ok=True)
    for path, svg in cards.items():
        (root / path).write_text(svg)
    for old in (root / GENERATED).glob("*.svg"):
        if old.stem.isdigit() and old.relative_to(root) not in cards:
            old.unlink()
    body = '\n'.join(['<p align="center">', *links, '</p>'])
    replace_atlas(root / 'README.md', body)
    replace_atlas(root / 'docs/index.html', '\n'.join(site_links))


if __name__ == "__main__":
    import os
    owner = os.environ["GITHUB_REPOSITORY_OWNER"]
    pages = subprocess.check_output(["gh", "api", "--paginate", "--slurp",
                                     f"users/{owner}/repos?type=owner&per_page=100"])
    sync(ROOT, owner, [repo for page in json.loads(pages) for repo in page])
