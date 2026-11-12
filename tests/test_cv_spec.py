"""Tailored CVs from a --spec file: validation, overrides, and the two-page
guarantee."""

import json
import pathlib
import subprocess
import sys

import pytest
from pypdf import PdfReader

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import generate_cv  # noqa: E402

DATA = generate_cv.extract((REPO_ROOT / "index.html").read_text(encoding="utf-8"))
ROLE = "ASSOCIATE – FEE SHARED SERVICES"


def _write(tmp_path, spec) -> pathlib.Path:
    path = tmp_path / "cv.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


@pytest.mark.parametrize("spec,error", [
    ({"colour": "red"}, "unknown keys"),
    ({"role": ""}, "role must be"),
    ({"tags": "one"}, "tags must be"),
    ({"footer": [""]}, "footer must be"),
    ({"skills": {"core": [["Excel", "Guru"]]}}, "skills must"),
    ({"skills": {"other": []}}, "skills must"),
    ({"bullets": {ROLE: "one"}}, "bullets must"),
])
def test_invalid_spec_is_rejected(tmp_path, spec, error):
    with pytest.raises(ValueError, match=error):
        generate_cv.load_spec(_write(tmp_path, spec))


def test_unknown_role_in_bullets_is_rejected():
    with pytest.raises(ValueError, match="no role titled"):
        generate_cv.apply_spec(DATA, {"bullets": {"CEO": ["x"]}})


def test_overrides_are_applied_and_escaped():
    d = generate_cv.apply_spec(DATA, {
        "role": "Client Service & Ops",
        "description": "Fees <and> commissions",
        "tags": ["First", "Second"],
        "address": "Aachen",
        "skills": {"tools": [["Excel", "Expert"], ["Copilot", "familiar"]]},
        "bullets": {ROLE: ["Halved AHT & more"]},
        "footer": ["Open to relocating"],
    })
    html = generate_cv.render_html(d)
    assert '<div class="cv-title">Client Service &amp; Ops</div>' in html
    assert "Fees &lt;and&gt; commissions" in html
    assert [t["highlight"] for t in d["tags"]] == [True, False]
    assert "addr Aachen" in html
    assert d["skills"]["tools"][1] == {"name": "Copilot", "level": "Familiar", "cls": "basic"}
    assert d["skills"]["core"] == DATA["skills"]["core"]
    assert "<li>Halved AHT &amp; more</li>" in html
    assert "Open to relocating" in html and "no sponsorship required" not in html


def test_apply_spec_leaves_source_data_untouched():
    generate_cv.apply_spec(DATA, {"bullets": {ROLE: ["x"]}, "address": "Aachen"})
    assert DATA["experience"][1]["bullets"] != ["x"]
    assert "address" not in DATA["contact"]


def test_spec_cv_renders_two_pages_next_to_spec(tmp_path):
    spec_path = _write(tmp_path, {"role": "Client Service Expert", "footer": ["Tailored"]})
    result = subprocess.run(
        [sys.executable, "generate_cv.py", "--spec", str(spec_path)],
        cwd=REPO_ROOT, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    reader = PdfReader(tmp_path / "Arun-Murugan-CV-print.pdf")
    assert len(reader.pages) == 2
    text = " ".join(" ".join(p.extract_text() for p in reader.pages).split())
    assert "CLIENT SERVICE EXPERT" in text and "Tailored" in text


def test_overlong_spec_fails_instead_of_spilling(tmp_path):
    spec = {"bullets": {ROLE: ["Reconciled fees across every desk and broker. " * 6] * 12}}
    result = subprocess.run(
        [sys.executable, "generate_cv.py", "--spec", str(_write(tmp_path, spec)),
         "--output", str(tmp_path / "out.pdf")],
        cwd=REPO_ROOT, capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert "pages" in result.stderr
