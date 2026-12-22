# engineering-portfolio

The source for my portfolio site: one page that lists my engineering projects and,
for each one, what it shows, the command a reviewer runs to try it, and what
happened when it ran.

The whole site is built from two plain files:

- [`projects.toml`](projects.toml): one entry per project
- [`site.toml`](site.toml): the name, tagline, about text, skills and links

There is no framework, no `npm install` and nothing to download. A short Python
script turns those two files into a single HTML page.

## Run it in one command

You need Python 3.11 or newer and nothing else.

```bash
git clone https://github.com/ghively/engineering-portfolio.git
cd engineering-portfolio
python3 build.py serve
```

Then open http://127.0.0.1:8000. Press Ctrl+C to stop. (On Windows, use `py`
in place of `python3`.)

## Add or update a project

Each repo gets one `[[project]]` block in `projects.toml`. Its `status` decides
how much the page shows:

| status | What the page shows |
| --- | --- |
| `planned` | Title and summary, marked "Planned" |
| `building` | Also what it will show, marked "In progress", with a placeholder for results |
| `ready` | Also the run command, what it needs, and its results, marked "Built" |
| `published` | All of that plus `git clone` lines and a link to the repo |

When a repo is made public:

1. Set its `status` to `published`.
2. Check `run`, `needs` and `results` against the repo's README.
3. Run `python3 build.py check`. It tells you, in plain words, anything that's
   missing or mistyped.

The comments at the top of `projects.toml` list every field.

## Commands

```bash
python3 build.py            # build dist/index.html
python3 build.py serve      # build, then serve it locally (--port to change 8000)
python3 build.py check      # check the data files and the built page
python3 -m unittest discover -s tests    # run the tests
```

## Privacy check

The site is meant to stay general: no employer, no location, no email or phone.
`python3 build.py check` scans both data files, this README and the built page
for anything that looks like an email address, phone number or postal address.
It reports the kind and the line, never the text itself, because CI logs on a
public repo are public. It matches patterns, so an unusual format can get past
it.

To also check for words of your own, such as a company or town name, put them in
a file called `.private-terms`, one per line. That file is git-ignored, so the
words you're guarding never end up in the repo. A term is found even if it is
split over two lines; one of four characters or fewer has to stand alone.

## Publish it

The site is a single static page in `dist/`, so it can go anywhere that serves
files. The included GitHub Pages workflow (`.github/workflows/pages.yml`) only
runs when started by hand, so pushing code never publishes by accident:

1. In the repo, go to Settings > Pages and set Source to **GitHub Actions**.
2. Go to Actions > **Publish site** > **Run workflow**.

## What's in the repo

| Path | What it is |
| --- | --- |
| `projects.toml` | The projects, one block each |
| `site.toml` | Name, tagline, about, skills, links |
| `build.py` | Checks the data and builds the page; also serves it locally |
| `assets/style.css` | Layout and the light and dark themes |
| `assets/theme.js` | The theme switch (auto, light, dark), about 30 lines |
| `tests/` | Data rules, privacy scan, rendering, heading order, links |
| `.github/workflows/` | CI on every push; Pages publishing on demand |

## What "finished" means

- [x] A copy of the repo runs with one command and nothing to install beyond Python
- [x] Every project on the page comes from one entry in one data file
- [x] Projects still being built show a clear "In progress" placeholder, not empty boxes
- [x] Repo links appear only once a project is published, so nothing points at a missing repo
- [x] The data is checked before every build: missing fields, typos, bad statuses, duplicates
- [x] A privacy check looks for contact details and your own private words before they ship
- [x] The page is a single file with no outside requests: no fonts, trackers or scripts from elsewhere
- [x] Light and dark themes, following the system or a switch, with text contrast at WCAG AA or better
- [x] Works with a keyboard: skip link, visible focus, headings in order, labelled sections
- [x] Readable with JavaScript off (the theme switch is the only script, and it's optional)
- [x] Tests and the check run in CI on every push
- [x] Publishing is a deliberate, manual step
- [x] Every project on the page is published, with a working repo link

## License

MIT
