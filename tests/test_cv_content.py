"""Content rules for the English CV source (index.html): hard skills only, and
each role that has a measured result leads with it."""

import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import generate_cv  # noqa: E402

DATA = generate_cv.extract((REPO_ROOT / "index.html").read_text(encoding="utf-8"))

SOFT_SKILLS = {"Problem solving", "Team building", "Leadership", "Communication"}


def test_no_self_rated_soft_skills():
    names = {r["name"] for rows in DATA["skills"].values() for r in rows}
    assert not names & SOFT_SKILLS


def test_tools_panel_names_swift():
    assert any("SWIFT" in r["name"] for r in DATA["skills"]["tools"])


def test_roles_with_a_metric_lead_with_it():
    for role in DATA["experience"]:
        bullets = role["bullets"]
        if any(re.search(r"\d+\s*%|\d+\s*hrs", b) for b in bullets):
            assert re.search(r"\d", bullets[0]), f"{role['company']}: first bullet has no result"


_MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}


def _years(period: str) -> float:
    (m1, y1), (m2, y2) = re.findall(r"([A-Z][a-z]{2}) (\d{4})", period)[:2]
    return ((int(y2) - int(y1)) * 12 + _MONTHS[m2] - _MONTHS[m1]) / 12


def test_bnp_tenure_claim_matches_role_dates():
    # The profile once claimed "5+ years at BNP Paribas" against 3.5 years of
    # dates on the same CV — a recruiter checking the two would catch it.
    actual = sum(_years(r["period"]) for r in DATA["experience"] if r["company"] == "BNP Paribas")
    profile = " ".join(DATA["description"].split())
    claimed = re.search(r"(\d+(?:\.\d+)?)\+?(?: years)?[^.—]{0,40}at BNP Paribas", profile)
    assert claimed, "profile should state the BNP Paribas tenure"
    assert float(claimed.group(1)) <= round(actual, 1)
