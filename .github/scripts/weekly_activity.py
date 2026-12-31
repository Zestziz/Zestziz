"""Render weekly public GitHub activity using changed lines by file type."""
import collections
from concurrent.futures import ThreadPoolExecutor
import time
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

# Classify tracked files by extension. These are file types, not time spent.
EXTENSIONS = {
    "TypeScript": "ts tsx mts cts", "JavaScript": "js jsx mjs cjs",
    "Python": "py pyw", "Java": "java", "C": "c h", "C#": "cs",
    "C++": "cpp cc cxx hpp hh hxx", "Rust": "rs", "Go": "go",
    "HTML": "html htm", "CSS": "css", "SCSS": "scss", "Sass": "sass",
    "JSON": "json jsonc", "Markdown": "md mdx markdown",
    "YAML": "yml yaml", "TOML": "toml", "XML": "xml", "SVG": "svg",
    "SQL": "sql", "PHP": "php", "Lua": "lua", "Luau": "luau",
    "Ruby": "rb", "Kotlin": "kt kts", "Swift": "swift", "Dart": "dart",
    "Shell": "sh bash zsh", "PowerShell": "ps1 psm1", "R": "r",
    "Vue": "vue", "Svelte": "svelte",
    "GDScript": "gd", "Clojure": "clj cljs", "Elixir": "ex exs",
    "Scala": "scala", "Objective-C": "m mm", "GraphQL": "graphql gql",
    "Prisma": "prisma", "Solidity": "sol", "Assembly": "asm s",
}
BY_EXTENSION = {ext: language for language, exts in EXTENSIONS.items() for ext in exts.split()}


def classify(filename):
    name = Path(filename).name
    if name.lower().startswith("dockerfile"):
        return "Dockerfile"
    if name.lower() in ("makefile", "gnumakefile"):
        return "Makefile"
    ext = Path(name).suffix.lower().lstrip(".")
    return BY_EXTENSION.get(ext, "." + ext if ext else "Extensionless")


def fetch(path, params=None):
    url = "https://api.github.com" + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-weekly-activity"}
    if TOKEN:
        headers["Authorization"] = "Bearer " + TOKEN
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise
        except (TimeoutError, urllib.error.URLError, OSError):
            if attempt == 3:
                raise
        time.sleep(2 ** attempt)



def pages(path, params=None):
    page = 1
    while True:
        items = fetch(path, {**(params or {}), "per_page": 100, "page": page})
        yield from items
        if len(items) < 100:
            return
        page += 1


def changed_files(repo, sha):
    # The commit endpoint paginates its files at 100 per page.
    for page in range(1, 31):
        detail = fetch(f"/repos/{USER}/{repo}/commits/{sha}", {"per_page": 100, "page": page})
        files = detail.get("files", [])
        yield from files
        if len(files) < 100:
            return
    raise RuntimeError(f"Commit {sha} exceeds GitHub's 3,000-file limit")


def main():
    now = dt.datetime.now(dt.timezone.utc)
    since = (now - dt.timedelta(days=7)).isoformat()
    counts = collections.Counter()
    work = []
    for repo in pages(f"/users/{USER}/repos", {"type": "owner"}):
        if repo["private"] or repo["fork"]:
            continue
        try:
            commits = list(pages(f"/repos/{USER}/{repo['name']}/commits", {"author": USER, "since": since}))
        except urllib.error.HTTPError as exc:
            if exc.code == 409:
                continue  # Empty repository
            raise
        work.extend((repo["name"], commit["sha"]) for commit in commits)

    def count_lines(item):
        repo, sha = item
        result = collections.Counter()
        for file in changed_files(repo, sha):
            lines = file["additions"] + file["deletions"]
            if lines:
                result[classify(file["filename"])] += lines
        return result

    # Limit concurrency to avoid overwhelming the GitHub API.
    with ThreadPoolExecutor(max_workers=6) as pool:
        for result in pool.map(count_lines, work):
            counts.update(result)
    total_commits = len(work)

    render(now, total_commits, counts)


def render(now, total_commits, counts):
    total_lines = sum(counts.values())
    rows = counts.most_common()
    # Keep these skill languages visible even when the week has no changes.
    rows.extend((language, 0) for language in ("Rust", "C#") if not counts.get(language))
    height = 106 + max(1, len(rows)) * 30
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="560" height="{height}" viewBox="0 0 560 {height}" role="img">',
        '<title>Weekly GitHub coding activity by changed lines</title>',
        f'<rect width="560" height="{height}" rx="12" fill="#0d1117"/>',
        '<g font-family="system-ui, sans-serif">',
        '<text x="20" y="30" font-size="18" font-weight="700" fill="#00ff91">Weekly coding activity</text>',
        f'<text x="20" y="52" font-size="12" fill="#c9d1d9">{total_commits} public commits · {total_lines:,} changed lines · last 7 days</text>',
        f'<text x="20" y="69" font-size="10" fill="#8b949e">Updated {now:%Y-%m-%d} UTC · additions + deletions</text>',
    ]
    for i, (language, count) in enumerate(rows):
        y = 82 + 30 * i
        percent = 100 * count / total_lines if total_lines else 0
        width = max(2, round(220 * percent / 100)) if count else 0
        parts.extend([
            f'<text x="20" y="{y + 14}" font-size="12" fill="#c9d1d9">{html.escape(language)}</text>',
            f'<rect x="160" y="{y}" width="220" height="17" rx="5" fill="#212936"/>',
            f'<rect x="160" y="{y}" width="{width}" height="17" rx="5" fill="#00f0ff"/>',
            f'<text x="392" y="{y + 13}" font-size="11" fill="#c9d1d9">{count:,} · {percent:.1f}%</text>',
        ])
    parts.append("</g></svg>")
    (ROOT / "assets" / "weekly-activity.svg").write_text("\n".join(parts) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
