import copy
import re
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build  # noqa: E402

SITE = {
    "github_user": "someone",
    "display_name": "someone",
    "tagline": "Builds things.",
    "about": "First paragraph.\n\nSecond paragraph.",
    "skills": {"Group": ["One", "Two"]},
    "links": {"github": "https://github.com/someone"},
}
READY = {
    "repo": "ready-repo",
    "title": "Ready <one>",
    "summary": "Does a thing.",
    "status": "ready",
    "order": 2,
    "shows": ["It shows"],
    "run": "python3 -m thing demo",
    "needs": "Python",
    "results": ["It worked"],
}


class Headings(HTMLParser):
    def __init__(self):
        super().__init__()
        self.levels = []
        self.ids = []
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if re.fullmatch(r"h[1-6]", tag):
            self.levels.append(int(tag[1]))
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "a" and "href" in attrs:
            self.hrefs.append(attrs["href"])


def render(projects):
    return build.render(SITE, projects, css="", js="")


class ValidateTests(unittest.TestCase):
    def test_real_data_is_valid(self):
        site, projects = build.load()
        self.assertEqual(build.validate(site, projects), [])

    def test_needs_grow_with_status(self):
        p = {k: READY[k] for k in ("repo", "title", "summary", "order")}
        p["status"] = "planned"
        self.assertEqual(build.validate(SITE, [p]), [])
        p["status"] = "building"
        self.assertIn("'shows'", " ".join(build.validate(SITE, [p])))
        p["status"] = "ready"
        p["shows"] = ["x"]
        problems = " ".join(build.validate(SITE, [p]))
        for field in ("run", "needs", "results"):
            self.assertIn(f"'{field}'", problems)

    def test_catches_typos_bad_status_and_duplicates(self):
        typo = dict(READY, reslts=["x"])
        bad = dict(READY, repo="other", status="done")
        problems = " ".join(build.validate(SITE, [typo, bad, dict(READY)]))
        self.assertIn("unknown field 'reslts'", problems)
        self.assertIn("status must be one of", problems)
        self.assertIn("listed twice", problems)

    def test_only_one_featured(self):
        a = dict(READY, featured=True)
        b = dict(READY, repo="b", featured=True)
        self.assertIn("more than one project is featured", " ".join(build.validate(SITE, [a, b])))

    def test_links_must_be_https(self):
        site = copy.deepcopy(SITE)
        site["links"]["github"] = "http://example.com"
        self.assertIn("https://", " ".join(build.validate(site, [READY])))


class PrivacyTests(unittest.TestCase):
    def test_finds_contact_details(self):
        text = "write to a.person@example.com\ncall 555-555-0100\nvisit 12 Oak Street"
        found = " ".join(build.privacy_scan({"x": text}, []))
        self.assertIn("email address", found)
        self.assertIn("phone number", found)
        self.assertIn("street address", found)

    def test_dates_and_versions_are_not_phone_numbers(self):
        self.assertEqual(build.privacy_scan({"x": "as of 2026-11-30, Python 3.11, 10.20.1.51"}, []), [])

    def test_private_terms_are_found_but_not_repeated(self):
        found = build.privacy_scan({"x": "worked at Acme Corp"}, ["acme corp"])
        self.assertEqual(len(found), 1)
        self.assertNotIn("acme", found[0].lower())

    def test_real_site_has_no_contact_details(self):
        site, projects = build.load()
        page = render(projects)
        texts = {
            "site.toml": build.SITE_FILE.read_text(encoding="utf-8"),
            "projects.toml": build.PROJECTS_FILE.read_text(encoding="utf-8"),
            "page": page,
        }
        self.assertEqual(build.privacy_scan(texts, []), [])


class RenderTests(unittest.TestCase):
    def test_escapes_text(self):
        page = render([READY])
        self.assertIn("Ready &lt;one&gt;", page)
        self.assertNotIn("Ready <one>", page)

    def test_repo_link_only_once_published(self):
        self.assertNotIn("github.com/someone/ready-repo", render([READY]))
        page = render([dict(READY, status="published")])
        self.assertIn('href="https://github.com/someone/ready-repo"', page)
        self.assertIn("git clone https://github.com/someone/ready-repo.git", page)

    def test_in_progress_projects_show_a_placeholder(self):
        p = {k: READY[k] for k in ("repo", "title", "summary", "order", "shows")}
        page = render([dict(p, status="building")])
        self.assertIn("In progress", page)
        self.assertIn("will appear here when the repo lands", page)
        self.assertNotIn("Results", page)

    def test_order_and_featured(self):
        first = dict(READY, repo="first", title="First", order=1)
        second = dict(READY, repo="second", title="Second", order=2, featured=True)
        page = render([second, first])
        self.assertIn('class="project featured', page)
        self.assertLess(page.index('id="second"'), page.index('id="first"'))

    def test_headings_never_skip_a_level_and_anchors_resolve(self):
        site, projects = build.load()
        parser = Headings()
        parser.feed(render(projects))
        levels = parser.levels
        self.assertEqual(levels[0], 1)
        for prev, cur in zip(levels, levels[1:]):
            self.assertLessEqual(cur, prev + 1, f"heading jumps from h{prev} to h{cur}")
        self.assertEqual(len(parser.ids), len(set(parser.ids)), "duplicate ids")
        for href in parser.hrefs:
            if href.startswith("#"):
                self.assertIn(href[1:], parser.ids)

    def test_build_writes_a_self_contained_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = build.build(Path(tmp))
            page = out.read_text(encoding="utf-8")
        self.assertIn("<style>", page)
        self.assertNotRegex(page, r'<(link|script)[^>]+(href|src)=', "page loads nothing from elsewhere")

    def test_check_command_passes(self):
        self.assertEqual(build.main(["check"]), 0)


if __name__ == "__main__":
    unittest.main()
