"""Rule-based checks on ad text: German requirement, agency work, abroad, seniority, fit.

Keyword rules, not a language model: free, repeatable, and anything ambiguous
lands in "unclear" for a human to read.
"""

from __future__ import annotations

import re

from .model import Job

# --- German requirement -------------------------------------------------------

# The language, not "German tax law" or "deutschen Steuerrecht".
_GER = (r"(?:german\b(?!\s+(?:law|tax|gaap|hgb|accounting|market|compan\w*|subsidiar\w*|entit\w*|legal|vat|social))"
        r"|deutschkenntnisse|deutsch\b|deutsche sprache|deutschen sprache|deutschsprachig\w*)")

OPTIONAL = [
    rf"{_GER}[^.\n]{{0,60}}\b(?:is |are |would be |sind |ist )?(?:a plus|an advantage|advantageous|nice[- ]to[- ]have|beneficial|helpful|desirable|preferred|a bonus|von vorteil|wünschenswert|ein plus|vorteilhaft)",
    rf"(?:no|not|kein(?:e)?)\s+{_GER}\s+(?:is\s+)?(?:required|needed|necessary|erforderlich|notwendig)",
    rf"{_GER}[^.\n]{{0,30}}\b(?:is|are)\s+not\s+(?:required|needed|necessary|a must|mandatory)",
    rf"{_GER}[^.\n]{{0,30}}\b(?:nicht|keine?)\s+(?:erforderlich|notwendig|voraussetzung|zwingend)",
    rf"{_GER} language skills are considered an advantage",
    r"without (?:any )?german",
]

REQUIRED = [
    r"(?:sehr gute|gute|fließende|fliessende|verhandlungssichere|exzellente|ausgezeichnete|sichere)[sn]?\s+deutsch",
    r"deutsch\s*(?:-\s*und\s+englisch|und\s+englisch)\s*(?:kenntnisse|in wort und schrift)",
    r"(?:fließend|fliessend|verhandlungssicher)\s+(?:in\s+)?deutsch",
    r"deutsch(?:kenntnisse)?\s*(?:\(|auf\s+|mindestens\s+|min\.?\s*)?(?:niveau\s+)?(?:c1|c2|b2)",
    r"(?:fluent(?:ly)?|fluency|proficien\w*|business[- ](?:level|fluent)|native|excellent|very good|good|strong|solid)\s+(?:command of |skills in |knowledge of |in )?(?:both )?(?:written and spoken )?german",
    r"german\s*(?:\(|at\s+|level\s+|min\.?\s*)?(?:c1|c2|b2)",
    r"\b(?:c1|c2|b2)\b(?:\s+level)?\s+(?:in|of)\s+german\b",
    r"(?:both\s+)?german and english[^.\n]{0,40}(?:required|essential|mandatory|must|fluent|business)",
    r"(?:fluent|fluency|business[- ]level|proficien\w*)[^.\n]{0,30}\bboth\b[^.\n]{0,15}german",
    r"(?:fluent\w*|business[- ]fluent|very good|excellent|strong)[^.\n]{0,40}\b(?:english and german|german and english)\b",
    r"german[^.\n]{0,25}\b(?:required|essential|mandatory|a must)\b",
    r"(?:speak|communicat|work|negotiat|correspond)\w*\s+(?:\w+\s+){0,2}in german\b",
]

_LEVEL = re.compile(rf"(?:{_GER}[^.\n]{{0,40}}?\b([abc][12])\b|\b([abc][12])\b[^.\n]{{0,25}}{_GER})", re.I)

_DE_WORDS = re.compile(r"\b(und|der|die|das|wir|sie|mit|für|ihre|ihr|bei|unser|eine|einen|sowie)\b", re.I)
_EN_WORDS = re.compile(r"\b(and|the|you|with|for|our|your|we|will|are|of)\b", re.I)


def ad_language(text: str) -> str:
    de, en = len(_DE_WORDS.findall(text)), len(_EN_WORDS.findall(text))
    if de + en < 15:
        return "unknown"
    return "de" if de > en * 1.2 else "en"


# German job titles: a listing with only a title like this is a German-language ad.
GERMAN_TITLE = re.compile(r"\(m/w/d\)|\(w/m/d\)|\(d/m/w\)|\(m/w/x\)|buchhalt|sachbearbeit|mitarbeiter|kauf(?:mann|frau|leute)|"
                          r"referent|fachkraft|assistenz|abwicklung|verwaltung|rechnungs|zahlungsverkehr|disponent", re.I)


def german_requirement(text: str, title: str = "", english_ad: bool = False) -> tuple[str, str]:
    """Return (status, level). status: required/optional/likely/not_mentioned/unclear.

    Checked clause by clause, so "very good German, basic English desirable" reads
    as required while "good German is a plus" reads as optional.
    english_ad: the source only lists English ads (no full text needed to tell).
    """
    t = re.sub(r"\b(min|ca|bzw|z\.\s?b|e\.\s?g|i\.\s?e|inkl|mind)\.", r"\1", text.lower())
    opt = req = False
    for clause in re.split(r"[.,;()\n•·]|\s-\s", t):
        if any(re.search(p, clause) for p in OPTIONAL):
            opt = True
        elif any(re.search(p, clause) for p in REQUIRED):
            req = True
    m = _LEVEL.search(t)
    level = (m.group(1) or m.group(2)).upper() if m else ""
    if opt and req:
        return "unclear", level
    if req:
        return "required", level
    if opt:
        return "optional", level
    lang = ad_language(text)
    if lang == "unknown":
        if english_ad:
            lang = "en"
        elif GERMAN_TITLE.search(title):
            lang = "de"
    if lang == "de":
        return "likely", level  # German-language ad: German almost certainly needed
    if lang == "unknown":
        return "unclear", level
    return "not_mentioned", level


# --- Other flags ----------------------------------------------------------------

TEMP_AGENCY = re.compile(r"arbeitnehmerüberlassung|zeitarbeit|leiharbeit|temporary staffing|\banü\b", re.I)
RECRUITER = re.compile(r"personalvermittlung|direktvermittlung|on behalf of (?:our|a) client|für unseren kunden|im auftrag unseres kunden|our client\b", re.I)
AGENCY_NAMES = re.compile(
    r"\b(hays|randstad|adecco|dis ag|robert half|michael page|page personnel|manpower|persy|orizon|amadeus fire|"
    r"brunel|gi group|tempton|start people|trenkwalder|piening|arwa|jobs in time|avanti|expertum|akkodis|"
    r"staffinity|aschert & bohrmann|experis|yer|ferchau|bindan|meteor|timepartner|allbecon|kelly|i\.\s?k\. hofmann|"
    r"neo temp|ps direkt|jobactive|people to business|ruhr placement|worksmart)\b", re.I)
ABROAD = re.compile(r"\b(sevenum|venlo|maastricht|heerlen|kerkrade|eindhoven|roermond|sittard|netherlands|niederlande|"
                    r"nederland|belgi(?:um|en|que)|eupen|li[eè]ge|lüttich|luxembourg|luxemburg)\b", re.I)
SENIOR = re.compile(r"\b(senior|sr\.?|head|lead|principal|director|direktor|leiter(?:in)?|leitung|teamleit\w*|chief|vp|"
                    r"vice president|manager|leader|expert)\b", re.I)
STUDENT = re.compile(r"werkstudent|working student|praktik|intern(?:ship)?\b|thesis|abschlussarbeit|ausbildung|"
                     r"apprentice|trainee|minijob|duales studium", re.I)


def fit_score(job: Job, profile: dict) -> int:
    title, text = job.title.lower(), job.description.lower()
    score = 0
    for kw, w in profile.get("positive", {}).items():
        if kw in title:
            score += 3 * w
        elif kw in text:
            score += w
    for kw in profile.get("negative", []):
        if kw in title:
            score -= 5
    return score


def annotate(job: Job, profile: dict) -> Job:
    job.german, job.german_level = german_requirement(job.description, job.title, job.source == "englishjobs")
    flags = []
    blob = f"{job.company} {job.description}"
    if TEMP_AGENCY.search(blob):
        flags.append("temp-agency")
    elif AGENCY_NAMES.search(job.company) or RECRUITER.search(blob):
        flags.append("recruiter")
    if ABROAD.search(job.location):
        flags.append("abroad")
    elif ABROAD.search(job.description):
        flags.append("check-workplace")
    if STUDENT.search(job.title):
        flags.append("student")
    elif SENIOR.search(job.title):
        flags.append("senior")
    if job.detail == "snippet":
        flags.append("snippet-only")
    job.flags = flags
    job.fit = fit_score(job, profile)
    return job
