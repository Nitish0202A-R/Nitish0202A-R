#!/usr/bin/env python3

from __future__ import annotations
import datetime as dt
import json
import os
import sys
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'assets/07-github-stats.svg'
LOGIN = os.environ.get('PROFILE_LOGIN', 'nitish0202a-r')
TOKEN = os.environ.get('GH_TOKEN', '')
UTC = dt.timezone.utc


def request(path, payload=None):
    url = 'https://api.github.com' + path
    headers = {
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'GitHub-Profile-Stats-Generator'
    }

    if TOKEN:
        headers['Authorization'] = 'Bearer ' + TOKEN

    if payload is not None:
        headers['Content-Type'] = 'application/json'

    with urlopen(
        Request(
            url,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers=headers
        ),
        timeout=25
    ) as response:
        return json.load(response)


def fetch():
    login = quote(LOGIN, safe='')
    user = request('/users/' + login)
    stars = 0
    page = 1

    while True:
        repos = request(
            f'/users/{login}/repos?per_page=100&page={page}&type=owner'
        )

        if not isinstance(repos, list):
            raise ValueError('Unexpected repository data')

        stars += sum(
            int(repo['stargazers_count'])
            for repo in repos
            if not repo.get('private')
        )

        if len(repos) < 100:
            break

        page += 1

    values = {
        'repositories': int(user['public_repos']),
        'followers': int(user['followers']),
        'stars': stars
    }

    calendar = None

    if TOKEN:
        try:
            data = request('/graphql', {
                'query': '''
                query($login:String!) {
                  user(login:$login) {
                    contributionsCollection {
                      contributionCalendar {
                        totalContributions
                        weeks {
                          contributionDays {
                            date
                            contributionCount
                          }
                        }
                      }
                    }
                  }
                }
                ''',
                'variables': {'login': LOGIN}
            })

            if data.get('errors'):
                raise RuntimeError('Calendar query returned an error')

            calendar = data['data']['user']['contributionsCollection']['contributionCalendar']

        except Exception as exc:
            print(
                f'Contribution calendar unavailable ({type(exc).__name__})',
                file=sys.stderr
            )

    return values, calendar


def streaks(calendar):
    days = sorted(
        (dt.date.fromisoformat(day['date']), int(day['contributionCount']))
        for week in calendar['weeks']
        for day in week['contributionDays']
    )

    longest = run = 0
    prev = None

    for date, count in days:
        if count:
            run = (
                run + 1
                if prev is not None and date == prev + dt.timedelta(days=1)
                else 1
            )
            longest = max(longest, run)
        else:
            run = 0

        prev = date

    if (
        days
        and days[-1][0] == dt.datetime.now(UTC).date()
        and days[-1][1] == 0
    ):
        run = 0

        for idx in range(len(days) - 2, -1, -1):
            if (
                not days[idx][1]
                or days[idx + 1][0] - days[idx][0] != dt.timedelta(days=1)
            ):
                break

            run += 1

        longest = max(longest, run)

    return run, longest


def render(values=None, calendar=None, stamp=None):
    out = []

    def add(x):
        out.append(x)

    def rect(x, y, w, h, fill, stroke='none', r=10):
        add(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" '
            f'rx="{r}" fill="{fill}" stroke="{stroke}"/>'
        )

    def text(
        x, y, t, size=18, fill='#F7F7FA',
        weight=400, font='Arial, sans-serif', anchor='start'
    ):
        add(
            f'<text x="{x}" y="{y}" font-family="{font}" '
            f'font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}">'
            f'{escape(str(t))}</text>'
        )

    add('''
    <svg xmlns="http://www.w3.org/2000/svg"
         width="1100" height="454"
         viewBox="0 0 1100 454"
         role="img" aria-label="GitHub activity dashboard">

      <defs>
        <linearGradient id="bg" x1="0" x2="1" y1="0" y2="1">
          <stop stop-color="#151620"/>
          <stop offset=".55" stop-color="#0D1119"/>
          <stop offset="1" stop-color="#200E18"/>
        </linearGradient>

        <linearGradient id="edge">
          <stop stop-color="#734552"/>
          <stop offset=".45" stop-color="#303746"/>
          <stop offset="1" stop-color="#E52A49"/>
        </linearGradient>
      </defs>
    ''')

    rect(2, 2, 1096, 450, 'url(#bg)', 'url(#edge)', 22)

    add('<path d="M32 2H185" stroke="#FF405D" stroke-width="3"/>')

    text(45, 47, 'GITHUB ACTIVITY', 15, '#FF8C9E', 600, 'monospace')
    text(45, 91, 'Developer stats dashboard', 34, weight=700)
    text(
        45, 120,
        'Public GitHub metrics · Scheduled refresh every 6 hours',
        17, '#ADB5C7'
    )

    current, longest = streaks(calendar) if calendar else (None, None)

    metrics = [
        ('Public repos', values['repositories'] if values else None),
        ('Followers', values['followers'] if values else None),
        ('Public stars', values['stars'] if values else None),
        ('Contributions', calendar['totalContributions'] if calendar else None),
        ('Current streak', current),
        ('Longest streak', longest)
    ]

    for i, (label, v) in enumerate(metrics):
        x = 45 + i * 170

        rect(x, 145, 160, 93, '#111722', '#454050', 11)
        text(x + 12, 169, label, 14, '#FF8C9E', 600)

        val = '—' if v is None else f'{v:,}' + (
            'd' if 'streak' in label.lower() else ''
        )

        text(x + 12, 213, val, 28, weight=700)

    rect(45, 255, 1010, 157, '#111722', '#454050', 12)

    text(
        62, 281,
        'CONTRIBUTION CALENDAR / LAST 12 MONTHS',
        13, '#74E8D1', 600, 'monospace'
    )

    if calendar:
        weeks = calendar['weeks']
        pitch = min(17, 960 / max(1, len(weeks)))
        cell = pitch - 3
        y0 = 291

        for i, week in enumerate(weeks):
            for day in week['contributionDays']:
                date = dt.date.fromisoformat(day['date'])
                weekday = (date.weekday() + 1) % 7
                n = day['contributionCount']

                shade = (
                    '#242B38' if n == 0 else
                    '#5B2535' if n <= 2 else
                    '#A3384E' if n <= 5 else
                    '#E64361' if n <= 10 else
                    '#FF8C9E'
                )

                rect(
                    round(64 + i * pitch, 2),
                    round(y0 + weekday * pitch, 2),
                    round(cell, 2),
                    round(cell, 2),
                    shade,
                    r=2
                )

    else:
        text(62, 326, 'Calendar not available yet.', 20, weight=600)
        text(62, 355, 'Run the profile stats workflow to load your GitHub data.',
             16, '#ADB5C7')

    text(
        45, 437,
        ('Last successful refresh: ' + stamp + ' UTC')
        if stamp else 'Awaiting first workflow run — no sample counts are shown.',
        14, '#ADB5C7', font='monospace'
    )

    add('</svg>')

    return '\n'.join(out) + '\n'


def main():
    TARGET.parent.mkdir(parents=True, exist_ok=True)

    if '--placeholder' in sys.argv:
        TARGET.write_text(render(), encoding='utf-8')
        return

    values, calendar = fetch()

    stamp = dt.datetime.now(UTC).strftime('%Y-%m-%d %H:%M')

    result = render(values, calendar, stamp)
    temp = TARGET.with_suffix('.tmp')

    temp.write_text(result, encoding='utf-8')
    temp.replace(TARGET)

    print('Updated', TARGET.relative_to(ROOT))


if __name__ == '__main__':
    main()
