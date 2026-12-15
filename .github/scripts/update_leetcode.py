import json
import os
import urllib.request
from datetime import datetime, timezone, timedelta

USERNAME = os.environ.get("LEETCODE_USERNAME", "sukesh-2006")
OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "assets", "leetcode")
os.makedirs(OUT_DIR, exist_ok=True)

GRAPHQL_URL = "https://leetcode.com/graphql"

QUERY = """
query getUserProfile($username: String!) {
  allQuestionsCount {
    difficulty
    count
  }
  matchedUser(username: $username) {
    username
    profile {
      realName
      ranking
    }
    submitStats: submitStatsGlobal {
      acSubmissionNum {
        difficulty
        count
      }
    }
    badges {
      id
      displayName
    }
  }
  userContestRanking(username: $username) {
    attendedContestsCount
    rating
    globalRanking
    totalParticipants
    topPercentage
    badge {
      name
    }
  }
  userContestRankingHistory(username: $username) {
    attended
    rating
    contest {
      title
      startTime
    }
  }
}
"""


CALENDAR_QUERY = """
query getUserCalendar($username: String!) {
  matchedUser(username: $username) {
    userCalendar {
      streak
      totalActiveDays
      submissionCalendar
    }
  }
}
"""


def _graphql(query: str, username: str) -> dict:
    payload = json.dumps({"query": query, "variables": {"username": username}}).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0",
        "Origin": "https://leetcode.com",
        "Referer": f"https://leetcode.com/u/{username}/",
    }
    session = os.environ.get("LEETCODE_SESSION", "").strip()
    if session:
        headers["Cookie"] = f"LEETCODE_SESSION={session}"
    csrf = os.environ.get("LEETCODE_CSRF", "").strip()
    if csrf:
        headers["x-csrftoken"] = csrf
        headers["Cookie"] = headers.get("Cookie", "") + f"; csrftoken={csrf}"
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_leetcode_data(username: str) -> dict:
    res = _graphql(QUERY, username)
    if not res.get("data", {}).get("matchedUser"):
        raise RuntimeError(f"LeetCode GraphQL error: {res.get('errors')}")
    data = res["data"]

    session_set = bool(os.environ.get("LEETCODE_SESSION", "").strip())
    print(f"LEETCODE_SESSION configured: {session_set}")
    cal_res = _graphql(CALENDAR_QUERY, username)
    if cal_res.get("errors"):
        print(f"Calendar query warning: {cal_res['errors']}")
    cal = ((cal_res.get("data") or {}).get("matchedUser") or {}).get("userCalendar")
    data["matchedUser"]["userCalendar"] = cal or {}
    return data


def esc(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def build_contest_svg(data: dict) -> str:
    user = data["matchedUser"]
    real_name = user["profile"].get("realName") or user["username"]
    rank = user["profile"].get("ranking") or 0
    contest = data.get("userContestRanking") or {}
    rating = round(contest.get("rating") or 0)
    level = (contest.get("badge") or {}).get("name") or "Unrated"
    global_rank = contest.get("globalRanking") or 0
    total_part = contest.get("totalParticipants") or 0
    attended = contest.get("attendedContestsCount") or 0
    top_pct = contest.get("topPercentage") or 0.0

    history = [h for h in (data.get("userContestRankingHistory") or []) if h.get("attended")]
    # Chart area: x from 30 to 805, y from 115 to 235
    cx0, cy0, cw, ch = 36, 115, 768, 120
    polyline_pts = ""
    area_pts = ""
    last_x, last_y = cx0 + cw, cy0 + ch // 2
    min_year, max_year = "", ""

    if history:
        ratings = [h["rating"] for h in history]
        r_min = min(min(ratings), 1450)
        r_max = max(max(ratings), 2150)
        span = max(r_max - r_min, 100)
        pts = []
        n = len(history)
        for i, h in enumerate(history):
            x = cx0 + (i / max(n - 1, 1)) * cw
            y = cy0 + ch - ((h["rating"] - r_min) / span) * ch
            pts.append((x, y))
        polyline_pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        area_pts = f"{pts[0][0]:.1f},{cy0 + ch} " + polyline_pts + f" {pts[-1][0]:.1f},{cy0 + ch}"
        last_x, last_y = pts[-1]
        min_year = datetime.fromtimestamp(history[0]["contest"]["startTime"], tz=timezone.utc).strftime("%Y")
        max_year = datetime.fromtimestamp(history[-1]["contest"]["startTime"], tz=timezone.utc).strftime("%Y")

        def y_for_rating(val):
            if r_min <= val <= r_max:
                return cy0 + ch - ((val - r_min) / span) * ch
            return None

        knight_y = y_for_rating(1850)
        guardian_y = y_for_rating(2150)
    else:
        knight_y = None
        guardian_y = None

    threshold_lines = ""
    if knight_y is not None:
        threshold_lines += f'<line x1="{cx0}" y1="{knight_y:.1f}" x2="{cx0 + cw}" y2="{knight_y:.1f}" stroke="#38BDF8" stroke-width="1" stroke-dasharray="4 4" opacity="0.5"/>'
        threshold_lines += f'<text x="{cx0}" y="{knight_y - 4:.1f}" font-family="Segoe UI, Arial, sans-serif" font-size="10" fill="#38BDF8" opacity="0.8">Knight (1850)</text>'
    if guardian_y is not None:
        threshold_lines += f'<line x1="{cx0}" y1="{guardian_y:.1f}" x2="{cx0 + cw}" y2="{guardian_y:.1f}" stroke="#F59E0B" stroke-width="1" stroke-dasharray="4 4" opacity="0.5"/>'
        threshold_lines += f'<text x="{cx0}" y="{guardian_y - 4:.1f}" font-family="Segoe UI, Arial, sans-serif" font-size="10" fill="#F59E0B" opacity="0.8">Guardian (2150)</text>'

    level_color = "#38BDF8" if level == "Knight" else ("#F59E0B" if level == "Guardian" else "#94A3B8")

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 270" width="840" height="270">
  <defs>
    <linearGradient id="ratingGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#FFA116" stop-opacity="0.32"/>
      <stop offset="100%" stop-color="#FFA116" stop-opacity="0.0"/>
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="838" height="268" rx="14" fill="#1A1A1A" stroke="#2D2D2D" stroke-width="1.5"/>

  <!-- Header Metrics -->
  <text x="28" y="34" font-family="Segoe UI, Arial, sans-serif" font-size="13" fill="#9CA3AF">{esc(real_name)} (@{esc(user["username"])}) • Rank {rank:,}</text>

  <text x="28" y="60" font-family="Segoe UI, Arial, sans-serif" font-size="12" fill="#9CA3AF">Contest Rating</text>
  <text x="28" y="88" font-family="Segoe UI, Arial, sans-serif" font-size="26" font-weight="bold" fill="#FFFFFF">{rating:,}</text>

  <text x="180" y="60" font-family="Segoe UI, Arial, sans-serif" font-size="12" fill="#9CA3AF">Level</text>
  <text x="180" y="88" font-family="Segoe UI, Arial, sans-serif" font-size="22" font-weight="bold" fill="{level_color}">{esc(level)}</text>

  <text x="315" y="60" font-family="Segoe UI, Arial, sans-serif" font-size="12" fill="#9CA3AF">Global Ranking</text>
  <text x="315" y="86" font-family="Segoe UI, Arial, sans-serif" font-size="18" font-weight="600" fill="#FFFFFF">{global_rank:,}<tspan font-size="13" fill="#6B7280">/{total_part:,}</tspan></text>

  <text x="530" y="60" font-family="Segoe UI, Arial, sans-serif" font-size="12" fill="#9CA3AF">Attended</text>
  <text x="530" y="86" font-family="Segoe UI, Arial, sans-serif" font-size="20" font-weight="600" fill="#FFFFFF">{attended}</text>

  <text x="665" y="60" font-family="Segoe UI, Arial, sans-serif" font-size="12" fill="#9CA3AF">Top</text>
  <text x="665" y="88" font-family="Segoe UI, Arial, sans-serif" font-size="24" font-weight="bold" fill="#FFA116">{top_pct:.2f}%</text>

  <!-- Contest Rating Graph -->
  {threshold_lines}
  <polygon points="{area_pts}" fill="url(#ratingGrad)"/>
  <polyline points="{polyline_pts}" fill="none" stroke="#FFA116" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="4.5" fill="#FFFFFF" stroke="#FFA116" stroke-width="2.5"/>

  <text x="{cx0}" y="254" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="#6B7280">{min_year}</text>
  <text x="{cx0 + cw}" y="254" text-anchor="end" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="#6B7280">{max_year}</text>
</svg>
'''


def build_stats_svg(data: dict) -> str:
    user = data["matchedUser"]
    totals = {q["difficulty"]: q["count"] for q in data["allQuestionsCount"]}
    solved = {s["difficulty"]: s["count"] for s in user["submitStats"]["acSubmissionNum"]}

    all_s, all_t = solved.get("All", 0), max(totals.get("All", 1), 1)
    easy_s, easy_t = solved.get("Easy", 0), max(totals.get("Easy", 1), 1)
    med_s, med_t = solved.get("Medium", 0), max(totals.get("Medium", 1), 1)
    hard_s, hard_t = solved.get("Hard", 0), max(totals.get("Hard", 1), 1)

    # Ring math (r = 52 -> circumference = 326.73)
    r = 52
    circ = 2 * 3.14159265 * r
    easy_arc = circ * (easy_s / all_t)
    med_arc = circ * (med_s / all_t)
    hard_arc = circ * (hard_s / all_t)

    badges = user.get("badges") or []
    badge_count = len(badges)
    recent_badge = badges[0]["displayName"] if badges else "None"

    cal = user.get("userCalendar") or {}
    streak = cal.get("streak") or 0
    active_days = cal.get("totalActiveDays") or 0
    sub_cal = json.loads(cal.get("submissionCalendar") or "{}")

    # Convert unix timestamps (UTC day) to date -> count
    day_counts = {}
    for ts_str, cnt in sub_cal.items():
        dt = datetime.fromtimestamp(int(ts_str), tz=timezone.utc).date()
        day_counts[dt] = day_counts.get(dt, 0) + cnt

    today = datetime.now(timezone.utc).date()
    start_day = today - timedelta(days=364)
    # Align start_day back to Sunday for clean 7-row grid
    start_sunday = start_day - timedelta(days=(start_day.weekday() + 1) % 7)
    total_subs_year = sum(cnt for dt, cnt in day_counts.items() if dt >= start_day)

    heatmap_rects = []
    month_labels = []
    last_month = None
    col = 0
    cur = start_sunday
    while cur <= today:
        for row in range(7):
            d = cur + timedelta(days=row)
            if d > today:
                break
            if row == 0 and d.month != last_month and col < 51:
                month_labels.append(
                    f'<text x="{28 + col * 14.8:.1f}" y="318" font-family="Segoe UI, Arial, sans-serif" font-size="10" fill="#9CA3AF">{d.strftime("%b")}</text>'
                )
                last_month = d.month
            cnt = day_counts.get(d, 0)
            if cnt == 0:
                fill = "#2D2D2D"
            elif cnt <= 2:
                fill = "#0E4429"
            elif cnt <= 5:
                fill = "#006D32"
            elif cnt <= 9:
                fill = "#26A641"
            else:
                fill = "#39D353"
            x = 28 + col * 14.8
            y = 205 + row * 14
            heatmap_rects.append(f'<rect x="{x:.1f}" y="{y}" width="11" height="11" rx="2.2" fill="{fill}"/>')
        cur += timedelta(days=7)
        col += 1

    # Progress bar widths (max 210)
    def bar_w(s, t):
        return max(4.0, 210.0 * (s / t))

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 336" width="840" height="336">
  <rect x="1" y="1" width="838" height="334" rx="14" fill="#1A1A1A" stroke="#2D2D2D" stroke-width="1.5"/>

  <!-- Solved Ring -->
  <g transform="translate(105, 92)">
    <circle cx="0" cy="0" r="{r}" fill="none" stroke="#2D2D2D" stroke-width="9"/>
    <circle cx="0" cy="0" r="{r}" fill="none" stroke="#00B8A3" stroke-width="9" stroke-dasharray="{easy_arc:.1f} {circ:.1f}" transform="rotate(-90)"/>
    <circle cx="0" cy="0" r="{r}" fill="none" stroke="#FFC01E" stroke-width="9" stroke-dasharray="{med_arc:.1f} {circ:.1f}" stroke-dashoffset="{-easy_arc:.1f}" transform="rotate(-90)"/>
    <circle cx="0" cy="0" r="{r}" fill="none" stroke="#FF375F" stroke-width="9" stroke-dasharray="{hard_arc:.1f} {circ:.1f}" stroke-dashoffset="{-(easy_arc + med_arc):.1f}" transform="rotate(-90)"/>
    <text x="0" y="-2" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="22" font-weight="bold" fill="#FFFFFF">{all_s}</text>
    <text x="0" y="15" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="#9CA3AF">/ {all_t} Solved</text>
  </g>

  <!-- Difficulty Bars -->
  <g transform="translate(195, 36)">
    <text x="0" y="14" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="600" fill="#00B8A3">Easy</text>
    <text x="210" y="14" text-anchor="end" font-family="Segoe UI, Arial, sans-serif" font-size="12" fill="#E5E7EB">{easy_s} <tspan fill="#6B7280">/ {easy_t}</tspan></text>
    <rect x="0" y="21" width="210" height="7" rx="3.5" fill="#2D2D2D"/>
    <rect x="0" y="21" width="{bar_w(easy_s, easy_t):.1f}" height="7" rx="3.5" fill="#00B8A3"/>

    <text x="0" y="52" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="600" fill="#FFC01E">Medium</text>
    <text x="210" y="52" text-anchor="end" font-family="Segoe UI, Arial, sans-serif" font-size="12" fill="#E5E7EB">{med_s} <tspan fill="#6B7280">/ {med_t}</tspan></text>
    <rect x="0" y="59" width="210" height="7" rx="3.5" fill="#2D2D2D"/>
    <rect x="0" y="59" width="{bar_w(med_s, med_t):.1f}" height="7" rx="3.5" fill="#FFC01E"/>

    <text x="0" y="90" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="600" fill="#FF375F">Hard</text>
    <text x="210" y="90" text-anchor="end" font-family="Segoe UI, Arial, sans-serif" font-size="12" fill="#E5E7EB">{hard_s} <tspan fill="#6B7280">/ {hard_t}</tspan></text>
    <rect x="0" y="97" width="210" height="7" rx="3.5" fill="#2D2D2D"/>
    <rect x="0" y="97" width="{bar_w(hard_s, hard_t):.1f}" height="7" rx="3.5" fill="#FF375F"/>
  </g>

  <!-- Divider & Badges / Streak Summary -->
  <line x1="445" y1="28" x2="445" y2="152" stroke="#2D2D2D" stroke-width="1.5"/>
  <g transform="translate(475, 42)">
    <text x="0" y="10" font-family="Segoe UI, Arial, sans-serif" font-size="12" fill="#9CA3AF">Badges Earned</text>
    <text x="0" y="38" font-family="Segoe UI, Arial, sans-serif" font-size="26" font-weight="bold" fill="#FFFFFF">{badge_count}</text>
    <text x="0" y="64" font-family="Segoe UI, Arial, sans-serif" font-size="12" fill="#9CA3AF">Most Recent Badge</text>
    <text x="0" y="86" font-family="Segoe UI, Arial, sans-serif" font-size="16" font-weight="600" fill="#38BDF8">{esc(recent_badge)}</text>
  </g>

  <line x1="28" y1="168" x2="812" y2="168" stroke="#2D2D2D" stroke-width="1"/>

  <!-- Heatmap Header -->
  <text x="28" y="192" font-family="Segoe UI, Arial, sans-serif" font-size="14" font-weight="bold" fill="#FFFFFF">{total_subs_year:,} <tspan font-weight="normal" font-size="12" fill="#9CA3AF">submissions in the past one year</tspan></text>
  <text x="812" y="192" text-anchor="end" font-family="Segoe UI, Arial, sans-serif" font-size="12" fill="#9CA3AF">Total active days: <tspan fill="#FFFFFF" font-weight="600">{active_days}</tspan>  •  Max streak: <tspan fill="#FFFFFF" font-weight="600">{streak}</tspan></text>

  <!-- 1-Year Submission Heatmap -->
  {"".join(heatmap_rects)}
  {"".join(month_labels)}
</svg>
'''


def main():
    data = fetch_leetcode_data(USERNAME)
    with open(os.path.join(OUT_DIR, "contest.svg"), "w") as f:
        f.write(build_contest_svg(data))
    with open(os.path.join(OUT_DIR, "stats.svg"), "w") as f:
        f.write(build_stats_svg(data))
    print(f"Updated LeetCode SVGs for {USERNAME} in {OUT_DIR}")


if __name__ == "__main__":
    main()
