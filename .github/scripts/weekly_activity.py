"""Render public default-branch commits authored by Zestziz in the last 7 days."""
import collections
import datetime as dt
import html
import json
import os
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request

USER = "Zestziz"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
ROOT = Path(__file__).resolve().parents[2]


def fetch(path, params=None):
    url = "https://api.github.com" + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-weekly-activity"}
    if TOKEN:
        headers["Authorization"] = "Bearer " + TOKEN
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as response:
        return json.load(response)


def pages(path, params=None):
    page = 1
    while True:
        items = fetch(path, {**(params or {}), "per_page": 100, "page": page})
        yield from items
        if len(items) < 100:
            return
        page += 1


def main():
    now = dt.datetime.now(dt.timezone.utc)
    since = (now - dt.timedelta(days=7)).isoformat()
    counts = collections.Counter()
    total = 0
    for repo in pages(f"/users/{USER}/repos", {"type": "owner"}):
        if repo["private"] or repo["fork"]:
            continue
        try:
            commits = sum(1 for _ in pages(
                f"/repos/{USER}/{repo['name']}/commits",
                {"author": USER, "since": since},
            ))
        except urllib.error.HTTPError as exc:
            if exc.code == 409:  # Empty repository
                continue
            raise
        if commits:
            counts[repo.get("language") or "Other"] += commits
            total += commits

    rows = counts.most_common()
    if len(rows) > 6:
        rows = rows[:5] + [("Other languages", sum(n for _, n in rows[5:]))]
    height = 100 + max(1, len(rows)) * 32
    esc = html.escape
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="560" height="{height}" viewBox="0 0 560 {height}" role="img">',
        '<title>Weekly GitHub coding activity</title>',
        f'<rect width="560" height="{height}" rx="12" fill="#0d1117"/>',
        '<g font-family="system-ui, sans-serif">',
        '<text x="20" y="30" font-size="18" font-weight="700" fill="#00ff91">Weekly coding activity</text>',
        f'<text x="20" y="53" font-size="12" fill="#c9d1d9">{total} public commits · last 7 days · updated {now:%Y-%m-%d} UTC</text>',
    ]
    if not rows:
        parts.append('<text x="20" y="88" font-size="13" fill="#c9d1d9">No matching public commits this week.</text>')
    for i, (language, count) in enumerate(rows):
        y = 75 + 32 * i
        width = max(2, round(270 * count / total))
        parts.extend([
            f'<text x="20" y="{y + 15}" font-size="12" fill="#c9d1d9">{esc(language)}</text>',
            f'<rect x="160" y="{y}" width="270" height="18" rx="5" fill="#212936"/>',
            f'<rect x="160" y="{y}" width="{width}" height="18" rx="5" fill="#00f0ff"/>',
            f'<text x="445" y="{y + 14}" font-size="12" fill="#c9d1d9">{count}</text>',
        ])
    parts.append('</g></svg>')
    (ROOT / "assets" / "weekly-activity.svg").write_text("\n".join(parts) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
