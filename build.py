"""Build the portfolio site from site.toml and projects.toml.

    python3 build.py           build dist/index.html
    python3 build.py serve     build, then serve it at http://127.0.0.1:8000
    python3 build.py check     check the data files and the built page

Python 3.11 or newer, standard library only.
"""

from __future__ import annotations

import argparse
import functools
import html
import http.server
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SITE_FILE = ROOT / "site.toml"
PROJECTS_FILE = ROOT / "projects.toml"
ASSETS = ROOT / "assets"
DIST = ROOT / "dist"
PRIVATE_TERMS_FILE = ROOT / ".private-terms"

STATUSES = ("planned", "building", "ready", "published")
STATUS_LABELS = {
    "planned": "Planned",
    "building": "In progress",
    "ready": "Built",
    "published": "Published",
}

# Fields each status needs. A later status needs everything an earlier one does.
REQUIRED = {
    "planned": ("repo", "title", "summary", "status", "order"),
    "building": ("shows",),
    "ready": ("run", "needs", "results"),
    "published": (),
}
OPTIONAL = ("featured", "tags")
LIST_FIELDS = ("shows", "results", "tags")
REPO_NAME = re.compile(r"^[A-Za-z0-9._-]+$")


# ---------------------------------------------------------------- loading


def load(site_path: Path = SITE_FILE, projects_path: Path = PROJECTS_FILE):
    with open(site_path, "rb") as f:
        site = tomllib.load(f)
    with open(projects_path, "rb") as f:
        projects = tomllib.load(f).get("project", [])
    return site, projects


def required_fields(status: str) -> tuple[str, ...]:
    fields: list[str] = []
    for s in STATUSES:
        fields.extend(REQUIRED[s])
        if s == status:
            break
    return tuple(fields)


def sorted_projects(projects: list[dict]) -> list[dict]:
    return sorted(projects, key=lambda p: (p.get("order", 999), p.get("title", "")))


# ---------------------------------------------------------------- checking


def validate(site: dict, projects: list[dict]) -> list[str]:
    """Return a list of problems, in plain words. Empty means all good."""
    problems: list[str] = []

    for key in ("github_user", "display_name", "tagline", "about"):
        if not isinstance(site.get(key), str) or not site[key].strip():
            problems.append(f"site.toml: '{key}' is missing or empty")
    skills = site.get("skills", {})
    if not isinstance(skills, dict) or not all(
        isinstance(v, list) and all(isinstance(i, str) for i in v) for v in skills.values()
    ):
        problems.append("site.toml: [skills] must map a group name to a list of words")
    for name, url in site.get("links", {}).items():
        if url and not str(url).startswith("https://"):
            problems.append(f"site.toml: link '{name}' must start with https://")

    if not projects:
        problems.append("projects.toml: no [[project]] entries")
    seen_repos: set[str] = set()
    featured = 0
    for i, p in enumerate(projects, start=1):
        where = f"projects.toml: project {i} ({p.get('repo', 'no repo')})"
        status = p.get("status")
        if status not in STATUSES:
            problems.append(f"{where}: status must be one of {', '.join(STATUSES)}")
            continue
        for field in required_fields(status):
            value = p.get(field)
            if value is None or value == "" or value == []:
                problems.append(f"{where}: '{field}' is needed once status is '{status}'")
        allowed = set(required_fields("published")) | set(OPTIONAL)
        for field in p:
            if field not in allowed:
                problems.append(f"{where}: unknown field '{field}' (typo?)")
        for field in LIST_FIELDS:
            if field in p and not (
                isinstance(p[field], list) and all(isinstance(x, str) and x.strip() for x in p[field])
            ):
                problems.append(f"{where}: '{field}' must be a list of non-empty strings")
        if "order" in p and not isinstance(p["order"], int):
            problems.append(f"{where}: 'order' must be a whole number")
        repo = p.get("repo", "")
        if repo and not REPO_NAME.match(repo):
            problems.append(f"{where}: repo name '{repo}' has characters GitHub won't accept")
        if repo in seen_repos:
            problems.append(f"{where}: repo '{repo}' is listed twice")
        seen_repos.add(repo)
        if p.get("featured") is True:
            featured += 1
    if featured > 1:
        problems.append("projects.toml: more than one project is featured; pick one")
    return problems


EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")
PHONE = re.compile(r"(\+\d{1,3}[\s.-]?)?\(?\b\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b")
STREET = re.compile(
    r"\b\d{1,5}\s+(\w+\s){1,3}(Street|St|Avenue|Ave|Road|Rd|Lane|Ln|Drive|Dr|Court|Ct|Boulevard|Blvd)\b\.?",
    re.IGNORECASE,
)


def load_private_terms(path: Path = PRIVATE_TERMS_FILE) -> list[str]:
    """Words that must never appear on the site, one per line. The file is git-ignored."""
    if not path.exists():
        return []
    terms = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            terms.append(line)
    return terms


def privacy_scan(named_texts: dict[str, str], private_terms: list[str]) -> list[str]:
    """Look for contact details and private words. Returns findings without echoing private terms."""
    findings: list[str] = []
    for name, text in named_texts.items():
        for label, pattern in (("an email address", EMAIL), ("a phone number", PHONE), ("a street address", STREET)):
            for m in pattern.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                findings.append(f"{name}:{line}: looks like {label}: {m.group(0)!r}")
        lowered = text.lower()
        for n, term in enumerate(private_terms, start=1):
            if term.lower() in lowered:
                line = text.count("\n", 0, lowered.index(term.lower())) + 1
                findings.append(f"{name}:{line}: contains private term #{n} from .private-terms")
    return findings


# ---------------------------------------------------------------- rendering


def e(text) -> str:
    return html.escape(str(text), quote=True)


def repo_url(site: dict, project: dict) -> str:
    return f"https://github.com/{site['github_user']}/{project['repo']}"


def render_list(items: list[str], cls: str = "") -> str:
    attr = f' class="{cls}"' if cls else ""
    return f"<ul{attr}>" + "".join(f"<li>{e(i)}</li>" for i in items) + "</ul>"


def render_project(site: dict, p: dict, featured: bool = False) -> str:
    status = p["status"]
    pid = e(p["repo"])
    heading_tag = "h2" if featured else "h3"
    sub = "h3" if featured else "h4"
    parts = [
        f'<article class="project{" featured" if featured else ""} status-{status}" id="{pid}" '
        f'aria-labelledby="{pid}-title">',
        '<header class="project-head">',
        f'<{heading_tag} id="{pid}-title">{e(p["title"])}</{heading_tag}>',
        f'<span class="badge badge-{status}">{e(STATUS_LABELS[status])}</span>',
        "</header>",
        f'<p class="summary">{e(p["summary"])}</p>',
    ]
    if p.get("shows"):
        parts.append(f"<{sub}>What it shows</{sub}>" + render_list(p["shows"]))
    if status in ("ready", "published"):
        clone = ""
        if status == "published":
            clone = f"git clone {repo_url(site, p)}.git\ncd {p['repo']}\n"
        parts.append(f"<{sub}>Run it</{sub}>")
        parts.append(f'<pre class="run"><code>{e(clone + p["run"])}</code></pre>')
        parts.append(f'<p class="needs"><strong>Needs:</strong> {e(p["needs"])}</p>')
        parts.append(f"<{sub}>Results</{sub}>" + render_list(p["results"]))
    else:
        parts.append(
            '<p class="placeholder">How to run it and its results will appear here when the repo lands.</p>'
        )
    if p.get("tags"):
        parts.append(
            '<ul class="tags" aria-label="Technologies">'
            + "".join(f"<li>{e(t)}</li>" for t in p["tags"])
            + "</ul>"
        )
    if status == "published":
        parts.append(
            f'<p class="repo-link"><a href="{e(repo_url(site, p))}">'
            f'View the code<span class="visually-hidden"> for {e(p["title"])}</span> on GitHub</a></p>'
        )
    parts.append("</article>")
    return "\n".join(parts)


def render(site: dict, projects: list[dict], css: str, js: str) -> str:
    ordered = sorted_projects(projects)
    featured = next((p for p in ordered if p.get("featured") is True), None)
    rest = [p for p in ordered if p is not featured]

    about = "".join(
        f"<p>{e(' '.join(par.split()))}</p>" for par in re.split(r"\n\s*\n", site["about"].strip()) if par.strip()
    )
    skills = "".join(
        f'<div class="skill-group"><h3>{e(group)}</h3>{render_list(items, "tags")}</div>'
        for group, items in site.get("skills", {}).items()
    )
    links = "".join(
        f'<li><a href="{e(url)}">{e(name.capitalize() if name.islower() else name)}</a></li>'
        for name, url in site.get("links", {}).items()
        if url
    )
    counts = {s: sum(1 for p in projects if p["status"] == s) for s in STATUSES}
    count_line = f"{len(projects)} projects: " + ", ".join(
        f"{counts[s]} {STATUS_LABELS[s].lower()}" for s in reversed(STATUSES) if counts[s]
    )

    featured_html = ""
    if featured:
        featured_html = (
            '<section class="featured-section" aria-label="Featured project">'
            + render_project(site, featured, featured=True)
            + "</section>"
        )
    cards = "\n".join(render_project(site, p) for p in rest)
    title = f"{site['display_name']} · Engineering portfolio"

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(site['tagline'])}">
<meta name="color-scheme" content="light dark">
<script>{js}</script>
<style>{css}</style>
</head>
<body>
<a class="skip-link" href="#main">Skip to projects</a>
<header class="site-header">
  <div class="wrap header-row">
    <div>
      <p class="name">{e(site['display_name'])}</p>
      <p class="tagline">{e(site['tagline'])}</p>
    </div>
    <nav aria-label="Sections">
      <ul>
        <li><a href="#projects">Projects</a></li>
        <li><a href="#about">About</a></li>
        <li><a href="#skills">Skills</a></li>
        {links}
      </ul>
    </nav>
    <button type="button" class="theme-toggle" id="theme-toggle" hidden>Theme: auto</button>
  </div>
</header>
<main id="main" class="wrap">
  <h1 class="visually-hidden">{e(title)}</h1>
  {featured_html}
  <section id="projects" aria-labelledby="projects-title">
    <h2 id="projects-title">Projects</h2>
    <p class="muted">{e(count_line)}. The commands shown need no accounts or keys.</p>
    <div class="grid">
{cards}
    </div>
  </section>
  <section id="about" aria-labelledby="about-title">
    <h2 id="about-title">About</h2>
    {about}
  </section>
  <section id="skills" aria-labelledby="skills-title">
    <h2 id="skills-title">Skills</h2>
    <div class="skills">{skills}</div>
  </section>
</main>
<footer class="site-footer">
  <div class="wrap">
    <p>This page is built from one data file. Demo data is made up; the encyclopedia holds research on real, published projects.</p>
  </div>
</footer>
</body>
</html>
"""


def build(out_dir: Path = DIST, site_path: Path = SITE_FILE, projects_path: Path = PROJECTS_FILE) -> Path:
    site, projects = load(site_path, projects_path)
    problems = validate(site, projects)
    if problems:
        raise SystemExit("Can't build until these are fixed:\n  " + "\n  ".join(problems))
    css = (ASSETS / "style.css").read_text(encoding="utf-8")
    js = (ASSETS / "theme.js").read_text(encoding="utf-8")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "index.html"
    out.write_text(render(site, projects, css, js), encoding="utf-8")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    return out


# ---------------------------------------------------------------- commands


def cmd_build(args) -> int:
    out = build()
    print(f"Built {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KB)")
    return 0


def cmd_check(args) -> int:
    site, projects = load()
    problems = validate(site, projects)
    texts = {
        "site.toml": SITE_FILE.read_text(encoding="utf-8"),
        "projects.toml": PROJECTS_FILE.read_text(encoding="utf-8"),
    }
    readme = ROOT / "README.md"
    if readme.exists():
        texts["README.md"] = readme.read_text(encoding="utf-8")
    if not problems:
        out = build()
        texts["dist/index.html"] = out.read_text(encoding="utf-8")
    terms = load_private_terms()
    problems += privacy_scan(texts, terms)
    note = f" and {len(terms)} private terms" if terms else " (add a .private-terms file to also check your own words)"
    if problems:
        print(f"{len(problems)} problem(s):")
        for p in problems:
            print(f"  - {p}")
        return 1
    counts = {s: sum(1 for p in projects if p["status"] == s) for s in STATUSES}
    print(
        f"OK: {len(projects)} projects ("
        + ", ".join(f"{counts[s]} {s}" for s in STATUSES if counts[s])
        + f"), no contact details found{note}."
    )
    return 0


def cmd_serve(args) -> int:
    build()
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(DIST))
    with http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler) as httpd:
        print(f"Serving the site at http://127.0.0.1:{args.port}/  (Ctrl+C to stop)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the portfolio site.")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("build", help="build dist/index.html (the default)")
    sub.add_parser("check", help="check the data files and the built page")
    serve = sub.add_parser("serve", help="build, then serve the site locally")
    serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    command = {"check": cmd_check, "serve": cmd_serve}.get(args.command, cmd_build)
    return command(args)


if __name__ == "__main__":
    sys.exit(main())
