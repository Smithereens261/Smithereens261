"""Fills the poster templates (desktop and mobile) with live GitHub data and writes the SVGs.

Run by .github/workflows/poster.yml every day. Locally: python scripts/generate_poster.py --sample
"""
import datetime as dt
import html
import json
import os
import sys
import base64
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POSTERS = [
    (ROOT / "assets" / "poster.template.svg", ROOT / "assets" / "poster.svg"),
    (ROOT / "assets" / "poster-mobile.template.svg", ROOT / "assets" / "poster-mobile.svg"),
]
LOGIN = os.environ.get("GITHUB_USER") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "Smithereens261"
HEADER_GIF = ROOT / "assets" / "header.gif"
MAX_GIF_BYTES = 5 * 1024 * 1024
PALETTE = ["#f0731f", "#3557e6", "#efe4cf", "#6f6a60"]

QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      totalCount
      nodes { languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } } }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def fetch(token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise RuntimeError(data["errors"])
    return data["data"]["user"]


def sample():
    today = dt.date.today()
    days = [{"date": str(today - dt.timedelta(days=i)), "contributionCount": (0 if i % 9 == 6 else (i * 7) % 5)} for i in range(365)]
    days.reverse()
    weeks = [{"contributionDays": days[i:i + 7]} for i in range(0, len(days), 7)]
    langs = [("Python", 52000), ("TypeScript", 31000), ("JavaScript", 22000), ("SQL", 9000), ("CSS", 4000)]
    return {
        "repositories": {"totalCount": 7, "nodes": [{"languages": {"edges": [{"size": s, "node": {"name": n}} for n, s in langs]}}]},
        "contributionsCollection": {"contributionCalendar": {"totalContributions": sum(d["contributionCount"] for d in days), "weeks": weeks}},
    }


def streaks(weeks):
    days = [d for w in weeks for d in w["contributionDays"]]
    days.sort(key=lambda d: d["date"])
    longest = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] > 0 else 0
        longest = max(longest, run)
    current = 0
    i = len(days) - 1
    if i >= 0 and days[i]["contributionCount"] == 0:  # today not counted yet
        i -= 1
    while i >= 0 and days[i]["contributionCount"] > 0:
        current += 1
        i -= 1
    return current, longest


def languages(repos):
    totals = {}
    for repo in repos["nodes"]:
        for e in repo["languages"]["edges"]:
            totals[e["node"]["name"]] = totals.get(e["node"]["name"], 0) + e["size"]
    top = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:4]
    total = sum(v for _, v in top) or 1
    return [(name, round(100 * v / total)) for name, v in top]


def days_label(n):
    return f"{n} day" if n == 1 else f"{n} days"


def build(user):
    cal = user["contributionsCollection"]["contributionCalendar"]
    contribs = cal["totalContributions"]
    current, longest = streaks(cal["weeks"])
    langs = languages(user["repositories"])
    bar = "".join(f'<div style="flex: {p}; background: {PALETTE[i]}"></div>' for i, (_, p) in enumerate(langs)) or '<div style="flex: 1; background: #1d1d22"></div>'
    legend = "".join(
        f'<span><span style="color: {PALETTE[i]}">■</span> {html.escape(n)} {p}%</span>' for i, (n, p) in enumerate(langs)
    ) or "<span>—</span>"
    return {
        "CONTRIBS": f"{contribs:,}",
        "CONTRIBS_W": str(min(100, max(4, round(contribs / 10)))),
        "STREAK": days_label(current),
        "STREAK_W": str(round(100 * current / longest)) if longest else "0",
        "LONGEST": days_label(longest),
        "REPOS": str(user["repositories"]["totalCount"]),
        "LANG_BAR": bar,
        "LANG_LEGEND": legend,
        "UPDATED": dt.date.today().isoformat(),
    }


def header_gif():
    """Embeds assets/header.gif (any letter case, if present) in the blue ID box, with the duotone filter."""
    # Accepts header.gif with any letter case (header.GIF, Header.Gif...)
    found = next((f for f in (ROOT / "assets").iterdir() if f.name.lower() == HEADER_GIF.name), None)
    if found is None:
        return ""
    data = found.read_bytes()
    if len(data) > MAX_GIF_BYTES:
        print(f"header.gif pesa {len(data) // 1024} KB (máximo {MAX_GIF_BYTES // 1024} KB): no se incrusta")
        return ""
    b64 = base64.b64encode(data).decode()
    return (f'<img src="data:image/gif;base64,{b64}" alt="" style="position: absolute; left: 0; top: 0; '
            'width: 100%; height: 100%; object-fit: cover; filter: grayscale(1) contrast(1.35); '
            'mix-blend-mode: multiply"/>')


def placeholder():
    return {"CONTRIBS": "—", "CONTRIBS_W": "0", "STREAK": "—", "STREAK_W": "0", "LONGEST": "—", "REPOS": "—",
            "LANG_BAR": '<div style="flex: 1; background: #1d1d22"></div>', "LANG_LEGEND": "<span>—</span>", "UPDATED": "—"}


def main():
    if "--sample" in sys.argv:
        values = build(sample())
    elif "--placeholder" in sys.argv:
        values = placeholder()
    else:
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if not token:
            sys.exit("Set GH_TOKEN (the workflow passes it in).")
        values = build(fetch(token))
    values["HEADER_GIF"] = header_gif()
    for template, output in POSTERS:
        svg = template.read_text(encoding="utf-8")
        for key, val in values.items():
            svg = svg.replace("{{" + key + "}}", val)
        output.write_text(svg, encoding="utf-8")
        print(f"wrote {output.relative_to(ROOT)}", values["CONTRIBS"], values["STREAK"], values["REPOS"])


if __name__ == "__main__":
    main()
