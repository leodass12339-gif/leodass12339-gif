import base64
import datetime
import html
import json
import os
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.json"
CARDS_DIR = ROOT / "cards"


def load_config() -> dict:
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def fetch_github_contributions(username: str, token: str | None) -> list[dict]:
    """Fetch 365-day contribution calendar via GitHub GraphQL API when token is set."""
    if not token:
        return build_fallback_calendar()

    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
                contributionLevel
              }
            }
          }
        }
      }
    }
    """
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "Shashankahiremath-Profile-Generator",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
        days = []
        level_map = {
            "NONE": 0,
            "FIRST_QUARTILE": 1,
            "SECOND_QUARTILE": 2,
            "THIRD_QUARTILE": 3,
            "FOURTH_QUARTILE": 4,
        }
        for w in weeks:
            for d in w["contributionDays"]:
                days.append(
                    {
                        "date": d["date"],
                        "count": int(d["contributionCount"]),
                        "level": level_map.get(d["contributionLevel"], 0),
                    }
                )
        return days
    except Exception as exc:
        print(f"Warning: GraphQL fetch failed ({exc}); using fallback calendar.")
        return build_fallback_calendar()


def build_fallback_calendar() -> list[dict]:
    """Fallback 53-week calendar anchored to today with the observed Nov 2026 contribution."""
    today = datetime.date.today()
    # Align start to Sunday 52 weeks ago
    start = today - datetime.timedelta(days=today.weekday() + 1 + 52 * 7)
    if today.weekday() == 6:
        start = today - datetime.timedelta(days=52 * 7)
    days = []
    cur = start
    while cur <= today:
        count = 1 if cur == datetime.date(2026, 11, 28) else 0
        level = 2 if count > 0 else 0
        days.append({"date": cur.isoformat(), "count": count, "level": level})
        cur += datetime.timedelta(days=1)
    return days


def compute_stats(days: list[dict]) -> dict:
    total = sum(d["count"] for d in days)
    active_days = sum(1 for d in days if d["count"] > 0)
    busiest = max((d["count"] for d in days), default=0)

    longest_streak = 0
    running = 0
    for d in days:
        if d["count"] > 0:
            running += 1
            longest_streak = max(longest_streak, running)
        else:
            running = 0

    current_streak = 0
    for d in reversed(days):
        if d["count"] > 0:
            current_streak += 1
        elif d["date"] == datetime.date.today().isoformat():
            # Allow today to be 0 without breaking yesterday's streak
            continue
        else:
            break

    # Aggregate last 12 months
    monthly_counts: dict[tuple[int, int], int] = {}
    for d in days:
        dt = datetime.date.fromisoformat(d["date"])
        key = (dt.year, dt.month)
        monthly_counts[key] = monthly_counts.get(key, 0) + d["count"]

    today = datetime.date.today()
    months = []
    y, m = today.year, today.month
    for _ in range(12):
        months.append((y, m, monthly_counts.get((y, m), 0)))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    months.reverse()

    return {
        "total": total,
        "active_days": active_days,
        "busiest": busiest,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "months": months,
    }


def render_hero_svg(cfg: dict) -> str:
    p = cfg["palette"]
    tagline = html.escape(cfg["tagline"])
    first_name = html.escape(cfg["first_name"])
    last_name = html.escape(cfg["last_name"])
    bio1 = html.escape(cfg["bio_line_1"])
    bio2 = html.escape(cfg["bio_line_2"])
    link_text = html.escape(cfg["link_text"])
    link_url = html.escape(cfg["link_url"])

    bg_image_layer = ""
    bg_rel = cfg.get("background_image")
    if bg_rel:
        bg_path = ROOT / bg_rel
        if bg_path.exists():
            b64 = base64.b64encode(bg_path.read_bytes()).decode("ascii")
            bg_image_layer = (
                f'<image href="data:image/jpeg;base64,{b64}" '
                f'x="610" y="0" width="270" height="300" '
                f'preserveAspectRatio="xMaxYMin meet" mask="url(#heroImgMask)"/>'
            )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="300" viewBox="0 0 880 300" role="img" aria-label="{first_name} {last_name} GitHub Profile">
  <defs>
    <clipPath id="heroClip">
      <rect width="880" height="300" rx="12"/>
    </clipPath>
    <linearGradient id="maskHoriz" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#000000"/>
      <stop offset="68%" stop-color="#000000"/>
      <stop offset="81%" stop-color="#FFFFFF"/>
      <stop offset="100%" stop-color="#FFFFFF"/>
    </linearGradient>
    <linearGradient id="maskVert" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#FFFFFF"/>
      <stop offset="78%" stop-color="#FFFFFF"/>
      <stop offset="100%" stop-color="#000000"/>
    </linearGradient>
    <mask id="heroImgMask">
      <rect width="880" height="300" fill="url(#maskHoriz)"/>
      <rect width="880" height="300" fill="url(#maskVert)" style="mix-blend-mode:multiply"/>
    </mask>
    <linearGradient id="heroScrim" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{p['bg']}" stop-opacity="1"/>
      <stop offset="66%" stop-color="{p['bg']}" stop-opacity="0.95"/>
      <stop offset="79%" stop-color="{p['bg']}" stop-opacity="0.15"/>
      <stop offset="88%" stop-color="{p['bg']}" stop-opacity="0"/>
      <stop offset="100%" stop-color="{p['bg']}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="bottomFade" x1="0" y1="0" x2="0" y2="1">
      <stop offset="80%" stop-color="{p['bg']}" stop-opacity="0"/>
      <stop offset="100%" stop-color="{p['bg']}" stop-opacity="0.85"/>
    </linearGradient>
  </defs>

  <g clip-path="url(#heroClip)">
    <rect width="880" height="300" fill="{p['bg']}"/>
    {bg_image_layer}
    <rect width="880" height="300" fill="url(#heroScrim)"/>
    <rect width="880" height="300" fill="url(#bottomFade)"/>
  </g>
  <rect width="880" height="300" rx="12" fill="none" stroke="{p['border']}" stroke-width="1.5"/>

  <!-- Tagline -->
  <circle cx="44" cy="48" r="4.5" fill="{p['accent']}"/>
  <text x="58" y="52" fill="{p['muted']}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="12" letter-spacing="1.8">{tagline}</text>

  <!-- Display Name -->
  <text x="40" y="122" fill="{p['ink']}" font-family="Georgia, 'Times New Roman', serif" font-size="56" font-weight="400" letter-spacing="-0.5">{first_name}</text>
  <text x="40" y="180" fill="{p['ink']}" font-family="Georgia, 'Times New Roman', serif" font-size="56" font-style="italic" font-weight="400" letter-spacing="-0.5">{last_name}</text>

  <!-- Bio -->
  <text x="42" y="218" fill="{p['ink']}" fill-opacity="0.88" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="14">{bio1}</text>
  <text x="42" y="238" fill="{p['ink']}" fill-opacity="0.88" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="14">{bio2}</text>

  <!-- Link -->
  <a href="{link_url}" target="_blank">
    <text x="42" y="270" fill="{p['accent']}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="13">{link_text} &#x2197;</text>
  </a>
</svg>
"""


def render_bio_svg(cfg: dict) -> str:
    p = cfg["palette"]
    bg_image_layer = ""
    bg_rel = cfg.get("background_image")
    if bg_rel:
        bg_path = ROOT / bg_rel
        if bg_path.exists():
            b64 = base64.b64encode(bg_path.read_bytes()).decode("ascii")
            bg_image_layer = (
                f'<image href="data:image/jpeg;base64,{b64}" '
                f'x="410" y="16" width="460" height="500" '
                f'preserveAspectRatio="xMidYMin meet" opacity="1"/>'
            )

    about_items = [
        "Currently working on developing our own website from scratch.",
        "Looking to collaborate on exciting web development projects.",
        "Focused on improving website development and coding skills.",
        "Learning web development and exploring new technologies.",
        "Ask us about our website project and web development.",
        "Fun fact: A team of passionate learners building our own site!",
    ]
    edu_items = [
        ("College:", "Anuvartik Mirji Bhartesh Engineering"),
        ("Course:", "Computer Science and Engineering (CSE)"),
        ("Year:", "2nd Year in Engineering"),
        ("Focus:", "Programming, data structures, and web development."),
    ]

    about_svg = []
    for idx, text in enumerate(about_items):
        y = 132 + idx * 27
        about_svg.append(
            f'<circle cx="46" cy="{y - 4}" r="3" fill="{p["accent"]}"/>'
            f'<text x="60" y="{y}" fill="{p["ink"]}" fill-opacity="0.92" '
            f'font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" '
            f'font-size="14">{html.escape(text)}</text>'
        )

    edu_svg = []
    for idx, (label, val) in enumerate(edu_items):
        y = 378 + idx * 27
        edu_svg.append(
            f'<circle cx="46" cy="{y - 4}" r="3" fill="{p["accent"]}"/>'
            f'<text x="60" y="{y}" fill="{p["ink"]}" fill-opacity="0.92" '
            f'font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" '
            f'font-size="14"><tspan font-weight="600" fill="{p["ink"]}">{html.escape(label)}</tspan> {html.escape(val)}</text>'
        )

    link_url = html.escape(cfg["link_url"])
    link_text = html.escape(cfg["link_text"])

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="532" viewBox="0 0 880 532" role="img" aria-label="About and Education">
  <defs>
    <clipPath id="bioClip">
      <rect width="880" height="532" rx="12"/>
    </clipPath>
    <linearGradient id="bioScrim" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{p['bg']}" stop-opacity="1"/>
      <stop offset="50%" stop-color="{p['bg']}" stop-opacity="0.96"/>
      <stop offset="65%" stop-color="{p['bg']}" stop-opacity="0.32"/>
      <stop offset="78%" stop-color="{p['bg']}" stop-opacity="0"/>
      <stop offset="100%" stop-color="{p['bg']}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="bioVignette" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{p['bg']}" stop-opacity="0.18"/>
      <stop offset="50%" stop-color="{p['bg']}" stop-opacity="0"/>
      <stop offset="100%" stop-color="{p['bg']}" stop-opacity="0.35"/>
    </linearGradient>
  </defs>

  <g clip-path="url(#bioClip)">
    <rect width="880" height="532" fill="{p['bg']}"/>
    {bg_image_layer}
    <rect width="880" height="532" fill="url(#bioScrim)"/>
    <rect width="880" height="532" fill="url(#bioVignette)"/>
  </g>
  <rect width="880" height="532" rx="12" fill="none" stroke="{p['border']}" stroke-width="1.5"/>

  <circle cx="46" cy="44" r="4.5" fill="{p['accent']}"/>
  <text x="60" y="48" fill="{p['muted']}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="12" letter-spacing="1.8">WELCOME TO MY DIGITAL WORLD</text>

  <text x="42" y="92" fill="{p['ink']}" font-family="Georgia, 'Times New Roman', serif" font-size="34" font-weight="400">
    Code. Create. <tspan fill="{p['accent']}" font-style="italic">Innovate.</tspan>
  </text>

  {"".join(about_svg)}

  <line x1="42" y1="304" x2="838" y2="304" stroke="{p['border']}" stroke-width="1"/>

  <text x="42" y="344" fill="{p['ink']}" font-family="Georgia, 'Times New Roman', serif" font-size="28" font-weight="400">
    Education <tspan fill="{p['accent']}" font-style="italic">&amp; Focus</tspan>
  </text>

  {"".join(edu_svg)}

  <circle cx="46" cy="482" r="3" fill="{p['accent']}"/>
  <a href="{link_url}" target="_blank">
    <text x="60" y="486" fill="{p['accent']}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="13">Alternate GitHub: {link_text} &#x2197;</text>
  </a>
</svg>
"""


def render_alt_link_svg(cfg: dict) -> str:
    p = cfg["palette"]
    link_text = html.escape(cfg["link_text"])
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="58" viewBox="0 0 880 58" role="img" aria-label="Alternate GitHub Account">
  <rect width="880" height="58" rx="12" fill="{p['bg']}" stroke="{p['border']}" stroke-width="1.5"/>
  <circle cx="46" cy="29" r="4.5" fill="{p['accent']}"/>
  <text x="62" y="33" fill="{p['muted']}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="12" letter-spacing="1.4">ALTERNATE GITHUB ACCOUNT</text>
  <text x="838" y="34" text-anchor="end" fill="{p['accent']}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="14" font-weight="600">{link_text} &#x2197;</text>
</svg>
"""


def render_heatmap_svg(cfg: dict, days: list[dict]) -> str:
    p = cfg["palette"]
    # Group into weeks of 7 (Sunday..Saturday)
    weeks: list[list[dict | None]] = []
    if days:
        first_dt = datetime.date.fromisoformat(days[0]["date"])
        # Python weekday(): Mon=0..Sun=6 -> Sun=0..Sat=6
        pad_start = (first_dt.weekday() + 1) % 7
        padded: list[dict | None] = [None] * pad_start + days
        for i in range(0, len(padded), 7):
            chunk = padded[i : i + 7]
            if len(chunk) < 7:
                chunk += [None] * (7 - len(chunk))
            weeks.append(chunk)
    weeks = weeks[-53:]

    cell_size = 12
    gap = 3
    step = cell_size + gap
    origin_x = 42
    origin_y = 84

    month_names = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    month_labels = []
    last_month = None
    cells = []

    for w_idx, week in enumerate(weeks):
        x = origin_x + w_idx * step
        # Month label on first week containing a new month
        for d in week:
            if d is not None:
                dt = datetime.date.fromisoformat(d["date"])
                if dt.month != last_month and (w_idx == 0 or dt.day <= 7):
                    month_labels.append(
                        f'<text x="{x}" y="72" fill="{p["muted"]}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11">{month_names[dt.month]}</text>'
                    )
                    last_month = dt.month
                break

        for r_idx, d in enumerate(week):
            if d is None:
                continue
            y = origin_y + r_idx * step
            lvl = d["level"]
            fill = p["cell_empty"] if lvl == 0 else p["shades"][min(lvl - 1, 3)]
            cells.append(
                f'<rect x="{x}" y="{y}" width="{cell_size}" height="{cell_size}" rx="2.5" fill="{fill}">'
                f'<title>{d["date"]}: {d["count"]} contributions</title></rect>'
            )

    # Legend
    legend_x = 708
    legend_y = 204
    legend_rects = [f'<rect x="{legend_x}" y="{legend_y}" width="11" height="11" rx="2.5" fill="{p["cell_empty"]}"/>']
    for idx, shade in enumerate(p["shades"], start=1):
        legend_rects.append(
            f'<rect x="{legend_x + idx * 15}" y="{legend_y}" width="11" height="11" rx="2.5" fill="{shade}"/>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="232" viewBox="0 0 880 232" role="img" aria-label="GitHub Contribution Heatmap">
  <rect width="880" height="232" rx="12" fill="{p['bg']}" stroke="{p['border']}" stroke-width="1.5"/>

  <text x="42" y="42" fill="{p['ink']}" font-family="Georgia, 'Times New Roman', serif" font-size="24">
    Every day, <tspan fill="{p['accent']}" font-style="italic">{html.escape(p.get('phrase', 'in purple'))}</tspan>
  </text>
  <text x="838" y="40" text-anchor="end" fill="{p['muted']}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11" letter-spacing="1.2">REFRESHED EVERY 3H</text>

  {"".join(month_labels)}
  {"".join(cells)}

  <text x="{legend_x - 8}" y="{legend_y + 9}" text-anchor="end" fill="{p['muted']}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11">less</text>
  {"".join(legend_rects)}
  <text x="{legend_x + 78}" y="{legend_y + 9}" fill="{p['muted']}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11">more</text>
</svg>
"""


def render_activity_svg(cfg: dict, stats: dict) -> str:
    p = cfg["palette"]
    months = stats["months"]
    month_names = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    max_val = max((c for _, _, c in months), default=1)
    max_val = max(max_val, 1)

    bar_area_left = 42
    bar_width = 32
    bar_gap = 12
    baseline_y = 204
    max_bar_h = 84

    bars_svg = []
    for idx, (_, m_num, count) in enumerate(months):
        x = bar_area_left + idx * (bar_width + bar_gap)
        h = max(4, round((count / max_val) * max_bar_h)) if count > 0 else 3
        y = baseline_y - h
        is_latest_or_peak = idx == len(months) - 1 or (count == max_val and count > 0)
        fill = p["accent"] if is_latest_or_peak else (p["bar_inactive"] if count > 0 else p["cell_empty"])

        bars_svg.append(
            f'<rect x="{x}" y="{y}" width="{bar_width}" height="{h}" rx="3" fill="{fill}"/>'
        )
        if count > 0:
            label_color = p["accent"] if is_latest_or_peak else p["ink"]
            bars_svg.append(
                f'<text x="{x + bar_width / 2}" y="{y - 6}" text-anchor="middle" fill="{label_color}" '
                f'font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11">{count}</text>'
            )
        bars_svg.append(
            f'<text x="{x + bar_width / 2}" y="{baseline_y + 18}" text-anchor="middle" fill="{p["muted"]}" '
            f'font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11">{month_names[m_num]}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="248" viewBox="0 0 880 248" role="img" aria-label="GitHub 12-Month Activity Stats">
  <rect width="880" height="248" rx="12" fill="{p['bg']}" stroke="{p['border']}" stroke-width="1.5"/>

  <text x="42" y="42" fill="{p['muted']}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11" letter-spacing="1.4">THE LAST 12 MONTHS ON GITHUB</text>
  <text x="42" y="80" fill="{p['ink']}" font-family="Georgia, 'Times New Roman', serif" font-size="34">
    {stats['total']} <tspan font-style="italic" fill="{p['accent']}">contributions</tspan>
  </text>

  {"".join(bars_svg)}

  <!-- Right Stats Column -->
  <line x1="600" y1="34" x2="600" y2="214" stroke="{p['border']}" stroke-width="1"/>

  <text x="634" y="64" fill="{p['ink']}" font-family="Georgia, 'Times New Roman', serif" font-size="28">{stats['current_streak']} <tspan font-style="italic">days</tspan></text>
  <text x="634" y="84" fill="{p['muted']}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="13">current streak, longest {stats['longest_streak']}</text>

  <text x="634" y="132" fill="{p['ink']}" font-family="Georgia, 'Times New Roman', serif" font-size="28">{stats['active_days']} <tspan fill="{p['muted']}">/ 365</tspan></text>
  <text x="634" y="152" fill="{p['muted']}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="13">days with a commit</text>

  <text x="634" y="200" fill="{p['ink']}" font-family="Georgia, 'Times New Roman', serif" font-size="28">{stats['busiest']}</text>
  <text x="634" y="220" fill="{p['muted']}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="13">on the busiest day</text>
</svg>
"""


def main() -> None:
    cfg = load_config()
    CARDS_DIR.mkdir(parents=True, exist_ok=True)
    token = os.environ.get("GITHUB_TOKEN")
    days = fetch_github_contributions(cfg["username"], token)
    stats = compute_stats(days)

    (CARDS_DIR / "hero.svg").write_text(render_hero_svg(cfg), encoding="utf-8")
    (CARDS_DIR / "bio.svg").write_text(render_bio_svg(cfg), encoding="utf-8")
    (CARDS_DIR / "alt-link.svg").write_text(render_alt_link_svg(cfg), encoding="utf-8")
    (CARDS_DIR / "heatmap.svg").write_text(render_heatmap_svg(cfg, days), encoding="utf-8")
    (CARDS_DIR / "activity.svg").write_text(render_activity_svg(cfg, stats), encoding="utf-8")
    print(f"Generated 5 SVG cards in {CARDS_DIR} (total={stats['total']}, active={stats['active_days']})")


if __name__ == "__main__":
    main()
