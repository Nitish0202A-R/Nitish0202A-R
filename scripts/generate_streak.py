#!/usr/bin/env python3
"""Refresh the three-card SVG using GitHub's contribution calendar."""
import argparse
import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "assets" / "08-github-streak.svg"
API = "https://api.github.com/graphql"
USER = "nitish0202a-r"

PROFILE = """
query($login: String!) {
  user(login: $login) {
    createdAt
    contributionsCollection { contributionYears }
  }
}
"""
CALENDAR = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

def graphql(token, query, variables):
    request = Request(API, data=json.dumps({"query": query, "variables": variables}).encode(),
                      headers={"Authorization": f"Bearer {token}",
                               "Content-Type": "application/json",
                               "User-Agent": "github-engineering-streak/1.0"})
    try:
        with urlopen(request, timeout=45) as response:
            result = json.load(response)
    except HTTPError as error:
        raise RuntimeError(f"GitHub API returned HTTP {error.code}. Check token permissions.") from error
    if result.get("errors"):
        raise RuntimeError("GitHub GraphQL: " + "; ".join(e["message"] for e in result["errors"]))
    user = result.get("data", {}).get("user")
    if user is None:
        raise RuntimeError("GitHub user is unavailable.")
    return user

def fetch_days(token, username, now):
    profile = graphql(token, PROFILE, {"login": username})
    created = date.fromisoformat(profile["createdAt"][:10])
    today = now.date()
    # Include the current year even when it does not contain contributions yet.
    years = set(profile["contributionsCollection"]["contributionYears"])
    years.update(range(created.year, today.year + 1))
    days = {}
    for year in sorted(y for y in years if created.year <= y <= today.year):
        start = max(date(year, 1, 1), created)
        end = min(date(year, 12, 31), today)
        user = graphql(token, CALENDAR, {
            "login": username,
            "from": f"{start}T00:00:00Z",
            "to": now.strftime("%Y-%m-%dT%H:%M:%SZ") if end == today else f"{end}T23:59:59Z",
        })
        collection = user["contributionsCollection"]["contributionCalendar"]
        for week in collection["weeks"]:
            for day in week["contributionDays"]:
                point = date.fromisoformat(day["date"])
                if start <= point <= end:
                    days[point] = int(day["contributionCount"])
    return days

def stats(days, today):
    # Count distinct consecutive UTC calendar dates with at least one contribution.
    # If today is still empty, yesterday can keep an active streak alive.
    active = sorted(d for d, n in days.items() if n > 0 and d <= today)
    total = sum(n for d, n in days.items() if d <= today)
    longest = running = 0
    previous = None
    for day in active:
        running = running + 1 if previous and day - previous == timedelta(days=1) else 1
        longest = max(longest, running)
        previous = day
    current = running if previous and today - previous <= timedelta(days=1) else 0
    return total, current, longest

def render(values):
    icons = [
        '<path d="M-12 0h8m8 0h8"/><circle cx="0" cy="0" r="4"/>',
        '<path d="M-2-12c2 6-4 7-3 12 1-3 3-3 4-5 1 4 6 5 6 10 0 4-3 8-8 8-6 0-10-4-10-10 0-3 2-6 5-9-1 4 1 5 2 5C-5-5-1-8-2-12Z" transform="translate(4 -1) scale(.9)"/>',
        '<path d="M-8-11H8V-5c0 6-4 10-8 10S-8 1-8-5Z M-8-8h-4v3c0 4 3 6 6 6 M8-8h4v3c0 4-3 6-6 6 M0 5v5 M-6 14V11H6v3Z"/>',
    ]
    labels = ["TOTAL CONTRIBUTIONS", "CURRENT STREAK", "LONGEST STREAK"]
    cards = []
    for i, (value, icon, label) in enumerate(zip(values, icons, labels)):
        x = 20 + i * 310
        center = x + 150
        number = "—" if value is None else f"{value:,}"
        cards.append(f'''    <rect x="{x}" y="124" width="300" height="142" rx="11" fill="#090C12" stroke="#34272D"/>
    <g transform="translate({center} 155)" fill="none" stroke="#FF3434" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">{icon}</g>
    <text x="{center}" y="214" text-anchor="middle" fill="#F4F7FA" font-size="34" font-weight="600">{number}</text>
    <text x="{center}" y="246" text-anchor="middle" fill="#B0B5BF" font-size="14">{label}</text>''')
    desc = "; ".join(f"{label}: {value if value is not None else 'awaiting first successful update'}" for label, value in zip(labels, values))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="960" height="280" viewBox="0 0 960 280" role="img" aria-labelledby="title description">
  <title id="title">GitHub Engineering Activity</title>
  <desc id="description">{desc}</desc>
  <rect width="960" height="280" rx="20" fill="#090C12"/>
  <g font-family="Arial, Helvetica, sans-serif">
    <g transform="translate(24 29)" fill="none" stroke="#FF3434" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <rect x="0" y="0" width="17" height="17" rx="3"/>
      <path d="M3 9l3-3 4 5 4-6"/>
    </g>
    <text x="55" y="46" fill="#F4F7FA" font-size="22" font-weight="700">GITHUB ENGINEERING ACTIVITY</text>
    <text x="20" y="87" fill="#D0D3DA" font-size="18">CONTRIBUTIONS / CONSISTENCY / DEVELOPMENT</text>
    <rect x="20" y="105" width="920" height="3" fill="#FF3434"/>
{chr(10).join(cards)}
  </g>
</svg>
'''

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--placeholder", action="store_true", help="Render a placeholder without any API request.")
    args = parser.parse_args()
    if args.placeholder:
        values = (None, None, None)
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise RuntimeError("GITHUB_TOKEN is missing. Run the GitHub Actions workflow.")
        now = datetime.now(timezone.utc)
        values = stats(fetch_days(token, USER, now), now.date())
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    # Avoid overwriting the last good SVG if the API request failed.
    temporary = OUTPUT.with_suffix(".tmp")
    temporary.write_text(render(values), encoding="utf-8")
    temporary.replace(OUTPUT)
    print("Updated", OUTPUT.relative_to(ROOT), values)

if __name__ == "__main__":
    main()
