import html
import io
import json
import os
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from PIL import Image, ImageFilter

USERNAME = os.environ.get("GITHUB_ACTOR", "Winter-And-You-Gone")
TOKEN = os.environ.get("GITHUB_TOKEN", "")


def api_get(url):
    headers = {"User-Agent": "profile-svg-generator", "Accept": "application/vnd.github+json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def calc_uptime(created_at_iso):
    start = datetime.fromisoformat(created_at_iso.replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    years = now.year - start.year
    months = now.month - start.month
    days = now.day - start.day
    if days < 0:
        months -= 1
        prev_month = (now.month - 1) or 12
        prev_year = now.year if now.month > 1 else now.year - 1
        days_in_prev = (datetime(now.year, now.month, 1, tzinfo=timezone.utc) -
                        datetime(prev_year, prev_month, 1, tzinfo=timezone.utc)).days
        days += days_in_prev
    if months < 0:
        years -= 1
        months += 12
    return f"{years}y {months}m {days}d", start.strftime("%Y-%m-%d")


def fetch_stats():
    user = api_get(f"https://api.github.com/users/{USERNAME}")
    repos = api_get(f"https://api.github.com/users/{USERNAME}/repos?per_page=100&type=owner")
    own_repos = [r for r in repos if not r.get("fork")]
    stars = sum(r.get("stargazers_count", 0) for r in own_repos)
    langs = [k for k, _ in Counter(r["language"] for r in own_repos if r.get("language")).most_common(6)]
    uptime, since = calc_uptime(user["created_at"])
    return {
        "login": user["login"],
        "avatar_url": user["avatar_url"],
        "repos": str(user["public_repos"]),
        "stars": str(stars),
        "followers": str(user["followers"]),
        "langs": ", ".join(langs) if langs else "N/A",
        "uptime": uptime,
        "since": since,
    }


def render_color_ascii(avatar_url, theme="dark"):
    req = urllib.request.Request(avatar_url, headers={"User-Agent": "Mozilla/5.0"})
    img_bytes = urllib.request.urlopen(req, timeout=20).read()
    orig = Image.open(io.BytesIO(img_bytes)).convert("RGB")

    cols, rows = 160, 60
    c_rgb = orig.filter(ImageFilter.SHARPEN).resize((cols, rows), Image.Resampling.LANCZOS)
    c_quant = c_rgb.quantize(colors=32, method=Image.Quantize.MEDIANCUT).convert("RGB")
    c_gray = c_rgb.convert("L")

    ramp = " .:-=+*#%@" if theme == "dark" else "@%#*+=-:. "
    font = "'Consolas', 'Menlo', 'DejaVu Sans Mono', monospace"

    lines = []
    for cy in range(rows):
        runs = []
        cur_col, cur_buf = None, []
        for cx in range(cols):
            r, g, b = c_quant.getpixel((cx, cy))
            lum = c_gray.getpixel((cx, cy))
            if theme == "light":
                r, g, b = int(r * 0.78), int(g * 0.78), int(b * 0.78)
            idx = int(lum / 255 * (len(ramp) - 1))
            ch = ramp[max(2, idx) if theme == "dark" else min(len(ramp) - 3, idx)]
            hex_c = f"#{r:02x}{g:02x}{b:02x}"
            if hex_c == cur_col:
                cur_buf.append(ch)
            else:
                if cur_buf:
                    runs.append((cur_col, "".join(cur_buf)))
                cur_col = hex_c
                cur_buf = [ch]
        if cur_buf:
            runs.append((cur_col, "".join(cur_buf)))
        tspans = "".join(f'<tspan fill="{col}">{html.escape(txt)}</tspan>' for col, txt in runs)
        y = 39.0 + cy * 7.8
        lines.append(f'  <text x="34" y="{y:.1f}" font-family="{font}" xml:space="preserve" font-size="6.6">{tspans}</text>')
    return lines


def build_svg(stats, art_lines, theme="dark"):
    if theme == "dark":
        bg, border = "#0d1117", "#30363d"
        rule_fg, title_fg = "#3d444d", "#58a6ff"
        key_fg, dots_fg, val_fg, num_fg = "#ffa657", "#484f58", "#c9d1d9", "#79c0ff"
    else:
        bg, border = "#ffffff", "#d0d7de"
        rule_fg, title_fg = "#d0d7de", "#0969da"
        key_fg, dots_fg, val_fg, num_fg = "#bc4c00", "#afb8c1", "#24292f", "#0550ae"

    font = "'Consolas', 'Menlo', 'DejaVu Sans Mono', monospace"
    w, h, rx = 1600, 540, 720

    def row_kv(y, key, val):
        dots = "." * max(2, 64 - len(key) - len(val) - 2)
        return (
            f'  <text x="{rx}" y="{y}" font-family="{font}" xml:space="preserve" font-size="20">'
            f'<tspan fill="{key_fg}">. {html.escape(key)}: </tspan>'
            f'<tspan fill="{dots_fg}">{dots}</tspan>'
            f'<tspan fill="{val_fg}"> {html.escape(val)}</tspan></text>'
        )

    def row_hdr(y, title):
        dashes = "─" * max(4, 62 - len(title))
        return (
            f'  <text x="{rx}" y="{y}" font-family="{font}" xml:space="preserve" font-size="20">'
            f'<tspan fill="{rule_fg}">─</tspan>'
            f'<tspan fill="{title_fg}"> {html.escape(title)} </tspan>'
            f'<tspan fill="{rule_fg}">{dashes}</tspan></text>'
        )

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Colored ASCII GitHub profile card for {html.escape(stats["login"])}">',
        f'  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="10" fill="{bg}" stroke="{border}"/>',
    ]
    out.extend(art_lines)
    out.extend([
        row_hdr(120, f"{stats['login']}@github"),
        row_kv(150, "Uptime", stats["uptime"]),
        row_kv(180, "Languages", stats["langs"]),
        row_hdr(235, "Contact"),
        row_kv(265, "GitHub", f"github.com/{stats['login']}"),
        row_hdr(320, "GitHub Stats"),
        f'  <text x="{rx}" y="350" font-family="{font}" xml:space="preserve" font-size="20">'
        f'<tspan fill="{key_fg}">. Repos: </tspan><tspan fill="{dots_fg}">{"." * max(2, 22 - len(stats["repos"]))}</tspan><tspan fill="{num_fg}"> {stats["repos"]}</tspan>'
        f'<tspan fill="{rule_fg}">    |    </tspan>'
        f'<tspan fill="{key_fg}">. Stars: </tspan><tspan fill="{dots_fg}">{"." * max(2, 22 - len(stats["stars"]))}</tspan><tspan fill="{num_fg}"> {stats["stars"]}</tspan></text>',
        f'  <text x="{rx}" y="380" font-family="{font}" xml:space="preserve" font-size="20">'
        f'<tspan fill="{key_fg}">. Followers: </tspan><tspan fill="{dots_fg}">{"." * max(2, 18 - len(stats["followers"]))}</tspan><tspan fill="{num_fg}"> {stats["followers"]}</tspan>'
        f'<tspan fill="{rule_fg}">    |    </tspan>'
        f'<tspan fill="{key_fg}">. Since: </tspan><tspan fill="{dots_fg}">..............</tspan><tspan fill="{num_fg}"> {stats["since"]}</tspan></text>',
        "</svg>",
    ])
    return "\n".join(out)


def main():
    stats = fetch_stats()
    for theme in ("dark", "light"):
        art = render_color_ascii(stats["avatar_url"], theme=theme)
        svg = build_svg(stats, art, theme=theme)
        with open(f"{theme}_mode.svg", "w", encoding="utf-8") as f:
            f.write(svg)
    print("Generated dark_mode.svg and light_mode.svg for", stats["login"])


if __name__ == "__main__":
    main()
