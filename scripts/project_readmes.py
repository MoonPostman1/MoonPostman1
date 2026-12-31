"""Select display text from public README files. No Markdown rendering or external links."""
from html import unescape
import re

SYSTEMS = {
    "product": "🧭 产品与教学",
    "studio": "🎨 影像与写作",
    "tools": "🛠️ 桌面工具",
    "home": "🪐 个人主页",
    "other": "🚀 更多项目",
}
# Specific use cases take precedence over a generic platform such as macOS.
TOPICS = {
    "product": r"教学|课堂|学情|学生|教师|试卷|错题|教育|教案|评测|产品经理|产品管理|写需求|需求文档|"
               r"业务中台|销售|审批|报销|办公|客户管理|\b(education|teaching|classroom|teacher|"
               r"student|edtech|product management|prd|crm|sales|evaluation|evals?)\b",
    "studio": r"写作|文章|公众号|随笔|创作|配图|商品图|摄影|影像|图像|图片|剪辑|视频|"
              r"\b(writing|writer|photo|photography|image|video|creative|illustration)\b",
    "home": r"个人主页|作品集|\b(portfolio|github profile|personal website)\b",
    "tools": r"桌面|命令行|菜单栏|插件|看板|快捷键|桌宠|工具箱|剪贴板|"
             r"\b(mac|macos|desktop|cli|terminal|dashboard|utility|utilities|clipboard|plugin|tool)\b",
}


def classify(owner, repo, summary, features):
    if repo["name"].casefold() == owner.casefold():
        return "home"
    signals = [repo["name"], *(repo.get("topics") or []), repo.get("description") or "",
               summary, *(f"{label} {value}" for label, value in features)]
    text = " ".join(signals).replace("-", " ").replace("_", " ")
    return next((key for key, pattern in TOPICS.items() if re.search(pattern, text, re.I)), "other")


def compact(text, limit=110):
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    # Prefer a complete sentence and explicitly mark a truncated excerpt otherwise.
    sentence = re.match(r".{8,}?[。！？]|.{8,}?\.(?= )", text[:limit])
    return sentence[0] if sentence else text[:limit - 1].rstrip() + "…"


def _plain(line):
    line = re.sub(r"!\[[^]]*\](?:\([^)]*\)|\[[^]]*\])", "", line)
    line = re.sub(r"\[([^]]+)\](?:\([^)]*\)|\[[^]]*\])", r"\1", line)
    line = re.sub(r"<[^>]*>", "", line)
    return " ".join(unescape(line).replace("**", "").replace("__", "").replace("`", "").split())


def _navigation(line):
    """Exclude link-only list entries and menus, but retain linked words in prose."""
    line = re.sub(r"^(?:[-*+]|\d+[.)、])\s+", "", line)
    rest = re.sub(r"\[[^]]+\](?:\([^)]*\)|\[[^]]*\])|<a\b[^>]*>.*?</a>", "", line, flags=re.I)
    return rest != line and not re.search(r"\w", re.sub(r"<[^>]*>", "", rest))


def _lines(markdown):
    # Bound work even if the repository contains an unusually large README.
    text = re.sub(r"<!--.*?(?:-->|\Z)|<(script|style|pre|code|svg)\b[^>]*>.*?(?:</\1\s*>|\Z)",
                  "\n", markdown[:65536], flags=re.I | re.S)
    fence = None
    for raw in text.splitlines():
        line = raw.strip()
        if fence:
            if line.startswith(fence):
                fence = None
            continue
        if line.startswith(("```", "~~~")):
            fence = line[:3]
            continue
        if (not line or len(line) > 1000 or raw.startswith(("    ", "\t"))
                or line.startswith((">", "![", "[!", "<a ", "<img", "[!["))
                or re.match(r"^[-*+]\s+\[ \]", line) or _navigation(line)):
            continue
        yield line


ABOUT = re.compile(r"简介|介绍|概述|场景|用途|面向|什么是|\b(overview|about|description|introduction|use cases?)\b", re.I)
FEATURES = re.compile(r"功能|能力|亮点|特性|流程|操作步骤|怎么用|能做什么|如何使用|使用方法|"
                      r"业务模块|看板操作|个页面|^验收$|走完|使用示例|"
                      r"从.+到.+|\b(features?|highlights?|workflow|usage|how (it works|to use))\b", re.I)
SKIP = re.compile(r"规划|计划|待办|待实现|未实现|未上线|即将推出|未来|安装|配置|依赖|开发|路线图|更新日志|"
                  r"\b(roadmap|todo|planned|future|upcoming|coming soon|not implemented|"
                  r"install\w*|setup|configuration|requirements|changelog|development)\b", re.I)
NOT_CONTENT = re.compile(r"https?://|计划支持|未实现|待实现|未上线|待开发|暂不支持|即将推出|"
                         r"^(?:未来|规划|计划|待办|下一步|路线图)(?:$|[：:\s]|将|支持|新增)|"
                         r"\b(todo|planned|coming soon|not implemented|future|upcoming|roadmap)\b|"
                         r"^([-:= ]+$|npm |pnpm |git |pip |python3? |curl |sudo |\$ )", re.I)
SETUP = re.compile(r"^双击.*打开|^下载.*安装|API (Key|Token)|密钥|口令|环境变量|运行环境", re.I)
CAPABILITY = re.compile(r"支持|可以|内置|提供|导出|预览|点击|拖动|\b(supports|allows|enables)\b", re.I)


def extract(markdown):
    """Only quote the introduction and explicit feature/workflow lists or tables."""
    summary, facts, prose, intro = "", [], [], []
    section, subtitle = "intro", ""
    blocked_depth = None
    lines = list(_lines(markdown))
    for i, line in enumerate(lines):
        heading = re.match(r"^(#{1,6})\s+(.+)", line)
        if heading:
            depth = len(heading[1])
            if blocked_depth and depth > blocked_depth:
                continue
            blocked_depth = None
            title = _plain(heading[2])
            subtitle = ""
            if SKIP.search(title):
                section = "skip"
                blocked_depth = depth
            elif FEATURES.search(title):
                section = "features"
            elif ABOUT.search(title):
                section = "intro"
            elif depth < 3:
                section = "intro" if depth == 1 else "skip"
            elif section == "features":
                subtitle = re.sub(r"^\d+[.)、]\s*", "", title)
            continue
        if section == "skip" or SETUP.search(line):
            continue
        bullet = re.match(r"(?:[-*+]|\d+[.)、])\s+(?:\[[xX]\]\s+)?(.+)", line)
        label = ""
        table = "|" in line
        if table:
            # Skip the header immediately before a GFM separator as well as the separator.
            if (section != "features" or re.fullmatch(r"[ :|\-]+", line)
                    or (i + 1 < len(lines) and re.fullmatch(r"[ :|\-]+", lines[i + 1]))):
                continue
            cells = [_plain(c) for c in line.strip("|").split("|")]
            if len(cells) < 2 or any(NOT_CONTENT.search(cell) for cell in cells):
                continue
            label, value = cells[0], cells[-1]
        elif bullet or section == "features":
            value = _plain(bullet[1] if bullet else line)
            parts = re.split(r"\s*[：:](?!//)\s*|\s+[—–-]\s+", value, maxsplit=1)
            if len(parts) == 2 and 1 <= len(parts[0]) <= 22:
                label, value = parts
            elif bullet and (bold := re.match(r"\*\*([^*]{1,22})\*\*\s*(.+)", bullet[1])):
                label, value = _plain(bold[1]), _plain(bold[2])
            elif not bullet:
                label = subtitle
        else:
            value = _plain(line)
            if len(value) < 6 or line.startswith(("[", "#", "<h1")) or NOT_CONTENT.search(value):
                continue
            if not summary:
                summary = compact(value)
            # Some projects document their capabilities in plain introductory prose.
            for sentence in re.split(r"(?<=[。！？])|(?<=\.)\s+", value):
                if len(intro) < 3 and sentence not in summary and CAPABILITY.search(sentence):
                    intro.append(["", compact(sentence)])
            continue
        if len(value) < 3 or NOT_CONTENT.search(label) or NOT_CONTENT.search(value):
            continue
        value = compact(value)
        if value == summary or any(value == fact[1] for fact in facts + prose):
            continue
        if table or bullet:
            facts.append([compact(label, 22), value])
        elif len(prose) < 3 and (not label or not any(label == key for key, _ in prose)):
            prose.append([compact(label, 22), value])
        if len(facts) == 3:
            break
    facts = facts or prose or intro
    for i, fact in enumerate(facts, start=1):
        fact[0] = fact[0] or f"要点 {i}"
    return {"summary": summary, "features": facts}
