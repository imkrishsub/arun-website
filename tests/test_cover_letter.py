"""Tailored cover letters from a --spec file: validation, rendering, and the
one-page guarantee."""

import json
import pathlib
import shutil
import subprocess
import sys

import pytest
from pypdf import PdfReader

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import generate_cover_letter as gcl  # noqa: E402

FIXTURE = REPO_ROOT / "tests" / "fixtures" / "letter-example.json"


def _write(tmp_path, spec) -> pathlib.Path:
    path = tmp_path / "letter.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def _run(*args):
    return subprocess.run(
        [sys.executable, "generate_cover_letter.py", *args],
        cwd=REPO_ROOT, capture_output=True, text=True,
    )


def test_fixture_is_valid():
    spec = gcl.load_spec(FIXTURE)
    assert len(spec["match"]) == gcl.MAX_MATCH_ROWS


@pytest.mark.parametrize("spec,error", [
    ({"hook": "x", "colour": "red"}, "unknown keys"),
    ({"match": [["a", "b"]] * 5}, "match must be"),
    ({"match": [["only one"]]}, "match must be"),
    ({"match": [["a", ""]]}, "match must be"),
    ({"recipient": "Musterstr. 1"}, "recipient must be"),
    ({"lang": "fr"}, "lang must be"),
    ({"cost": ""}, "cost must be"),
    ({"close": ["a"]}, "close must be"),
    ({"footer": "one"}, "footer must be"),
    ({"address": ""}, "address must be"),
])
def test_invalid_spec_is_rejected(tmp_path, spec, error):
    with pytest.raises(ValueError, match=error):
        gcl.load_spec(_write(tmp_path, spec))


def test_spec_text_is_escaped():
    html = gcl.render_html(
        "en", recipient=["Hauck & Aufhäuser"], hook="Ops <team> & settlements",
        match=[["A & B", "C < D"]], why="Fees & commissions",
    )
    assert "Hauck &amp; Aufhäuser" in html
    assert "Ops &lt;team&gt; &amp; settlements" in html
    assert "A &amp; B" in html and "C &lt; D" in html
    assert "Fees &amp; commissions" in html


def test_fixed_paragraphs_can_be_overridden():
    html = gcl.render_html(
        "en", recipient=[], cost="Agency & assignment", close="Call <me>",
        enclosures="CV", footer=["Resident in Germany"], address="Aachen & Köln",
    )
    assert "addr Aachen &amp; Köln" in html
    assert "<p>Agency &amp; assignment</p>" in html
    assert "<p>Call &lt;me&gt;</p>" in html
    assert gcl.LOCALE["en"]["cost"] not in html
    assert gcl.LOCALE["en"]["close"][0] not in html
    assert gcl.LOCALE["en"]["enclosures"] not in html
    assert "Resident in Germany" in html
    assert gcl.LOCALE["en"]["footer"][0] not in html


def test_ref_is_appended_to_subject():
    html = gcl.render_html("en", recipient=[], role="Analyst", ref="R-123")
    assert "Application for the position of Analyst — ref. R-123" in html


def test_generic_letter_has_no_match_table():
    html = gcl.render_html("en", recipient=[])
    assert 'class="lt-match"' not in html
    assert gcl.LOCALE["en"]["opening"] in html


def test_spec_letter_renders_one_page_next_to_spec(tmp_path):
    spec_path = tmp_path / "letter.json"
    shutil.copy(FIXTURE, spec_path)
    result = _run("--spec", str(spec_path))
    assert result.returncode == 0, result.stderr

    out = tmp_path / "Arun-Murugan-Cover-Letter.pdf"
    reader = PdfReader(out)
    assert len(reader.pages) == 1
    text = " ".join(reader.pages[0].extract_text().split())
    assert "ref. EXAMPLE-0000" in text
    assert "WHAT THE ROLE ASKS FOR" in text
    assert "Trade confirmation and break investigation" in text
    assert "Hiring me costs nothing beyond the salary" in text


def test_overlong_spec_fails_instead_of_spilling(tmp_path):
    spec = json.loads(FIXTURE.read_text(encoding="utf-8"))
    spec["hook"] = " ".join([spec["hook"]] * 6)
    result = _run("--spec", str(_write(tmp_path, spec)), "--output", str(tmp_path / "out.pdf"))
    assert result.returncode != 0
    assert "pages" in result.stderr
