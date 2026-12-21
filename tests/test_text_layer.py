"""The generated PDFs must extract as clean text, because ATS parsers read the
text layer, not the rendered page. CSS letter-spacing made Chromium place each
glyph separately, and extractors then read job titles as "A NA LY ST".
"""

import pathlib
import re
import subprocess
import sys

import pytest
from pypdf import PdfReader

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
GENERATORS = ["generate_cv.py", "generate_cover_letter.py", "generate_work_authorization.py"]

# Words that must survive extraction intact, per generated document.
EXPECTED = {
    ("generate_cv.py", "en"): [
        "ARUN MURUGAN", "SECURITIES OPERATIONS", "PROFESSIONAL PROFILE",
        "PERFORMANCE HISTORY", "ASSOCIATE", "ANALYST", "PROCESS ASSOCIATE",
        "EDUCATION", "LANGUAGES", "Chancenkarte holder",
    ],
    ("generate_cv.py", "de"): ["ARUN MURUGAN"],
    ("generate_cover_letter.py", "en"): ["ARUN MURUGAN", "SUBJECT", "ENCLOSURES", "Chancenkarte holder"],
    ("generate_cover_letter.py", "de"): ["ARUN MURUGAN"],
    ("generate_work_authorization.py", "en"): [
        "ARUN MURUGAN", "THE FOUR THINGS EMPLOYERS USUALLY ASSUME", "HOW I GET TO FULL-TIME",
    ],
    ("generate_work_authorization.py", "de"): ["ARUN MURUGAN"],
}

# Three or more short uppercase fragments in a row ("A NA LY ST",
# "P E R F O R M") is the signature of a split-glyph text layer.
FRAGMENTED = re.compile(r"(?<!\S)(?:[A-ZÄÖÜ]{1,2} ){3,}[A-ZÄÖÜ]{1,2}(?!\S)")


def _text(pdf: pathlib.Path) -> str:
    raw = "\n".join(page.extract_text() for page in PdfReader(pdf).pages)
    return re.sub(r"[ \t]+", " ", raw)


@pytest.mark.parametrize("script", GENERATORS)
def test_no_letter_spacing_in_css(script):
    assert not re.search(r"letter-spacing\s*:", (REPO_ROOT / script).read_text())


@pytest.mark.parametrize("script,lang", sorted(EXPECTED))
def test_text_layer_is_clean(script, lang, tmp_path):
    out = tmp_path / "out.pdf"
    subprocess.run(
        [sys.executable, script, "--lang", lang, "--output", str(out)],
        cwd=REPO_ROOT, check=True, capture_output=True,
    )
    text = _text(out)
    for phrase in EXPECTED[(script, lang)]:
        assert phrase in text, f"{phrase!r} missing from extracted text"
    assert not FRAGMENTED.search(text), f"fragmented text: {FRAGMENTED.search(text).group()!r}"


def test_india_cv_text_layer(tmp_path):
    out = tmp_path / "out.pdf"
    subprocess.run(
        [sys.executable, "generate_cv.py", "--lang", "en", "--market", "in", "--output", str(out)],
        cwd=REPO_ROOT, check=True, capture_output=True,
    )
    text = _text(out)
    for phrase in ["ARUN MURUGAN", "PROFESSIONAL EXPERIENCE", "Immediate joiner", "+91 90803 34235"]:
        assert phrase in text, f"{phrase!r} missing from extracted text"
    assert not re.search(r"Chancenkarte|sponsorship|\+49", text)
    assert not FRAGMENTED.search(text)


@pytest.mark.parametrize("script,lang", sorted(EXPECTED))
def test_no_website_in_documents(script, lang, tmp_path):
    # The site is written for German employers; no document links to it.
    out = tmp_path / "out.pdf"
    subprocess.run(
        [sys.executable, script, "--lang", lang, "--output", str(out)],
        cwd=REPO_ROOT, check=True, capture_output=True,
    )
    assert "arun-murugan.de" not in _text(out)
    assert not any(
        "arun-murugan.de" in str(a.get_object().get("/A", {}).get("/URI", ""))
        for page in PdfReader(out).pages for a in page.get("/Annots") or []
    )


@pytest.mark.parametrize("lang", ["en", "de"])
def test_work_authorization_omits_weekly_hour_cap(lang):
    # The 20 h/week cap reads as a risk to employers; the enclosure leads with
    # the full-time trial and the BA pre-approval instead.
    sys.path.insert(0, str(REPO_ROOT))
    import generate_work_authorization as wa

    html = wa.render_html(lang)
    assert not re.search(r"20\s*(h|hours|Std|Stunden)", html)
    assert "Probebeschäftigung" in html
