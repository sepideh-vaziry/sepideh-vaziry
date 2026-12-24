"""Publish aggregate GitHub language byte percentages without exposing repository details."""
from collections import Counter
import hashlib
from html import escape
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

API = "https://api.github.com"
PROFILE = "sepideh-vaziry/sepideh-vaziry"
OWNER = PROFILE.split("/")[0]
HEADING = "### 📊 GitHub Language Statistics"
LEGACY_DOMAIN = "https://github-readme-stats-eight-theta.vercel.app/api/top-langs/"
NEW_PICTURE = """<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/languages-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/languages-light.svg" />
    <img src="./assets/languages-light.svg" alt="Most used languages across public and private GitHub repositories, by code bytes" />
  </picture>
</p>"""
COLORS = {
    "Java": "#b07219", "Kotlin": "#A97BFF", "Python": "#3572A5",
    "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "HTML": "#e34c26",
    "CSS": "#563d7c", "Shell": "#89e051", "PLpgSQL": "#336790",
    "Dockerfile": "#384d54", "Go": "#00ADD8", "Rust": "#dea584",
    "C": "#555555", "C++": "#f34b7d", "C#": "#178600",
    "Jupyter Notebook": "#DA5B0B", "Ruby": "#701516", "Other": "#8b949e",
}
FALLBACK_COLORS = ("#2ea043", "#db6d28", "#a371f7", "#58a6ff", "#d29922", "#f778ba")


class StatsError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def api_get(path, token):
    request = Request(API + path, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + token,
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "profile-language-statistics",
    })
    try:
        with build_opener(NoRedirect()).open(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as exc:
        # Never log the request URL, response body, token, or private repository names.
        raise StatsError(f"GitHub API returned HTTP {exc.code}. Check token permissions or rate limits.") from None
    except (URLError, TimeoutError, ValueError):
        raise StatsError("Could not read the GitHub API response.") from None


def collect(get):
    if get("/user").get("login", "").lower() != OWNER:
        raise StatsError("The token must belong to the profile owner.")
    totals = Counter()
    seen = set()
    private_seen = False
    page = 1
    while True:
        params = urlencode({"affiliation": "owner", "visibility": "all",
                            "per_page": 100, "page": page, "sort": "full_name"})
        repos = get("/user/repos?" + params)
        if not isinstance(repos, list):
            raise StatsError("Unexpected repository list response.")
        for repo in repos:
            if repo["owner"]["login"].lower() != OWNER or repo["fork"]:
                continue
            if repo["id"] in seen or repo["full_name"].lower() == PROFILE:
                continue
            seen.add(repo["id"])
            private_seen |= repo["private"]
            path = "/repos/" + quote(repo["owner"]["login"], safe="") + "/" + quote(repo["name"], safe="") + "/languages"
            languages = get(path)
            if not isinstance(languages, dict) or any(
                not isinstance(name, str) or type(size) is not int or size < 0
                for name, size in languages.items()
            ):
                raise StatsError("Unexpected language statistics response.")
            totals.update(languages)
        if len(repos) < 100:
            break
        page += 1
    if not private_seen:
        raise StatsError("No owned, non-fork private repository was accessible; configure the token for all repositories.")
    if not sum(totals.values()):
        raise StatsError("No language bytes were found. Existing statistics were preserved.")
    return +totals


def color(name):
    if name in COLORS:
        return COLORS[name]
    return FALLBACK_COLORS[hashlib.sha256(name.encode()).digest()[0] % len(FALLBACK_COLORS)]


def rows_for(totals):
    rows = sorted(totals.items(), key=lambda row: (-row[1], row[0]))
    if len(rows) > 8:
        rows = rows[:8] + [("Other", sum(n for _, n in rows[8:]))]
    return rows


def render(totals, dark=False):
    rows = rows_for(totals)
    total = sum(totals.values())
    width = 460
    height = 94 + 25 * len(rows)
    bg, border, fg, muted = ("#0d1117", "#30363d", "#e6edf3", "#9da7b3") if dark else (
        "#ffffff", "#d0d7de", "#24292f", "#57606a")
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title description">',
        '<title id="title">Most used languages</title>',
        '<desc id="description">Aggregate language percentages by code bytes in owned public and private non-fork repositories.</desc>',
        f'<rect x="0.5" y="0.5" width="{width-1}" height="{height-1}" rx="9" fill="{bg}" stroke="{border}"/>',
        f'<g font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" fill="{fg}">',
        '<text x="20" y="29" font-size="17" font-weight="600">Most used languages</text>',
        f'<text x="20" y="49" font-size="12" fill="{muted}">Public &amp; private repositories · by code bytes</text>',
        '<defs><clipPath id="bar"><rect x="20" y="60" width="420" height="10" rx="5"/></clipPath></defs>',
        '<g clip-path="url(#bar)">',
    ]
    used = 0
    for name, count in rows:
        start = 20 + 420 * used / total
        used += count
        end = 20 + 420 * used / total
        out.append(f'<rect x="{start:.4f}" y="60" width="{end-start:.4f}" height="10" fill="{color(name)}"/>')
    out.append('</g>')
    for i, (name, count) in enumerate(rows):
        y = 93 + 25 * i
        percent = count * 100 / total
        label = "<0.1%" if percent < 0.05 else f"{percent:.1f}%"
        out.extend([
            f'<circle cx="26" cy="{y-4}" r="5" fill="{color(name)}"/>',
            f'<text x="39" y="{y}" font-size="13">{escape(name)}</text>',
            f'<text x="440" y="{y}" text-anchor="end" font-size="13" fill="{muted}">{escape(label)}</text>',
        ])
    out += ['</g>', '</svg>']
    return "\n".join(out) + "\n"


def migrate_readme(readme):
    # Change just the existing statistics block after the first successful collection.
    before, found, tail = readme.partition(HEADING + "\n")
    if not found:
        raise StatsError("Cannot locate the language statistics section.")
    body, next_heading, rest = tail.partition("\n### ")
    if not next_heading:
        raise StatsError("Cannot locate the end of the language statistics section.")
    if NEW_PICTURE in body:
        return readme
    if LEGACY_DOMAIN not in body or body.strip().count("<picture>") != 1:
        raise StatsError("The existing language statistics block has changed; review README manually.")
    return before + found + "\n" + NEW_PICTURE + "\n" + next_heading + rest


def main():
    token = os.environ.get("LANGUAGE_STATS_TOKEN", "").strip()
    if not token:
        raise StatsError("Missing LANGUAGE_STATS_TOKEN Actions secret. Configure it before running.")
    root = Path(__file__).resolve().parents[2]
    totals = collect(lambda path: api_get(path, token))
    readme = root / "README.md"
    updated = migrate_readme(readme.read_text(encoding="utf-8"))
    light, dark = render(totals), render(totals, dark=True)
    assets = root / "assets"
    assets.mkdir(exist_ok=True)
    (assets / "languages-light.svg").write_text(light, encoding="utf-8")
    (assets / "languages-dark.svg").write_text(dark, encoding="utf-8")
    readme.write_text(updated, encoding="utf-8")
    print("Aggregate statistics generated for public and private repositories.")


if __name__ == "__main__":
    try:
        main()
    except StatsError as error:
        print(f"::error::{error}", file=sys.stderr)
        sys.exit(1)
