# arun-website

Generators for Arun Murugan's job-application PDFs. He applies in two
markets, Germany and India:

| Market | Documents |
| --- | --- |
| Germany | CV (English), Lebenslauf (German), cover letter / Anschreiben, cost-to-hire overview |
| India | CV (English, `--market in`) |

The CV content lives in `index.html` (English) and `de/index.html` (German).
They were Arun's website, which is no longer maintained: treat them as the CV
source, and judge changes by the PDFs, not the pages.

## Setup

Python 3.9+ and a Chromium for Playwright. The same environment covers every
generator below.

```bash
python3 -m pip install -r requirements-cv.txt
python3 -m playwright install chromium
```

The commands work the same on macOS, Linux and Windows — use `python` instead of
`python3` on Windows, and run the `python3 generate_*.py` commands directly if
you have no `make` (Windows has none by default).

> **Build the PDFs on macOS.** The pipeline runs anywhere, but on Linux the
> rendered PDF comes out with a corrupted text layer — the pages look right and
> the extracted text is garbage, which means an ATS scanner reads nothing. That
> is why there is no CI workflow for it.

## Tests

```bash
python3 -m pytest tests
```

Run on macOS, for the reason above. `tests/test_text_layer.py` renders every
document in both languages and checks that its text layer extracts cleanly,
since ATS parsers read that layer rather than the page. Don't add CSS
`letter-spacing` to the generators: it makes extractors read "ANALYST" as
"A NA LY ST", and the test fails on it.

## CV / Lebenslauf

`generate_cv.py` reads a source page and renders a two-page A4 PDF that keeps the
site's aesthetic (IBM Plex Mono, gold accents) on a white background.

| Command | Source | Output |
| --- | --- | --- |
| `make cv` | `index.html` | `Arun-Murugan-CV-print.pdf` |
| `make cv-de` | `de/index.html` | `Arun-Murugan-Lebenslauf-print.pdf` |
| `make cv-de-generic` | `de/index.html` | `Arun-Murugan-Lebenslauf-generisch.pdf` |
| `make cv-in` | `index.html` | `Arun-Murugan-CV-India.pdf` |
| `make cv-all` | both | all four |

`--generic` drops the sought-role line under the name and in the footer, for
applications outside securities operations.

### Germany and India

Both markets share one source: `index.html` feeds the English CV for Germany
and, with `--market in`, the CV for India. Edit experience, skills and
education once and both pick it up.

`--market in` (English only) swaps out what is written for a German employer:

- no photo
- an "Immediate joiner" tag instead of the Chancenkarte tag
- the profile's closing sentence about German residence and work authorization
  becomes one about international experience in Germany and relocating
  anywhere in India
- "Professional experience" instead of "Performance history"
- address "India", the +91 phone, and an "Immediate joiner" footer

All of it lives in the `INDIA` table in `generate_cv.py`. If the site's profile
wording changes so that the German-residence sentence would still show up, the
build stops with an error instead of printing it.

No generated document (CV, cover letter, work authorization) prints the
website. The CV content lives in the HTML pages — edit `index.html` / `de/index.html` and
re-run the build. Nothing is duplicated in the Python.

### Tailored CV for one job ad

Put the overrides in a JSON file and pass it with `--spec`. The PDF is written
next to the spec unless `--output` is given; everything the spec leaves out
comes from the source page:

```bash
python3 generate_cv.py --spec applications/<company>/cv.json
```

| Key | Meaning |
| --- | --- |
| `role` | Title line under the name and in the footer. |
| `description` | Professional profile. |
| `tags` | Header tags; the first is highlighted. |
| `address` | Address shown in the contact line. |
| `skills` | `core` and/or `tools`: lists of `[name, level]`, level one of `Expert`, `Advanced`, `Proficient`, `Familiar`. |
| `bullets` | Role title as on the CV (e.g. `PROCESS ASSOCIATE`) → replacement bullets. |
| `footer` | Footer lines under the name. |

As with the letter, every claim must trace to a fact on the CV, and the script
fails if the PDF runs past two pages.

## Cover letter / Anschreiben

`generate_cover_letter.py` renders a one-page A4 letter in the same visual
language as the CV, but it is a standalone document: the text lives in the
script's `LOCALE` table and nothing is read from the site.

| Command | Output |
| --- | --- |
| `make letter` | `Arun-Murugan-Cover-Letter.pdf` |
| `make letter-de` | `Arun-Murugan-Anschreiben.pdf` |
| `make letter-all` | both |

The default is a speculative application (Initiativbewerbung). For a named
vacancy, pass the details:

```bash
python3 generate_cover_letter.py --lang de \
    --company 'Muster GmbH' \
    --recipient 'Musterstr. 1|50667 Köln' \
    --role 'Sachbearbeiter Back-Office' \
    --name 'Frau Schmidt'
```

- `--recipient` takes `|`-separated address lines.
- `--role` replaces the generic subject line; `--ref` appends the job reference.
- `--name` replaces the generic salutation. In German, give the honorific
  (`Frau Schmidt`, `Herr Müller`) — the adjective ending follows from it.
- `--photo` adds the portrait to the header. Off by default: in a German
  Bewerbung the photo belongs on the Lebenslauf (or a Deckblatt), not on the
  Anschreiben.
- `--date` overrides the date, `--output` the file path.

### Tailored letter for one job ad

Put the application's details in a JSON file and pass it with `--spec`. The PDF
is written next to the spec unless `--output` is given:

```bash
python3 generate_cover_letter.py --spec applications/<company>/letter.json
```

| Key | Meaning |
| --- | --- |
| `company`, `recipient`, `role`, `ref`, `name`, `lang` | Same as the flags above; `recipient` is a list of lines. Flags override them. |
| `hook` | Opening paragraph written for this employer. Replaces the generic opening. |
| `match` | Up to 4 `["requirement from the ad", "evidence from the CV"]` pairs, shown as a table. |
| `why` | Optional one-line reason for this employer. |
| `cost`, `close`, `enclosures` | Replace the fixed hiring-cost paragraph, closing paragraph and enclosures line, e.g. for an agency (ANÜ) assignment the defaults don't describe. |
| `footer` | List of footer lines, replacing the default. |
| `address` | Address shown in the header contact line, replacing the default country. |

Every claim in `hook`, `match` and `why` must trace to a fact on the CV. The
script fails if the letter runs past one page, so trim the spec rather than
the layout. `tests/fixtures/letter-example.json` is a complete example.

## Cost-to-hire overview (work authorization)

`generate_work_authorization.py` renders a one-page A4 enclosure — sent
alongside the CV and cover letter — that answers the question employers
actually ask about a non-EU candidate: what does this cost me?

It opens with a myth-versus-fact block addressing the four assumptions that
most often end an application:

- **"I would have to pay you €48,000."** That figure is the minimum salary for
  the EU Blue Card (§18b Abs. 2 AufenthG), a route Arun is not applying for.
- **"I would have to sponsor your visa."** Germany has no employer sponsorship
  system and no sponsorship fee — the point most often confused with UK sponsor
  licences and the US H-1B.
- **"There would be a lot of paperwork."** One standard form, the EzB.
- **"You could not start until it is approved."** He can start with a
  two-week full-time trial; with the BA's pre-approval (Vorabzustimmung) the
  Ausländeramt can grant full-time work at the first appointment. The weekly
  hour cap is deliberately not mentioned, so it does not read as a risk.

It then explains the conversion path to unrestricted full-time work — which a
concrete job offer is enough to start, no signed contract required yet — and
the two-week Probebeschäftigung.

| Command | Output |
| --- | --- |
| `make authorization` | `Arun-Murugan-Work-Authorization.pdf` |
| `make authorization-de` | `Arun-Murugan-Arbeitserlaubnis.pdf` |
| `make authorization-all` | both |

Like the cover letter, the text lives in the script's `LOCALE` table.
`--output` overrides the file path.

Both languages are tuned to fit a single A4 page. German runs roughly 15 mm
longer than English at the same copy length, so it is the binding constraint —
after editing `LOCALE`, re-check that the German still fits before committing.

The overview names and links the **Erklärung zum Beschäftigungsverhältnis
(EzB)** — the standard Bundesagentur für Arbeit form used for every non-EU
hire in Germany, and the actual document an employer files to give proof of
a "concrete job offer" (§18 Abs. 2 AufenthG) without needing a signed
contract yet. A blank copy is checked into the repo as
`Erklaerung-zum-Beschaeftigungsverhaeltnis-EzB.pdf` and listed as a
cover-letter enclosure.
It is the official form as published at arbeitsagentur.de (version EzB
02/2024 at the time it was added) — re-download it from the source link in
the overview's Sources section if a newer version is needed.

## Job feed

`jobsearch/` searches for finance-operations roles around one city and writes
an Obsidian note, `Job feed - <city>.md`, to the folder set as `output_dir` in
`jobsearch/config.json`. Rerun it any time: postings found by earlier runs stay
in the note but lose their **new** mark.

```bash
make jobs                          # Baesweiler, radius from the config (100 km)
make jobs CITY=Köln RADIUS=30
python3 -m jobsearch run --city Düsseldorf --sources ba,englishjobs
```

Without `make` (Windows), run the `python3 -m jobsearch ...` form; use `python`
on Windows. The web-search source needs a [Serper](https://serper.dev) key in
the environment and is skipped without one:

```bash
export SERPER_API_KEY=...          # macOS, Linux
$env:SERPER_API_KEY = "..."        # Windows PowerShell
```

| Source | What it searches |
| --- | --- |
| `ba` | Bundesagentur für Arbeit job board, by keyword, city and radius |
| `personio` | Job feeds of the companies in the config's `watchlist` |
| `englishjobs` | englishjobs.de city pages and NRW category pages |
| `serper` | Google results for ads on Personio, Join, Greenhouse and similar boards |

Each ad is checked with keyword rules on its full text where available: German
required (with level), optional, not mentioned, likely (ad written in German),
or unclear; temp agency work (Zeitarbeit), which the Chancenkarte likely rules
out; a workplace abroad; seniority; and fit with Arun's profile. The note sorts
ads into a shortlist, a check-by-hand list and a German-required list. The
rules miss things, so read every ad before applying.

Cities, radius, search terms, watchlist and profile keywords are all in
`jobsearch/config.json`; a city without an entry there uses the defaults.
Seen postings, fetched ad text and town coordinates are kept in
`~/.arun-jobsearch/` (`state_dir`); delete it to start over.

### Company finder

```bash
make discover CITY=Baesweiler
python3 -m jobsearch watch voltfang    # add a company to the job feed's watchlist
```

`discover` needs `SERPER_API_KEY`. It writes `Company finder - <city>.md` next
to the job feed, with two lists:

- Companies near the city with a Personio job board, found through Google.
  Each one's job feed is read and counted: ads at nearby offices, ads in
  English, ads that fit Arun's profile, and of those, ads where German is
  optional or not mentioned.
- Leads to read by hand, from the searches under `discover.lead_queries` in
  the config (Dutch- or Indian-owned firms, English as a working language, tax
  advisers with international clients). Job boards and social networks are
  dropped, but expect noise.

`watch <slug>` adds a company to `watchlist` in `jobsearch/config.json`, so the
next `make jobs` reads its feed. One run uses about 17 Serper searches per
place in `serper_places`; a rerun on the same day reuses them.

## Desktop launcher

`make desktop-build`, `desktop-icons`, `desktop-install`, `desktop-quit` build a
macOS `.app` that opens the site locally. See `docs/desktop-launcher.md`.
