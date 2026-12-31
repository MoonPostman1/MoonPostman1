"""Publish the same public projects on the GitHub profile and both Pages views."""
import argparse
from datetime import datetime, timedelta, timezone
from html import escape
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile
from time import monotonic
from urllib.parse import quote

if __package__:
    from .project_readmes import SYSTEMS, classify, compact, extract
else:  # The hourly workflow runs python3 scripts/product_atlas.py directly.
    from project_readmes import SYSTEMS, classify, compact, extract

ROOT = Path(__file__).resolve().parents[1]
CATALOG = {int(k): v for k, v in json.loads(
    (ROOT / "scripts/projects.json").read_text(encoding="utf-8")).items()}
README_CACHE = Path("scripts/project_readmes.json")
START, END = "<!-- product-atlas:start -->", "<!-- product-atlas:end -->"
MAIL_START, MAIL_END = "<!-- moon-mail:start -->", "<!-- moon-mail:end -->"
BADGES = Path("docs/badges")
PLANETS = ("pearl", "tide", "lilac", "ocean", "dune", "ember", "frost",
           "rift", "jade", "storm", "ruby", "nova")
LOCAL = timezone(timedelta(hours=8))


def public_repos(owner, repositories):
    """Use the owner's public list as the only authority, even on cache hits."""
    public, hidden = {}, set()
    for repo in repositories:
        rid = int(repo["id"])
        login = (repo["owner"] or {}).get("login") if "owner" in repo else owner
        if (any(repo.get(key) is not False for key in ("private", "fork", "archived"))
                or repo.get("visibility", "public") != "public"
                or not login or login.casefold() != owner.casefold()
                or repo["name"].casefold() in {".", "..", ".github"}
                or not re.fullmatch(r"[a-zA-Z0-9_.-]+", repo["name"])):
            hidden.add(rid)
            continue
        if rid not in public or (repo.get("updated_at") or "") >= (public[rid].get("updated_at") or ""):
            public[rid] = repo
    return {rid: repo for rid, repo in public.items() if rid not in hidden}


def fetch_readme(owner, repo):
    """Ask GitHub for the default branch README, never follow links inside it."""
    failed = False
    try:
        response = subprocess.check_output([
            "gh", "api", "-i", "-H", "Accept: application/vnd.github.raw+json",
            f'repos/{quote(owner, safe="")}/{repo["name"]}/readme',
        ], stderr=subprocess.DEVNULL, timeout=6)
    except subprocess.CalledProcessError as exc:
        # gh exits nonzero on HTTP errors. Only a real 404 status retires a cached excerpt.
        response, failed = exc.output or b"", True
    if re.match(rb"^HTTP/\S+ 404\b", response):
        return ""
    parts = re.split(rb"\r?\n\r?\n", response, maxsplit=1)
    if failed or len(parts) != 2 or not re.match(rb"^HTTP/\S+ 200\b", parts[0]):
        raise OSError("Invalid GitHub README response")
    return parts[1].decode("utf-8-sig")


def refresh_readmes(owner, public, previous, loader):
    """Keep only public excerpts. Failed revisions remain due on the next run."""
    cache = {}
    deadline = monotonic() + 75  # Reserve time for the rest of the 120s workflow step.
    for rid in sorted(public.keys() - CATALOG.keys()):
        repo = public[rid]
        key = str(rid)
        old = previous.get(key)
        revision = [repo.get("default_branch"), repo.get("pushed_at")]
        data = repo.get("readme")  # Optional offline input, including an empty README.
        if data is None and loader and monotonic() < deadline and (
                not old or old.get("revision") != revision):
            try:
                data = loader(owner, repo)
            except (OSError, subprocess.SubprocessError, UnicodeError):
                print(f"README unavailable for public repository {rid}", file=sys.stderr)
        if data is not None:
            cache[key] = {"revision": revision, **extract(data)}
        elif old:
            cache[key] = old
    return cache


def automatic_item(owner, repo, excerpt):
    features = excerpt.get("features", [])
    summary = excerpt.get("summary") or compact(repo.get("description") or "")
    if not summary and features:
        labels = [label for label, _ in features if not label.startswith("要点 ")]
        summary = "、".join(labels) if len(labels) > 1 else features[0][1]
    if not summary and repo.get("topics"):
        summary = compact(" · ".join(repo["topics"]))
    system = classify(owner, repo, summary, features)
    return {
        "name": repo["name"],
        "system": system,
        "type": SYSTEMS[system].split(" ", 1)[1],
        "planet": "nova",
        "summary": summary or "暂无公开的项目简介。",
        "features": features,
    }


def collect(owner, repositories, *, cache=None, readme_loader=None):
    """Group by theme, then curated order, then stable numeric ID. Offline by default."""
    public = public_repos(owner, repositories)
    excerpts = refresh_readmes(owner, public, cache or {}, readme_loader)
    if cache is not None:
        cache.clear()
        cache.update(excerpts)
    groups = {system: [] for system in SYSTEMS}
    ids = [i for i in CATALOG if i in public] + sorted(public.keys() - CATALOG.keys())
    for rid in ids:
        repo = public[rid]
        item = CATALOG.get(rid) or automatic_item(owner, repo, excerpts.get(str(rid), {}))
        date = datetime.fromisoformat((repo.get("pushed_at") or repo["created_at"]).replace("Z", "+00:00"))
        slug = quote(repo["name"], safe="")
        groups[item["system"]].append(dict(
            item, id=rid, slug=slug, category=SYSTEMS[item["system"]],
            href=f'https://github.com/{quote(owner, safe="")}/{slug}',
            date=date.astimezone(LOCAL).date().isoformat(), stars=int(repo["stargazers_count"])))
    for group in groups.values():
        yield from group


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
    for p in projects:
        name, slug, art = escape(p["name"]), p["slug"], p["planet"]
        attrs = f'data-system="{p["system"]}" data-id="{p["id"]}" data-art="{art}"'
        links.append(f'''<a class="planet {art}" href="#project/{slug}" {attrs}>
  <img src="art/{art}.webp" alt="" draggable="false">
  <span class="label">{name}</span>
</a>''')
        facts = "\n".join(f'    <div><dt>{escape(title)}</dt><dd>{escape(text)}</dd></div>'
                          for title, text in p["features"])
        panels.append(f'''<article id="project/{slug}" class="{art}" aria-labelledby="title/{slug}" {attrs}>
  <p class="overline">{escape(p["type"])}</p>
  <h2 tabindex="-1" id="title/{slug}">{name}</h2>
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


def atlas_parts(document):
    """Require one atlas, disjoint from a complete mail section when present."""
    text = document.read_bytes().decode("utf-8")

    def bounds(start, end):
        if text.count(start) != 1 or text.count(end) != 1 or text.index(start) >= text.index(end):
            raise ValueError(f"Invalid section markers in {document.name}")
        return text.index(start), text.index(end) + len(end)

    left, right = bounds(START, END)
    if "<!-- moon-mail:" in text:
        mail_left, mail_right = bounds(MAIL_START, MAIL_END)
        if left < mail_right and mail_left < right:
            raise ValueError(f"Overlapping sections in {document.name}")
    return text[:left], text[right:]


def replace_file(path, data):
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(data)
            tmp.close()
            os.chmod(tmp.name, path.stat().st_mode & 0o777 if path.exists() else 0o644)
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def publish_files(outputs):
    """Read every target first. Reverse earlier replacements on a later write error."""
    originals = {path: path.read_bytes() if path.exists() else None for path in outputs}
    missing_dirs = {path.parent for path in outputs if not path.parent.exists()}
    written = []
    try:
        for path, data in outputs.items():
            if data != originals[path]:
                replace_file(path, data)
                written.append(path)
    except OSError:
        for path in reversed(written):
            try:
                replace_file(path, originals[path])
            except OSError:
                print(f"::warning::Atlas rollback failed for {path.name}", file=sys.stderr)
        for directory in missing_dirs:
            try:
                directory.rmdir()
            except OSError:
                pass  # Already absent or now contains a file created elsewhere.
        raise


def sync(root, owner, repositories, *, readme_loader=None, preview=False):
    paths = [root / name for name in ("README.md", "docs/index.html", "docs/planets/index.html")]
    sections = [atlas_parts(path) for path in paths]
    cache_file = root / README_CACHE
    cache = json.loads(cache_file.read_text(encoding="utf-8")) if cache_file.exists() else {}
    projects = list(collect(owner, repositories, cache=cache, readme_loader=readme_loader))
    bodies = [directory(projects, "./docs/badges"), directory(projects, "./badges"), orbit(projects)]
    outputs = {
        path: f"{before}{START}\n{body}\n{END}{after}".encode("utf-8")
        for path, (before, after), body in zip(paths, sections, bodies)
    }
    badges = root / BADGES
    pilot = root / "assets/pilot-id.svg"
    if pilot.is_file():
        outputs[badges / "pilot-id.svg"] = pilot.read_bytes()
    for p in projects:
        outputs[badges / f'updated-{p["date"]}.svg'] = badge(date=p["date"]).encode()
        outputs[badges / f'stars-{p["stars"]}.svg'] = badge(stars=p["stars"]).encode()
    if not preview:
        # A local snapshot can be partial or contain fixtures. Never let it retire
        # existing badges or prevent a later fetch of the published README.
        for pattern in ("updated-*.svg", "stars-*.svg"):
            for old in badges.glob(pattern):
                outputs.setdefault(old, None)
        outputs[cache_file] = (json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    publish_files(outputs)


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


def offline_repos(path):
    """Accept a REST list or the pages emitted by gh api --paginate --slurp."""
    rows = json.loads(path.read_bytes())
    if not isinstance(rows, list):
        raise ValueError("Expected a JSON array of repositories")
    if rows and all(isinstance(page, list) for page in rows):
        rows = [repo for page in rows for repo in page]
    required = {"id", "name", "private", "fork", "archived", "stargazers_count"}
    if any(not isinstance(repo, dict) or not required.issubset(repo)
           or not (repo.get("pushed_at") or repo.get("created_at")) for repo in rows):
        raise ValueError("Expected GitHub repository metadata in the offline snapshot")
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", metavar="REPOS.json", type=Path,
                        help="Render a local public repository snapshot without GitHub requests")
    args = parser.parse_args(argv)
    owner = os.environ.get("GITHUB_REPOSITORY_OWNER")
    if args.offline:
        try:
            repos = offline_repos(args.offline)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        owners = {(repo.get("owner") or {}).get("login") for repo in repos} - {None}
        if len(owners) > 1 or (owners and owner and owner.casefold() != next(iter(owners)).casefold()):
            parser.error("Offline repositories must belong to the same profile owner")
        owner = owner or next(iter(owners), "MoonPostman1")
        if not public_repos(owner, repos):
            parser.error("Offline snapshot contains no eligible public repositories")
        sync(ROOT, owner, repos, preview=True)
    else:
        if not owner:
            parser.error("Set GITHUB_REPOSITORY_OWNER or pass --offline REPOS.json")
        sync(ROOT, owner, discover(owner), readme_loader=fetch_readme)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
