"""Render MoonPostman's public flight panels. Artwork adapted from Aqua Launch.

See licenses/pretty-github.txt. Run with Pillow and an authenticated GitHub CLI.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
import json
from pathlib import Path
import subprocess
from xml.sax.saxutils import escape

from PIL import Image, ImageEnhance, ImageOps

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

NIGHT_BACKGROUND = '<rect width="100%" height="100%" fill="#0B1220"/>'
OUTER = "#080f1d"
BG = "#10192b"
PANEL = "#101b2c"
PANEL_2 = "#15243a"
HAIR = "#54657d"
TEAL = "#80e7da"
MINT = "#abfff0"
BLUE = "#82b7f3"
PURPLE = "#ed99c3"
YELLOW = "#ebce9c"
ORANGE = "#f6a6b6"
GREEN = "#88cdb7"
TEXT = "#f2f3ee"
MUTED = "#b1c9d0"

GLYPHS = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01111", "10000", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["01110", "10011", "10101", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "10000", "11110", "00001", "00001", "11110"],
    "6": ["01110", "10000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    " ": ["000", "000", "000", "000", "000", "000", "000"],
}


def trim(value: object, size: int) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= size else text[: size - 1].rstrip() + "…"


def portrait_lines(cfg: dict, cols: int = 66, max_rows: int = 50) -> list[str]:
    path = ROOT / cfg["photo"]
    if not path.exists():
        raise RuntimeError(f"Profile photo not found: {path}")
    with Image.open(path) as source:
        image = ImageOps.autocontrast(ImageEnhance.Contrast(ImageOps.grayscale(source)).enhance(1.25))
        rows = min(max_rows, max(1, round(image.height / image.width * cols * 0.78)))
        small = image.resize((cols, rows), Image.Resampling.LANCZOS)
        pixels = list(small.getdata())
    low, high = min(pixels), max(pixels)
    ramp = " .`:-=+*cs#%@"
    lines = []
    for row in range(rows):
        chars = []
        for value in pixels[row * cols : (row + 1) * cols]:
            normalized = (value - low) / max(1, high - low)
            index = min(len(ramp) - 1, int((1.0 - normalized) * len(ramp)))
            chars.append(ramp[index])
        lines.append("".join(chars))
    return lines


def ascii_lines(word: str, alphabet: str, scale_x: int = 2, scale_y: int = 2) -> list[str]:
    clean = "".join(char for char in word.upper() if char in GLYPHS) or "HELLO"
    rows = []
    for row in range(7):
        chunks = []
        for char_index, char in enumerate(clean):
            glyph = GLYPHS[char][row]
            chunk = "".join(
                (alphabet[(cell_index + row + char_index) % len(alphabet)] * scale_x) if bit == "1" else (" " * scale_x)
                for cell_index, bit in enumerate(glyph)
            )
            chunks.append(chunk)
        expanded = "   ".join(chunks)
        rows.extend([expanded] * scale_y)
    return rows


def shared_style() -> str:
    return """.display{font:700 28px 'Trebuchet MS',sans-serif;fill:__TEXT__}.title{font:700 24px 'Trebuchet MS',sans-serif;fill:__TEXT__}.label{font:700 9px 'Trebuchet MS',sans-serif;fill:__TEAL__;letter-spacing:1.6px}.body{font:16px 'Trebuchet MS',sans-serif;fill:__MUTED__}.mono{font:10px ui-monospace,Consolas,monospace;fill:__MUTED__}@media(prefers-reduced-motion:reduce){*{animation:none!important}}""".replace("__TEXT__", TEXT).replace("__TEAL__", TEAL).replace("__MUTED__", MUTED)


def identity_svg(cfg: dict) -> str:
    portrait = portrait_lines(cfg)
    portrait_defs, portrait_body = [], []
    char_w, line_h, font_size = 4.0, 5.3, 5.9
    portrait_x, portrait_y = 43.0, 87.0
    for row, raw in enumerate(portrait):
        text = raw.rstrip()
        if not text.strip():
            continue
        left = len(text) - len(text.lstrip())
        segment = text[left:]
        x = portrait_x + left * char_w
        y = portrait_y + row * line_h
        width = len(segment) * char_w
        begin = row * 0.038
        portrait_defs.append(f'<clipPath id="portrait-row-{row}"><rect x="{x:.1f}" y="{y - 4.8:.1f}" width="0" height="{line_h + 1:.1f}"><animate attributeName="width" from="0" to="{width:.1f}" begin="{begin:.3f}s" dur=".32s" fill="freeze"/></rect></clipPath>')
        portrait_body.append(f'<g clip-path="url(#portrait-row-{row})"><text x="{x:.1f}" y="{y:.1f}" textLength="{width:.1f}" lengthAdjust="spacing" xml:space="preserve">{escape(segment)}</text></g>')
        portrait_body.append(f'<rect x="{x:.1f}" y="{y - 4.8:.1f}" width="{char_w:.1f}" height="{line_h:.1f}" fill="{MINT}" opacity="0"><set attributeName="opacity" to=".9" begin="{begin:.3f}s"/><animate attributeName="x" from="{x:.1f}" to="{x + width:.1f}" begin="{begin:.3f}s" dur=".32s" fill="freeze"/><set attributeName="opacity" to="0" begin="{begin + .32:.3f}s"/></rect>')

    def lettering(alphabet):
        nodes = []
        for index, word in enumerate(cfg["wordmark"]):
            for row, line in enumerate(ascii_lines(word, alphabet, scale_y=1)):
                y = 18 + index * 96 + row * 10
                nodes.append(f'<text x="8" y="{y}" textLength="{len(word)*65}" lengthAdjust="spacingAndGlyphs" xml:space="preserve">{escape(line)}</text>')
        return "".join(nodes)

    line_a, line_b = lettering("$s+"), lettering("#*=")
    skills = "".join(f'<g transform="translate({337 + index * 87} 329)"><rect width="78" height="20" rx="10" fill="#20314a" stroke="#4f697c"/><text x="39" y="14" text-anchor="middle" class="chip">{escape(skill)}</text></g>' for index, skill in enumerate(cfg.get("skills", [])[:6]))
    css = shared_style() + f""".portrait-ascii{{font:700 {font_size}px ui-monospace,Consolas,monospace;fill:__MINT__}}.ascii{{font:700 11px ui-monospace,Consolas,monospace;fill:__MINT__;letter-spacing:.4px}}.chip{{font:700 11px 'Trebuchet MS',sans-serif;fill:__TEXT__}}.phase-a{{animation:phaseA 3.4s cubic-bezier(.32,.72,0,1) infinite}}.phase-b{{animation:phaseB 3.4s cubic-bezier(.32,.72,0,1) infinite}}@keyframes phaseA{{0%,42%{{opacity:1}}58%,92%{{opacity:0}}100%{{opacity:1}}}}@keyframes phaseB{{0%,42%{{opacity:0}}58%,92%{{opacity:1}}100%{{opacity:0}}}}""".replace("__MINT__", MINT).replace("__TEXT__", TEXT)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="380" viewBox="0 0 900 380" role="img" aria-label="Animated ASCII identity for {escape(cfg['name'])}">
<defs><linearGradient id="shell" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#294352"/><stop offset=".56" stop-color="#1d2c49"/><stop offset="1" stop-color="#543251"/></linearGradient><radialGradient id="aura"><stop stop-color="{TEAL}" stop-opacity=".22"/><stop offset="1" stop-color="{TEAL}" stop-opacity="0"/></radialGradient>{''.join(portrait_defs)}<clipPath id="type"><rect x="0" y="0" width="520" height="225"><animate attributeName="width" from="0" to="520" dur="2.5s" calcMode="spline" keySplines=".32 .72 0 1" fill="freeze"/></rect></clipPath><style>{css}</style></defs>
{NIGHT_BACKGROUND}
<rect width="900" height="380" rx="24" fill="{OUTER}"/><rect x="6" y="6" width="888" height="368" rx="20" fill="url(#shell)" stroke="{HAIR}"/><rect x="18" y="18" width="864" height="344" rx="17" fill="{BG}" stroke="#46556d"/><circle cx="230" cy="185" r="180" fill="url(#aura)"/>
<circle cx="38" cy="37" r="5" fill="#ff665d"/><circle cx="56" cy="37" r="5" fill="#f5c451"/><circle cx="74" cy="37" r="5" fill="#46d468"/><text x="450" y="44" text-anchor="middle" font-family="ui-monospace,Consolas,monospace" font-size="22" font-weight="700" fill="{MINT}">Hi there, I'm {escape(cfg['username'])}!</text>
<rect x="32" y="57" width="286" height="292" rx="22" fill="#101a2b" stroke="#42566b"/><text x="48" y="78" class="label">邮航员档案 / PILOT ID</text><g class="portrait-ascii">{''.join(portrait_body)}</g>
<rect x="329" y="57" width="539" height="222" rx="22" fill="#101a2b" stroke="#42566b"/><g transform="translate(343 67)" clip-path="url(#type)" class="ascii"><g class="phase-a">{line_a}</g><g class="phase-b" opacity="0">{line_b}</g></g>
<text x="337" y="305" class="body">{escape(trim(cfg['role'], 58))}</text>{skills}
<rect x="342" y="65" width="6" height="15" fill="{MINT}" opacity="0"><set attributeName="opacity" to="1" begin="0s"/><animate attributeName="x" from="342" to="852" dur="2.5s" calcMode="spline" keySplines=".32 .72 0 1" fill="freeze"/><set attributeName="opacity" to="0" begin="2.5s"/></rect>
</svg>'''


def calendar_layout(days: list[dict]) -> tuple[list[tuple[dict, int, int]], int]:
    if not days:
        return [], 53
    parsed = [(date.fromisoformat(item["date"]), item) for item in days]
    parsed.sort(key=lambda item: item[0])
    origin = parsed[0][0] - timedelta(days=(parsed[0][0].weekday() + 1) % 7)
    placed = []
    for current, item in parsed:
        col = (current - origin).days // 7
        row = (current.weekday() + 1) % 7
        placed.append((item, col, row))
    return placed, max(col for _, col, _ in placed) + 1


def contributions_svg(cfg: dict, contribution: dict) -> str:
    placed, weeks = calendar_layout(contribution["days"][-371:])
    cell, gap = 10, 3
    pitch = cell + gap
    grid_width = weeks * pitch - gap
    grid_x = (900 - grid_width) // 2
    colors = ["#233049", "#36536a", "#467a87", "#65aca9", TEAL]
    nodes = []
    for item, col, row in placed:
        level = min(4, int(item.get("level", 0)))
        delay = ((col + row) % 18) * 0.025
        nodes.append(f'<rect x="{grid_x + col * pitch}" y="{91 + row * pitch}" width="{cell}" height="{cell}" rx="2" fill="{colors[level]}" class="cell" style="animation-delay:{delay:.3f}s"><title>{escape(item["date"])}: {item.get("count", 0)} contributions</title></rect>')
    css = shared_style() + """.cell{animation:cellIn .55s cubic-bezier(.32,.72,0,1) both}.ship{animation:travel 12s cubic-bezier(.65,0,.35,1) infinite}.shot-a{animation:shoot 1.7s cubic-bezier(.32,.72,0,1) infinite}.shot-b{animation:shoot 1.7s .72s cubic-bezier(.32,.72,0,1) infinite}@keyframes cellIn{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:translateY(0)}}@keyframes travel{0%,100%{transform:translateX(0)}50%{transform:translateX(715px)}}@keyframes shoot{0%{opacity:0;transform:translateY(0) scaleY(.4)}18%{opacity:1}75%,100%{opacity:0;transform:translateY(-58px) scaleY(1)}}"""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="292" viewBox="0 0 900 292" role="img" aria-label="Contribution activity for {escape(cfg['username'])}">
<defs><linearGradient id="shell" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#284454"/><stop offset=".58" stop-color="#24304a"/><stop offset="1" stop-color="#593853"/></linearGradient><style>{css}</style></defs>
{NIGHT_BACKGROUND}
<rect width="900" height="292" rx="24" fill="{OUTER}"/><rect x="6" y="6" width="888" height="280" rx="20" fill="url(#shell)" stroke="{HAIR}"/><rect x="28" y="28" width="844" height="236" rx="18" fill="{PANEL}" stroke="#54657d"/>
<text x="48" y="60" class="title">月面投递记录</text><text x="49" y="79" class="label">{contribution['total']} CONTRIBUTIONS IN THE LAST YEAR</text><text x="712" y="62" class="mono">LESS</text>{''.join(f'<rect x="{750 + i * 14}" y="52" width="10" height="10" rx="2" fill="{color}"/>' for i, color in enumerate(colors))}<text x="847" y="62" text-anchor="end" class="mono">MORE</text>
{''.join(nodes)}
<path d="M65 235H835" stroke="#496274" stroke-dasharray="2 7"/>
<g class="ship"><g transform="translate(72 240)"><g class="shot-a"><rect x="12" y="-21" width="3" height="14" rx="2" fill="{MINT}"/><circle cx="13.5" cy="-24" r="3" fill="{MINT}"/></g><g class="shot-b"><rect x="12" y="-21" width="3" height="14" rx="2" fill="{BLUE}"/><circle cx="13.5" cy="-24" r="3" fill="{BLUE}"/></g><path d="M13 0L25 27l-12-6-12 6z" fill="{MINT}" stroke="#d9fff8"/><path d="M13 9L18 23H8z" fill="{BLUE}"/><path d="M5 24l-4 9 9-6M21 24l4 9-9-6" fill="none" stroke="{TEAL}" stroke-width="2"/><path d="M9 29l4 10 4-10" fill="{ORANGE}" opacity=".85"/></g></g>
<text x="847" y="252" text-anchor="end" class="label">LUNAR MAIL / DELIVERY SCAN</text>
</svg>'''


def github(*args):
    result = subprocess.run(["gh", "api", *args], check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def public_activity(username):
    user = github(f"users/{username}")
    pages = github("--paginate", "--slurp", f"users/{username}/repos?type=owner&per_page=100")
    repos = [repo for page in pages for repo in page if not repo["fork"] and not repo["private"]]
    languages = Counter(repo["language"] for repo in repos if repo["language"])
    profile = {
        "repos": user["public_repos"],
        "followers": user["followers"],
        "stars": sum(repo["stargazers_count"] for repo in repos),
        "languages": languages,
    }
    query = """query($login:String!) {
      user(login:$login) {contributionsCollection {contributionCalendar {
        totalContributions weeks {contributionDays {date contributionCount contributionLevel}}
      }}}
    }"""
    result = github("graphql", "-f", f"query={query}", "-f", f"login={username}")
    calendar = result["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    levels = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
    days = [
        {"date": d["date"], "count": d["contributionCount"], "level": levels.index(d["contributionLevel"])}
        for week in calendar["weeks"] for d in week["contributionDays"]
    ]
    if not days:
        raise ValueError("GitHub returned an empty calendar")
    return profile, {"total": calendar["totalContributions"], "days": days}


def signal_svg(profile, contribution):
    languages = profile["languages"]
    height = 220 + max(1, min(5, len(languages))) * 34
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="{height}" viewBox="0 0 900 {height}" role="img">',
        '<title>地面站信号 · GitHub 账户与公开仓库语言</title>',
        NIGHT_BACKGROUND,
        f'<rect x="1" y="1" width="898" height="{height-2}" rx="17" fill="{BG}" stroke="{HAIR}"/>',
        f'<g font-family="system-ui,sans-serif" fill="{TEXT}"><text x="32" y="42" font-weight="700" font-size="24">地面站信号</text>',
        f'<text x="865" y="40" fill="{MUTED}" text-anchor="end" font-family="monospace" font-size="14">LUNAR MAIL / TELEMETRY</text>',
    ]
    metrics = [("公开仓库", profile["repos"]), ("近一年贡献", contribution["total"]),
               ("原创仓库获星", profile["stars"]), ("关注者", profile["followers"])]
    for index, (label, value) in enumerate(metrics):
        x = 32 + 211 * index
        color = [MINT, PURPLE, BLUE, YELLOW][index]
        parts.append(f'<g transform="translate({x} 59)"><rect width="198" height="86" rx="9" fill="{PANEL_2}"/><text x="15" y="26" fill="{MUTED}" font-size="15">{label}</text><text x="14" y="68" font-size="34" font-family="monospace" fill="{color}">{value}</text></g>')
    parts.append(f'<text x="33" y="185" font-size="19" font-weight="600">公开原创仓库的主要语言</text><text x="865" y="184" text-anchor="end" font-size="14" fill="{MUTED}">按有语言标记的仓库数统计</text>')
    if not languages:
        parts.append('<text x="32" y="220" font-size="18">暂无语言数据</text>')
    for i, (language, count) in enumerate(languages.most_common(5)):
        y = 218 + i * 34
        ratio = count / sum(languages.values())
        parts.append(f'<text x="34" y="{y}" font-size="18">{escape(language)}</text><rect x="250" y="{y-12}" width="465" height="8" rx="4" fill="{PANEL_2}"/><rect x="250" y="{y-12}" width="{465*ratio:.1f}" height="8" rx="4" fill="{TEAL}"/><text x="864" y="{y}" text-anchor="end" font-size="17">{count} 个 · {ratio:.0%}</text>')
    return "".join(parts) + "</g></svg>"


if __name__ == "__main__":
    config = {
        "username": "MoonPostman1", "name": "MoonPostman", "wordmark": ["MOON", "POSTMAN"],
        "role": "产品与交付 · 把业务流程做成工具", "photo": "assets/pilot-avatar.jpg",
        "skills": ["LLM Apps", "AI Agents", "RAG", "JavaScript", "Node.js", "Dify"],
    }
    stats, calendar = public_activity(config["username"])
    panels = {"pilot-id": identity_svg(config), "delivery-calendar": contributions_svg(config, calendar),
              "ground-signal": signal_svg(stats, calendar)}
    for name, svg in panels.items():
        (ASSETS / f"{name}.svg").write_text(svg, encoding="utf-8")
