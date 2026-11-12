#!/usr/bin/env python3
"""
Cover letter generation for arun-website.

Renders a one-page A4 cover letter (Anschreiben) in the same visual language as
the CV — IBM Plex Mono name/contact header, gold rule, uppercase section label —
but the letter is a standalone document: it is not published on the site and
reads none of its content from index.html.

The default is a speculative application (Initiativbewerbung) addressed to a
hiring team. Pass --company/--recipient/--role to target a named vacancy, or
--spec with a per-application JSON file for a letter tailored to one job ad:
an opening hook, a requirements-vs-experience table and a "why you" line.

Requirements:
    pip install -r requirements-cv.txt
    playwright install chromium

Usage:
    python generate_cover_letter.py [--lang en|de] [--spec JSON] [--company NAME]
        [--recipient LINES] [--role TITLE] [--ref REF] [--date TEXT] [--photo]
        [--output PDF]
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import html
import json
import pathlib
import re
import sys

try:
    from playwright.async_api import async_playwright
except ImportError:
    sys.exit(
        "Error: playwright not installed. Run:\n"
        "  pip install -r requirements-cv.txt\n"
        "  playwright install chromium"
    )

from generate_cv import _font_css, _photo_data_uri

REPO_ROOT = pathlib.Path(__file__).parent


def _tel_href(value: str) -> str:
    """tel: URI for a displayed number.

    The number is written the way a German reader expects to read it —
    "+49 (0)1603488387" — but the trunk zero is an alternative to the country
    code, not part of it, and dialling it would fail. Drop the parenthesised
    parts, then keep the digits.
    """
    bare = re.sub(r"\(.*?\)", "", value)
    return "tel:+" + "".join(c for c in bare if c.isdigit())


NAME = "Arun Murugan"
STREET = ""
# No city is published any more: the letters name the country only, in the
# language of the letter.
COUNTRY = {"en": "Germany", "de": "Deutschland"}
EMAIL = "arunmuruganmail@gmail.com"
PHONE = "+49 (0)1603488387"
WEBSITE = "arun-murugan.de"

# German month names — strftime("%B") is locale-dependent and would print
# English months on a machine without de_DE installed.
_DE_MONTHS = [
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
]


def _default_date(lang: str) -> str:
    today = dt.date.today()
    if lang == "de":
        return f"{today.day}. {_DE_MONTHS[today.month - 1]} {today.year}"
    return f"{today:%d %B %Y}".replace(" 0", " ")


LOCALE = {
    "en": {
        "doc_lang": "en",
        "doc_title": "Cover letter",
        "recipient_label": "To",
        "default_recipient": ["Hiring Team"],
        "subject_label": "Subject",
        "subject": "Application for an open position",
        "subject_role": "Application for the position of {role}",
        "subject_ref": " — ref. {ref}",
        "salutation_generic": "Dear Hiring Team,",
        "salutation_named": "Dear {recipient},",
        # Body order: opening (or the spec's hook), match table, why line,
        # cost, close. Every claim must trace to a fact on the CV.
        "opening": (
            "At BNP Paribas I cut the handling time of our equity reconciliation from 8 hours "
            "to 4, and manual reconciliation effort by 30% with auto-matching rules. That is the work I want to bring to a securities operations "
            "team in Germany — reconciliation, settlements or custody. In my 3.5 years there I "
            "reconciled positions on SWIFT MT 535/536/940/950, matched trades and settlements "
            "across FX, money markets, commodities and equity, and ran fee and commission "
            "reconciliation for BGC/GFI, TP ICAP, Tradition, Bloomberg, Morgan Stanley and "
            "JP Morgan."
        ),
        "match_label": "What the role asks for — and what I bring",
        "cost": (
            "Hiring me costs nothing beyond the salary. I already live in Germany on a "
            "Chancenkarte (§20a AufenthG), so there is no sponsorship, no visa procedure and "
            "no fee. A job offer is enough to start converting my permit to full-time work, "
            "and until then I can work up to 20 hours a week, plus a two-week full-time "
            "trial (details enclosed)."
        ),
        "close": [
            "I would welcome 15 minutes to talk through how I could support your team. I am "
            "free for a call or an interview at short notice, in person or by video.",
        ],
        # Empty: the close above already ends on the ask; a thank-you line after
        # it only dilutes it.
        "closing": "",
        "signoff": "Kind regards,",
        "enclosures_label": "Enclosures",
        "enclosures": "CV · Certificates · Chancenkarte · What hiring me costs you · Blank EzB form · Personal documents",
        "footer": [
            "Chancenkarte holder — eligible for full-time work, no sponsorship required",
            "Based in Germany",
        ],
    },
    "de": {
        "doc_lang": "de",
        "doc_title": "Anschreiben",
        "recipient_label": "An",
        "default_recipient": ["Personalabteilung"],
        "subject_label": "Betreff",
        "subject": "Initiativbewerbung",
        "subject_role": "Bewerbung als {role}",
        "subject_ref": " — Kennziffer {ref}",
        "salutation_generic": "Sehr geehrte Damen und Herren,",
        # Gendered adjective ending: resolved from the Frau/Herr prefix in
        # _salutation(), because "Sehr geehrte Herr Müller" is wrong German and
        # the "/r" workaround reads as a form letter.
        "salutation_named": "Sehr geehrte{ending} {recipient},",
        "match_label": "Ihre Anforderungen — meine Erfahrung",
        # German text unchanged from the original letter; only the English one
        # was rewritten, since applications now target English-language roles.
        "opening": (
            "vielen Dank für die Möglichkeit, Ihnen meine Unterlagen zu übersenden. Hiermit "
            "bewerbe ich mich um eine Position in der Wertpapierabwicklung — Reconciliation, "
            "Settlement oder Custody. In 3,5 Jahren bei BNP Paribas habe ich Cash- und "
            "Custody-Positionen über SWIFT MT 535/536/940/950 abgestimmt, Trades und "
            "Settlements über FX, Geldmarkt, Commodities und Equity gematcht und die "
            "Gebühren- und Provisionsabstimmung für BGC/GFI, TP ICAP, Tradition, Bloomberg, "
            "Morgan Stanley und JP Morgan verantwortet."
        ),
        "cost": (
            "Meine Einstellung kostet Sie nichts außer dem Gehalt. Ich lebe bereits in "
            "Deutschland und besitze bereits eine Chancenkarte (§20a AufenthG) — daher ist "
            "keine Sponsorship, kein Visumverfahren und keine Gebühr erforderlich, und ich "
            "kann sofort beginnen. Ein konkretes Arbeitsplatzangebot genügt, um die Umwandlung "
            "in eine uneingeschränkte Arbeitserlaubnis in Vollzeit anzustoßen — ein "
            "unterschriebener Arbeitsvertrag ist dafür noch nicht nötig —, und bis dahin "
            "erlaubt dasselbe Gesetz eine risikofreie zweiwöchige Probebeschäftigung in "
            "Vollzeit (Details in der Anlage)."
        ),
        "close": [
            "Ich wohne in Deutschland. Meine Arbeitssprache ist "
            "Englisch; parallel baue ich meine Deutschkenntnisse weiter aus.",
            "Meinen Lebenslauf sowie die angeforderten persönlichen Unterlagen und Zeugnisse "
            "habe ich beigefügt. Über die Einladung zu einem persönlichen Gespräch würde ich "
            "mich sehr freuen — Termine kann ich jederzeit wahrnehmen.",
        ],
        "closing": "Vielen Dank für Ihre Zeit und Ihr Interesse.",
        "signoff": "Mit freundlichen Grüßen",
        "enclosures_label": "Anlagen",
        "enclosures": "Lebenslauf · Zeugnisse · Chancenkarte · Was meine Einstellung Sie kostet · Leeres EzB-Formular · Persönliche Unterlagen",
        "footer": [
            "Chancenkarte-Inhaber — Vollzeitarbeit möglich, keine Sponsorship nötig",
            "Wohnhaft in Deutschland",
        ],
    },
}


# ---------------------------------------------------------------------------
# Styles — the CV palette and type scale, laid out as a letter (DIN 5008-ish:
# sender block, recipient block, date right, bold subject, body, signature).
# ---------------------------------------------------------------------------

# No letter-spacing anywhere: Chromium then places each glyph separately and
# PDF text extractors (and so ATS parsers) read "ANALYST" as "A NA LY ST".
# tests/test_text_layer.py guards this.
_CSS = """
@page { size: A4; margin: 18mm 20mm 15mm 20mm; }

:root {
  --gold: #6b4e00;
  --muted: #3a3a3a;
  --border: #8a8a8a;
  --text: #000;
  --rule: #000;
  --mono: 'IBM Plex Mono', 'Courier New', Courier, monospace;
}

* { margin: 0; padding: 0; box-sizing: border-box; }

body {
  font-family: 'IBM Plex Sans', 'Helvetica Neue', Arial, sans-serif;
  font-size: 10pt;
  color: var(--text);
  line-height: 1.6;
  background: #fff;
}

/* ── Header: same name/contact motif as the CV ── */
.lt-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 14pt;
  border-bottom: 2px solid var(--rule);
  padding-bottom: 9pt;
}

.lt-header-main { flex: 1; min-width: 0; }

.lt-name {
  font-family: var(--mono);
  font-size: 19pt;
  font-weight: 600;
  line-height: 1.1;
  text-transform: uppercase;
}

.lt-name-accent { color: var(--gold); }

.lt-contact {
  font-family: var(--mono);
  display: flex;
  flex-wrap: wrap;
  gap: 3pt 13pt;
  margin-top: 7pt;
  font-size: 8pt;
  color: var(--muted);
}

.lt-contact-item { white-space: nowrap; }
.lt-link { color: inherit; text-decoration: none; }

.lt-photo img {
  width: 26mm;
  height: 33mm;
  object-fit: cover;
  object-position: top;
  border: 1.5pt solid var(--rule);
  display: block;
}

/* ── Recipient + date ── */
.lt-meta {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 20pt;
  margin-top: 14pt;
}

.lt-recipient { font-size: 10pt; line-height: 1.5; }

.lt-block-label {
  font-family: var(--mono);
  font-size: 7pt;
  text-transform: uppercase;
  color: var(--gold);
  margin-bottom: 3pt;
}

.lt-date {
  font-family: var(--mono);
  font-size: 8.5pt;
  color: var(--muted);
  text-align: right;
  white-space: nowrap;
  padding-top: 11pt;
}

/* ── Subject ── */
.lt-subject {
  margin-top: 14pt;
  padding-bottom: 5pt;
  border-bottom: 1px solid var(--border);
}

.lt-subject-text {
  font-size: 10.5pt;
  font-weight: bold;
}

/* ── Body ── */
.lt-body { margin-top: 14pt; }

.lt-salutation { margin-bottom: 9pt; }

.lt-body p { margin-bottom: 9pt; text-align: justify; }

.lt-closing { margin-top: 12pt; }

/* ── Match table (--spec): job-ad requirement left, evidence right ── */
.lt-match { margin: 2pt 0 11pt; }

.lt-match-label {
  font-family: var(--mono);
  font-size: 7pt;
  text-transform: uppercase;
  color: var(--gold);
  margin-bottom: 3pt;
}

.lt-match-row {
  display: flex;
  gap: 10pt;
  align-items: baseline;
  border-top: 1px solid var(--border);
  padding: 3.5pt 0;
}

.lt-match-row:last-child { border-bottom: 1px solid var(--border); }

.lt-match-ask {
  flex: 0 0 34%;
  font-size: 8.8pt;
  font-style: italic;
  color: var(--muted);
  line-height: 1.35;
}

.lt-match-have {
  flex: 1;
  font-size: 8.8pt;
  line-height: 1.4;
}

/* ── Sign-off ── */
/* The typed name closes the letter; there is no rule above it and no blank gap,
   because the PDF is sent as-is and nothing here is meant to be signed by hand. */
.lt-sign { margin-top: 14pt; }

.lt-sign-name {
  font-family: var(--mono);
  font-weight: 600;
  font-size: 10pt;
  margin-top: 5pt;
}

/* ── Enclosures ── */
.lt-enclosures {
  margin-top: 16pt;
  font-family: var(--mono);
  font-size: 8pt;
  color: var(--muted);
}

.lt-enclosures-label {
  font-size: 7pt;
  text-transform: uppercase;
  color: var(--gold);
  margin-bottom: 2pt;
}

/* ── Footer: identical strapline to the CV ── */
.lt-footer {
  font-family: var(--mono);
  margin-top: 14pt;
  padding-top: 7pt;
  border-top: 1px solid var(--border);
  font-size: 7.5pt;
  color: #444;
  text-align: center;
}

.lt-footer-line { margin-bottom: 2.5pt; }
.lt-footer-line:last-child { margin-bottom: 0; }
"""


def _salutation(loc: dict, lang: str, name: str) -> str:
    """Salutation for a named contact, falling back to the generic one.

    --name is expected to carry the German honorific ("Frau Schmidt",
    "Herr Müller"), which also fixes the adjective ending. Anything else — an
    English "Ms Schmidt", a bare surname — takes the feminine-plural "geehrte",
    which is the safe default when the form of address is unknown.
    """
    if not name:
        return loc["salutation_generic"]
    if lang != "de":
        return loc["salutation_named"].format(recipient=name)
    ending = "r" if name.strip().lower().startswith("herr ") else ""
    return loc["salutation_named"].format(ending=ending, recipient=name)


def render_html(
    lang: str,
    recipient: list[str],
    role: str = "",
    salutation_name: str = "",
    date: str = "",
    photo: bool = False,
    ref: str = "",
    hook: str = "",
    match: list[list[str]] | None = None,
    why: str = "",
    cost: str = "",
    close: str = "",
    enclosures: str = "",
    footer: list[str] | None = None,
    address: str = "",
) -> str:
    """Render the letter. hook, match, why and the cost/close/enclosures/footer
    overrides come from a --spec file and are plain text (escaped here); the
    LOCALE strings are trusted markup."""
    loc = LOCALE[lang]
    esc = html.escape

    words = NAME.upper().split()
    name_html = (
        f'{" ".join(words[:-1])} <span class="lt-name-accent">{words[-1]}</span>'
        if len(words) > 1
        else NAME.upper()
    )

    def _link(href: str, label: str) -> str:
        return f'<a class="lt-link" href="{href}">{label}</a>'

    # Same lowercase word markers as the CV: the embedded Plex subsets are
    # latin-only, so ✉ ☎ ⌂ would fall back to a system font.
    contact_parts = [
        f"addr {esc(address) if address else ', '.join(p for p in (STREET, COUNTRY[lang]) if p)}",
        f"mail {_link(f'mailto:{EMAIL}', EMAIL)}",
        f"tel {_link(_tel_href(PHONE), PHONE)}",
        f"www {_link(f'https://{WEBSITE}', WEBSITE)}",
    ]
    contact_html = "".join(
        f'<span class="lt-contact-item">{p}</span>' for p in contact_parts
    )

    # Off by default: a German Bewerbung carries the portrait on the Lebenslauf
    # (or a Deckblatt), never on the Anschreiben, which is a business letter.
    # --photo is here only for an employer who explicitly asks for one.
    photo_uri = _photo_data_uri(REPO_ROOT / "arun.jpg") if photo else ""
    photo_html = (
        f'<div class="lt-photo"><img src="{photo_uri}" alt="{NAME}"></div>'
        if photo_uri
        else ""
    )

    recipient_html = "<br>".join(esc(line) for line in recipient)

    subject = (
        loc["subject_role"].format(role=esc(role)) if role else loc["subject"]
    )
    if ref:
        subject += loc["subject_ref"].format(ref=esc(ref))
    salutation = esc(_salutation(loc, lang, salutation_name))

    match_html = ""
    if match:
        rows = "".join(
            f'<div class="lt-match-row">'
            f'<div class="lt-match-ask">{esc(ask)}</div>'
            f'<div class="lt-match-have">{esc(have)}</div>'
            f'</div>'
            for ask, have in match
        )
        match_html = (
            f'<div class="lt-match">'
            f'<div class="lt-match-label">{loc["match_label"]}</div>{rows}</div>'
        )

    body_html = (
        f"<p>{esc(hook) if hook else loc['opening']}</p>"
        + match_html
        + (f"<p>{esc(why)}</p>" if why else "")
        + f"<p>{esc(cost) if cost else loc['cost']}</p>"
        + (f"<p>{esc(close)}</p>" if close else "".join(f"<p>{p}</p>" for p in loc["close"]))
    )
    closing_html = (
        f'<div class="lt-closing">{loc["closing"]}</div>' if loc["closing"] else ""
    )
    footer_html = "".join(
        f'<div class="lt-footer-line">{line}</div>'
        for line in ([esc(f) for f in footer] if footer else loc["footer"])
    )

    return f"""<!DOCTYPE html>
<html lang="{loc["doc_lang"]}">
<head>
  <meta charset="UTF-8">
  <title>{NAME} — {loc["doc_title"]}</title>
  <style>{_font_css()}{_CSS}</style>
</head>
<body>

  <div class="lt-header">
    <div class="lt-header-main">
      <div class="lt-name">{name_html}</div>
      <div class="lt-contact">{contact_html}</div>
    </div>
    {photo_html}
  </div>

  <div class="lt-meta">
    <div class="lt-recipient">
      <div class="lt-block-label">{loc["recipient_label"]}</div>
      {recipient_html}
    </div>
    <div class="lt-date">{date or _default_date(lang)}</div>
  </div>

  <div class="lt-subject">
    <div class="lt-block-label">{loc["subject_label"]}</div>
    <div class="lt-subject-text">{subject}</div>
  </div>

  <div class="lt-body">
    <div class="lt-salutation">{salutation}</div>
    {body_html}
    {closing_html}
  </div>

  <div class="lt-sign">
    <div>{loc["signoff"]}</div>
    <div class="lt-sign-name">{NAME}</div>
  </div>

  <div class="lt-enclosures">
    <div class="lt-enclosures-label">{loc["enclosures_label"]}</div>
    {esc(enclosures) if enclosures else loc["enclosures"]}
  </div>

  <div class="lt-footer">
    {footer_html}
  </div>

</body>
</html>"""


async def _render_pdf(html: str, output: pathlib.Path) -> None:
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        page = await browser.new_page()
        await page.set_content(html, wait_until="domcontentloaded")
        await page.evaluate("document.fonts.ready")
        await page.pdf(path=str(output), format="A4", print_background=True)
        await browser.close()


SPEC_KEYS = {"lang", "company", "recipient", "role", "ref", "name", "hook", "match", "why",
             "cost", "close", "enclosures", "footer", "address"}
# Spec keys that replace a fixed LOCALE paragraph. The default cost paragraph
# and footer describe a direct hire; an agency (ANÜ) assignment or any other
# set-up they don't fit needs its own wording.
TEXT_OVERRIDES = ("cost", "close", "enclosures", "address")
MAX_MATCH_ROWS = 4


def load_spec(path: pathlib.Path) -> dict:
    """Read and validate a per-application spec. See README for the format."""
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path}: {exc}") from exc
    if not isinstance(spec, dict):
        raise ValueError(f"{path}: top level must be an object")
    if unknown := set(spec) - SPEC_KEYS:
        raise ValueError(f"{path}: unknown keys {sorted(unknown)}")
    if spec.get("lang", "en") not in LOCALE:
        raise ValueError(f"{path}: lang must be one of {sorted(LOCALE)}")
    if not isinstance(spec.get("recipient", []), list):
        raise ValueError(f"{path}: recipient must be a list of lines")
    for key in TEXT_OVERRIDES:
        if key in spec and not (isinstance(spec[key], str) and spec[key].strip()):
            raise ValueError(f"{path}: {key} must be a non-empty string")
    footer = spec.get("footer", [])
    if not isinstance(footer, list) or not all(isinstance(f, str) and f.strip() for f in footer):
        raise ValueError(f"{path}: footer must be a list of non-empty strings")
    match = spec.get("match", [])
    if not isinstance(match, list) or len(match) > MAX_MATCH_ROWS or not all(
        isinstance(row, list) and len(row) == 2 and all(isinstance(c, str) and c.strip() for c in row)
        for row in match
    ):
        raise ValueError(
            f"{path}: match must be up to {MAX_MATCH_ROWS} "
            '["requirement", "evidence"] pairs of non-empty strings'
        )
    return spec


def _page_count(pdf: pathlib.Path) -> int:
    from pypdf import PdfReader

    return len(PdfReader(pdf).pages)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a PDF cover letter")
    parser.add_argument("--lang", choices=sorted(LOCALE), default=None,
                        help="Letter language (default: the spec's, else en)")
    parser.add_argument(
        "--spec",
        help="Per-application JSON (hook, match table, why line, recipient, role, ref); "
             "flags given on the command line override its values",
    )
    parser.add_argument(
        "--company",
        default="",
        help="Company name for the recipient block (default: none — speculative letter)",
    )
    parser.add_argument(
        "--recipient",
        default="",
        help="Extra recipient lines, '|'-separated (e.g. 'Musterstr. 1|50667 Köln')",
    )
    parser.add_argument("--role", default="", help="Job title, used in the subject line")
    parser.add_argument("--ref", default="", help="Job reference number, appended to the subject")
    parser.add_argument(
        "--name",
        default="",
        help="Contact person, used in the salutation instead of the generic one",
    )
    parser.add_argument("--date", default="", help="Override the letter date")
    parser.add_argument(
        "--photo",
        action="store_true",
        help="Add the portrait to the header (off by default: the photo belongs "
             "on the Lebenslauf, not the Anschreiben)",
    )
    parser.add_argument("--output", help="Output PDF path (default: derived from --lang, "
                                         "or next to the spec)")
    args = parser.parse_args()

    spec: dict = {}
    if args.spec:
        try:
            spec = load_spec(pathlib.Path(args.spec))
        except ValueError as exc:
            parser.error(str(exc))

    lang = args.lang or spec.get("lang", "en")
    company = args.company or spec.get("company", "")
    name = args.name or spec.get("name", "")
    loc = LOCALE[lang]
    lines = [company] if company else []
    lines += loc["default_recipient"] if not name else [name]
    if args.recipient:
        lines += [p.strip() for p in args.recipient.split("|") if p.strip()]
    else:
        lines += [line for line in spec.get("recipient", []) if line.strip()]

    defaults = {
        "en": "Arun-Murugan-Cover-Letter.pdf",
        "de": "Arun-Murugan-Anschreiben.pdf",
    }
    if args.output:
        output = pathlib.Path(args.output)
    elif args.spec:
        output = pathlib.Path(args.spec).parent / defaults[lang]
    else:
        output = REPO_ROOT / defaults[lang]

    html_doc = render_html(
        lang,
        recipient=lines,
        role=args.role or spec.get("role", ""),
        salutation_name=name,
        date=args.date,
        photo=args.photo,
        ref=args.ref or spec.get("ref", ""),
        hook=spec.get("hook", ""),
        match=spec.get("match"),
        why=spec.get("why", ""),
        cost=spec.get("cost", ""),
        close=spec.get("close", ""),
        enclosures=spec.get("enclosures", ""),
        footer=spec.get("footer"),
        address=spec.get("address", ""),
    )

    print(f"Rendering PDF → {output}")
    asyncio.run(_render_pdf(html_doc, output))
    # A cover letter that spills onto a second page reads as unedited; fail
    # loudly so the spec gets trimmed instead of the PDF going out.
    if (pages := _page_count(output)) != 1:
        sys.exit(f"Error: {output} is {pages} pages — shorten the hook, why line or match rows.")
    print("Done.")


if __name__ == "__main__":
    main()
