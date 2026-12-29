"""Publish the same public projects on the GitHub profile and both Pages views."""
from datetime import datetime, timedelta, timezone
from html import escape
import json
import os
from pathlib import Path
import subprocess
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
CATALOG = {int(k): v for k, v in json.loads(
    (ROOT / "scripts/projects.json").read_text(encoding="utf-8")).items()}
START, END = "<!-- product-atlas:start -->", "<!-- product-atlas:end -->"
BADGES = Path("docs/badges")
PLANETS = ("pearl", "tide", "lilac", "ocean", "dune", "ember", "frost")
LOCAL = timezone(timedelta(hours=8))


def collect(owner, repositories):
    """Keep stable identities across renames. New products need no manual entry."""
    public = {r["id"]: r for r in repositories
              if not (r["private"] or r["fork"] or r["archived"]) and r["name"] != ".github"}
    ids = [i for i in CATALOG if i in public] + sorted(public.keys() - CATALOG.keys())
    for rid in ids:
        repo = public[rid]
        desc = " ".join((repo.get("description") or "").split())
        language = repo.get("language") or "未标注"
        item = CATALOG.get(rid) or {
            "name": repo["name"],
            "category": "🚀 更多项目",
            "type": "公开项目",
            "planet": PLANETS[(rid % (len(PLANETS) - 1)) + 1],
            "summary": desc or "查看项目仓库，了解使用方法与最新进展。",
            "features": [("主要语言", language), ("项目文档", "在仓库中查看最新的功能说明和使用方法。")],
        }
        date = datetime.fromisoformat((repo.get("pushed_at") or repo["created_at"]).replace("Z", "+00:00"))
        yield dict(item, slug=quote(repo["name"], safe=""),
                   href=f'https://github.com/{quote(owner, safe="")}/{quote(repo["name"], safe="")}',
                   date=date.astimezone(LOCAL).date().isoformat(), stars=int(repo["stargazers_count"]))


def badge(date=None, stars=None):
    """Small static SVGs keep visitor requests on GitHub, including zero stars."""
    if date:
        label, w, split, color = date, 94, 22, "#277959"
        icon = ('<path d="M6 6h10v10H6z M6 9h10 M9 4v3 M13 4v3" '
                'fill="none" stroke="white" stroke-width="1.2" stroke-linejoin="round"/>')
    else:
        label, w, split, color = str(stars), 39 + 7 * len(str(stars)), 22, "#1475bc"
        icon = '<path fill="white" d="M11 3.5l2 4.3 4.8.5-3.5 3.3.9 4.7-4.2-2.2-4.2 2.2.9-4.7-3.5-3.3L9 7.8z"/>'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="20" viewBox="0 0 {w} 20">
<rect width="{w}" height="20" rx="3" fill="#464f59"/><path fill="{color}" d="M{split} 0H{w-3}q3 0 3 3v14q0 3-3 3H{split}z"/>
{icon}<text x="{(w+split)/2}" y="14" fill="white" text-anchor="middle" font-family="Verdana,Arial,sans-serif" font-size="11">{label}</text>
</svg>
'''


def directory(projects, prefix):
    rows = ['<table>', '<thead><tr><th align="left" width="22%">项目</th>'
            '<th align="left" width="54%">做什么</th><th align="center">最近更新</th>'
            '<th align="center">Stars</th></tr></thead>', '<tbody>']
    category = None
    for p in projects:
        if category != p["category"]:
            category = p["category"]
            rows.append(f'<tr><td colspan="4"><strong>{escape(category)}</strong></td></tr>')
        stars, date = p["stars"], p["date"]
        rows.append(f'<tr><td><a href="{p["href"]}"><strong>{escape(p["name"])}</strong></a></td>'
                    f'<td>{escape(p["summary"])}</td>'
                    f'<td align="center"><img src="{prefix}/updated-{date}.svg" alt="{date}"></td>'
                    f'<td align="center"><a href="{p["href"]}/stargazers">'
                    f'<img src="{prefix}/stars-{stars}.svg" alt="★ {stars}"></a></td></tr>')
    return "\n".join([*rows, "</tbody>", "</table>"])


def orbit(projects):
    links, panels = [], []
    for i, p in enumerate(projects):
        name, slug, art = escape(p["name"]), p["slug"], p["planet"]
        links.append(f'''<a class="planet {art}" href="#{slug}">
  <img src="art/{art}.webp" alt="" draggable="false">
  <span class="label">{name}</span>
</a>''')
        facts = "\n".join(f'    <div><dt>{escape(title)}</dt><dd>{escape(text)}</dd></div>'
                          for title, text in p["features"])
        panels.append(f'''<article id="{slug}" class="{art}" aria-labelledby="title-{slug}">
  <p class="overline">{i+1:02d} &nbsp;/&nbsp; {escape(p["type"])}</p>
  <h2 tabindex="-1" id="title-{slug}">{name}</h2>
  <p class="summary">{escape(p["summary"])}</p>
  <dl>
{facts}
  </dl>
  <a class="repo" href="{p["href"]}">查看项目仓库 <span aria-hidden="true">↗</span></a>
</article>''')
    if not links:
        links.append('<a href="../#atlas">暂无公开项目，返回目录</a>')
    return "\n".join(['<nav id="worlds" aria-label="项目星球">', *links, '</nav>',
                      '<section id="details" aria-label="项目功能">', *panels, '</section>'])


def replace_atlas(document, body):
    text = document.read_text(encoding="utf-8")
    before, content = text.split(START)
    _, after = content.split(END)
    document.write_text(f'{before}{START}\n{body}\n{END}{after}', encoding="utf-8")


def sync(root, owner, repositories):
    projects = list(collect(owner, repositories))
    badges = root / BADGES
    badges.mkdir(parents=True, exist_ok=True)
    # Publish the generated pilot badge with the rest of the Pages assets.
    pilot = root / "assets/pilot-id.svg"
    if pilot.is_file():
        (badges / "pilot-id.svg").write_bytes(pilot.read_bytes())
    rendered = {}
    for p in projects:
        rendered[f'updated-{p["date"]}.svg'] = badge(date=p["date"])
        rendered[f'stars-{p["stars"]}.svg'] = badge(stars=p["stars"])
    for file, content in rendered.items():
        (badges / file).write_text(content, encoding="utf-8")
    for pattern in ("updated-*.svg", "stars-*.svg"):
        for old in badges.glob(pattern):
            if old.name not in rendered:
                old.unlink()
    replace_atlas(root / "README.md", directory(projects, "./docs/badges"))
    replace_atlas(root / "docs/index.html", directory(projects, "./badges"))
    replace_atlas(root / "docs/planets/index.html", orbit(projects))


def discover(owner):
    pages = subprocess.check_output(["gh", "api", "--paginate", "--slurp",
                                     f"users/{owner}/repos?type=owner&per_page=100"])
    repos = [repo for page in json.loads(pages) for repo in page]
    # A scheduled commit must not trigger a new date badge for its own repository.
    for repo in repos:
        if repo["name"].casefold() == owner.casefold():
            repo["pushed_at"] = profile_update(owner) or repo["pushed_at"]
            break
    return repos


def profile_update(owner):
    generated = {"Sync lunar product atlas", "Refresh contribution artwork"}
    page = 1
    while True:
        history = json.loads(subprocess.check_output([
            "gh", "api", f"repos/{owner}/{owner}/commits?per_page=100&page={page}"]))
        for entry in history:
            commit = entry["commit"]
            if commit["message"].partition("\n")[0] not in generated:
                return commit["committer"]["date"]
        if len(history) < 100:
            return None
        page += 1


if __name__ == "__main__":
    owner = os.environ["GITHUB_REPOSITORY_OWNER"]
    sync(ROOT, owner, discover(owner))
