"""Render MoonPostman's public flight panels. Artwork adapted from Aqua Launch.

See licenses/pretty-github.txt. Run with Pillow and an authenticated GitHub CLI.
"""

from __future__ import annotations

from collections import Counter, deque
from datetime import date, timedelta
import json
from pathlib import Path
import subprocess
from xml.sax.saxutils import escape

from PIL import Image, ImageFilter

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


PORTRAIT_PALETTE = [
    ("#221b20", (34, 27, 32)),     # c0: dark eyelashes / pupils / outlines
    ("#634637", (99, 70, 55)),     # c1: dark cocoa apron / coffee bean clip
    ("#94694f", (148, 105, 79)),   # c2: warm cocoa apron / coffee
    ("#cc9158", (204, 145, 88)),   # c3: amber iris / latte crema
    ("#f0c67a", (240, 198, 122)),  # c4: golden eye glow
    ("#6faea0", (111, 174, 160)),  # c5: mint hair shadow
    ("#98decb", (152, 222, 203)),  # c6: mint hair midtone
    ("#cbf7ea", (203, 247, 234)),  # c7: mint hair highlight
    ("#d4c3b0", (212, 195, 176)),  # c8: sweater fold / cup shade
    ("#efe2d2", (239, 226, 210)),  # c9: cream sweater / ceramic cup
    ("#f8d8c8", (248, 216, 200)),  # c10: warm cheek blush / skin mid
    ("#ffefe5", (255, 239, 229)),  # c11: bright skin / hamster / latte heart
]


def _nearest_palette_index(r: int, g: int, b: int) -> int:
    best_i, best_d = 0, 10**9
    for idx, (_, (pr, pg, pb)) in enumerate(PORTRAIT_PALETTE):
        dist = (r - pr) ** 2 * 2 + (g - pg) ** 2 * 4 + (b - pb) ** 2 * 3
        if dist < best_d:
            best_d, best_i = dist, idx
    return best_i


def _foreground_mask(source: Image.Image, size: tuple[int, int] = (256, 256)) -> Image.Image:
    rgb = source.convert("RGB").resize(size, Image.Resampling.LANCZOS)
    w, h = size
    px = rgb.load()
    edges = rgb.convert("L").filter(ImageFilter.GaussianBlur(radius=0.6)).filter(ImageFilter.FIND_EDGES)
    epx = edges.load()

    bg = [[False] * w for _ in range(h)]
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    max_r = min(w, h) * 0.492
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5 > max_r or (r > 246 and g > 246 and b > 246):
                bg[y][x] = True

    seeds = [
        (36, 95), (220, 95), (26, 145), (230, 145),
        (20, 175), (236, 175), (42, 65), (214, 65),
        (46, 180), (218, 172), (18, 128), (238, 128),
        (60, 145), (196, 145),
    ]
    queue = deque((sx, sy) for sx, sy in seeds if not bg[sy][sx])

    def is_backdrop(x: int, y: int) -> bool:
        r, g, b = px[x, y]
        if epx[x, y] > 17:
            return False
        if g > r - 7 and b > 140 and r < 242:
            return False
        if r >= 220 and g >= 190 and b >= 152 and (r - g) >= 12 and (r - b) >= 30:
            return True
        if (x < int(w * 0.22) or x > int(w * 0.78)) and y < int(h * 0.75):
            if r >= 225 and g >= 205 and b >= 182 and (r - b) >= 12:
                return True
        return False

    while queue:
        x, y = queue.popleft()
        if bg[y][x] or not is_backdrop(x, y):
            continue
        bg[y][x] = True
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < w and 0 <= ny < h and not bg[ny][nx]:
                queue.append((nx, ny))

    visited = [[False] * w for _ in range(h)]
    largest: list[tuple[int, int]] = []
    for y in range(h):
        for x in range(w):
            if not bg[y][x] and not visited[y][x]:
                comp = []
                cq = deque([(x, y)])
                visited[y][x] = True
                while cq:
                    cx0, cy0 = cq.popleft()
                    comp.append((cx0, cy0))
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        nx, ny = cx0 + dx, cy0 + dy
                        if 0 <= nx < w and 0 <= ny < h and not bg[ny][nx] and not visited[ny][nx]:
                            visited[ny][nx] = True
                            cq.append((nx, ny))
                if len(comp) > len(largest):
                    largest = comp

    fg = [[False] * w for _ in range(h)]
    for x, y in largest:
        fg[y][x] = True

    exterior = [[False] * w for _ in range(h)]
    eq: deque[tuple[int, int]] = deque()
    for x in range(w):
        if not fg[0][x]:
            eq.append((x, 0)); exterior[0][x] = True
        if not fg[h - 1][x]:
            eq.append((x, h - 1)); exterior[h - 1][x] = True
    for y in range(h):
        if not fg[y][0]:
            eq.append((0, y)); exterior[y][0] = True
        if not fg[y][w - 1]:
            eq.append((w - 1, y)); exterior[y][w - 1] = True
    while eq:
        cx0, cy0 = eq.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = cx0 + dx, cy0 + dy
            if 0 <= nx < w and 0 <= ny < h and not fg[ny][nx] and not exterior[ny][nx]:
                exterior[ny][nx] = True
                eq.append((nx, ny))

    mask = Image.new("L", size, 0)
    mpx = mask.load()
    for y in range(h):
        for x in range(w):
            if not exterior[y][x]:
                mpx[x, y] = 255
    return mask


def portrait_rows(cfg: dict, cols: int = 76, rows: int = 58) -> list[tuple[int, int, list[tuple[int | None, str]]]]:
    path = ROOT / cfg["photo"]
    if not path.exists():
        raise RuntimeError(f"Profile photo not found: {path}")
    with Image.open(path) as source:
        rgb = source.convert("RGB")
        mask = _foreground_mask(rgb, (256, 256))
        small = rgb.resize((cols, rows), Image.Resampling.LANCZOS).filter(
            ImageFilter.UnsharpMask(radius=1.1, percent=135, threshold=2)
        )
        small_mask = mask.resize((cols, rows), Image.Resampling.LANCZOS)
        gray = small.convert("L")
        rpx, mpx, gpx = small.load(), small_mask.load(), gray.load()

    ramp = ".:-=+*o#%@#"
    output = []
    for y in range(rows):
        cells: list[tuple[int | None, str]] = []
        for x in range(cols):
            if mpx[x, y] < 110:
                cells.append((None, " "))
                continue
            r, g, b = rpx[x, y]
            lum = gpx[x, y] / 255.0
            color_idx = _nearest_palette_index(r, g, b)
            if lum < 0.28:
                ch = ":" if lum > 0.16 else "."
            else:
                ch = ramp[min(len(ramp) - 1, max(0, int(lum * len(ramp))))]
            cells.append((color_idx, ch))

        fg_cols = [x for x, (c, _) in enumerate(cells) if c is not None]
        if not fg_cols:
            continue
        left, right = fg_cols[0], fg_cols[-1]
        runs: list[tuple[int | None, str]] = []
        cur_c: int | None = -1
        buf: list[str] = []
        for c, ch in cells[left : right + 1]:
            if c != cur_c:
                if buf:
                    runs.append((cur_c, "".join(buf)))
                cur_c = c
                buf = [ch]
            else:
                buf.append(ch)
        if buf:
            runs.append((cur_c, "".join(buf)))
        output.append((y, left, runs))
    return output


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
    cols, rows = 76, 58
    char_w, line_h, font_size = 3.30, 4.35, 5.25
    cx_card, cy_card = 175.0, 214.0
    start_x = cx_card - (cols * char_w) / 2.0
    start_y = cy_card - (rows * line_h) / 2.0 + 4.0

    portrait_body = []
    for row_idx, left, runs in portrait_rows(cfg, cols=cols, rows=rows):
        x = start_x + left * char_w
        y = start_y + row_idx * line_h
        total_chars = sum(len(seg) for _, seg in runs)
        width = total_chars * char_w
        spans = "".join(
            escape(seg) if color_idx is None else f'<tspan class="c{color_idx}">{escape(seg)}</tspan>'
            for color_idx, seg in runs
        )
        portrait_body.append(
            f'<text x="{x:.1f}" y="{y:.1f}" textLength="{width:.1f}" lengthAdjust="spacing" xml:space="preserve">{spans}</text>'
        )

    def lettering(alphabet):
        nodes = []
        for index, word in enumerate(cfg["wordmark"]):
            for row, line in enumerate(ascii_lines(word, alphabet, scale_y=1)):
                y = 18 + index * 96 + row * 10
                nodes.append(f'<text x="8" y="{y}" textLength="{len(word)*65}" lengthAdjust="spacingAndGlyphs" xml:space="preserve">{escape(line)}</text>')
        return "".join(nodes)

    line_a, line_b = lettering("$s+"), lettering("#*=")
    skills = "".join(f'<g transform="translate({337 + index * 87} 329)"><rect width="78" height="20" rx="10" fill="#20314a" stroke="#4f697c"/><text x="39" y="14" text-anchor="middle" class="chip">{escape(skill)}</text></g>' for index, skill in enumerate(cfg.get("skills", [])[:6]))
    palette_css = "".join(f".c{i}{{fill:{hx}}}" for i, (hx, _) in enumerate(PORTRAIT_PALETTE))
    css = (
        shared_style()
        + palette_css
        + f""".portrait-ascii{{font:700 {font_size}px ui-monospace,Consolas,Menlo,monospace}}"""
        + """.pilot-sway{animation:pilotSway 4.8s ease-in-out infinite}.steam{font:700 8px ui-monospace,Consolas,monospace;fill:#80e7da}.steam-l{animation:steamRise 4.2s ease-in-out infinite}.steam-r{animation:steamRise 4.2s 2.1s ease-in-out infinite}"""
        + """@keyframes pilotSway{0%,100%{transform:rotate(-2.6deg) translateY(0px)}25%{transform:rotate(0deg) translateY(-2.2px)}50%{transform:rotate(2.6deg) translateY(0px)}75%{transform:rotate(0deg) translateY(-2.2px)}}"""
        + """@keyframes steamRise{0%{opacity:0;transform:translate(0px,8px)}25%{opacity:.38}75%{opacity:.22}100%{opacity:0;transform:translate(2px,-12px)}}"""
        + f""".ascii{{font:700 11px ui-monospace,Consolas,monospace;fill:{MINT};letter-spacing:.4px}}.chip{{font:700 11px 'Trebuchet MS',sans-serif;fill:{TEXT}}}.phase-a{{animation:phaseA 3.4s cubic-bezier(.32,.72,0,1) infinite}}.phase-b{{animation:phaseB 3.4s cubic-bezier(.32,.72,0,1) infinite}}@keyframes phaseA{{0%,42%{{opacity:1}}58%,92%{{opacity:0}}100%{{opacity:1}}}}@keyframes phaseB{{0%,42%{{opacity:0}}58%,92%{{opacity:1}}100%{{opacity:0}}}}"""
    )
    steam_marks = (
        '<g class="steam steam-l"><text x="82" y="168">~</text><text x="78" y="152">(</text><text x="83" y="136">~</text></g>'
        '<g class="steam steam-r"><text x="266" y="168">~</text><text x="270" y="152">)</text><text x="265" y="136">~</text></g>'
    )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="380" viewBox="0 0 900 380" role="img" aria-label="Animated ASCII identity for {escape(cfg['name'])}">
<defs><linearGradient id="shell" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#294352"/><stop offset=".56" stop-color="#1d2c49"/><stop offset="1" stop-color="#543251"/></linearGradient><radialGradient id="aura"><stop stop-color="{TEAL}" stop-opacity=".22"/><stop offset="1" stop-color="{TEAL}" stop-opacity="0"/></radialGradient><clipPath id="pilot-porthole"><circle cx="175" cy="214" r="127"/></clipPath><clipPath id="portrait-reveal"><rect x="44" y="84" width="262" height="266"><animate attributeName="height" from="0" to="266" dur="1.15s" calcMode="spline" keySplines=".22 .61 .36 1" fill="freeze"/></rect></clipPath><clipPath id="type"><rect x="0" y="0" width="520" height="225"><animate attributeName="width" from="0" to="520" dur="2.5s" calcMode="spline" keySplines=".32 .72 0 1" fill="freeze"/></rect></clipPath><style>{css}</style></defs>
{NIGHT_BACKGROUND}
<rect width="900" height="380" rx="24" fill="{OUTER}"/><rect x="6" y="6" width="888" height="368" rx="20" fill="url(#shell)" stroke="{HAIR}"/><rect x="18" y="18" width="864" height="344" rx="17" fill="{BG}" stroke="#46556d"/><circle cx="230" cy="185" r="180" fill="url(#aura)"/>
<circle cx="38" cy="37" r="5" fill="#ff665d"/><circle cx="56" cy="37" r="5" fill="#f5c451"/><circle cx="74" cy="37" r="5" fill="#46d468"/><text x="450" y="44" text-anchor="middle" font-family="ui-monospace,Consolas,monospace" font-size="22" font-weight="700" fill="{MINT}">Hi there, I'm {escape(cfg['username'])}!</text>
<rect x="32" y="57" width="286" height="292" rx="22" fill="#101a2b" stroke="#42566b"/><text x="48" y="78" class="label">邮航员档案 / PILOT ID</text><circle cx="175" cy="214" r="128" fill="#0c1524" stroke="#2a3f57" stroke-dasharray="3 4"/><g clip-path="url(#pilot-porthole)"><g transform="translate(175 342)"><g class="pilot-sway"><g transform="translate(-175 -342)"><g clip-path="url(#portrait-reveal)" class="portrait-ascii">{''.join(portrait_body)}</g></g></g></g>{steam_marks}<rect x="44" y="84" width="262" height="2" fill="{MINT}" opacity="0"><set attributeName="opacity" to=".75" begin="0s"/><animate attributeName="y" from="84" to="344" dur="1.15s" calcMode="spline" keySplines=".22 .61 .36 1" fill="freeze"/><set attributeName="opacity" to="0" begin="1.15s"/></rect></g>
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
