"""Privacy PII redaction and lightweight bias-check utilities (no external calls)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# International and local phone numbers (10+ digits with optional country code/separators).
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?\d{1,3}[\s.\-]?)?(?:\(?\d{2,5}\)?[\s.\-])?\d{3,5}[\s.\-]?\d{3,5}(?!\w)"
)

_PHOTO_RE = re.compile(
    r"(?i)(?:\[\s*photo(?:graph)?\s*\]|\(\s*photo(?:graph)?\s*\)|"
    r"\b(?:passport(?:\s+size)?\s+photo(?:graph)?|profile\s+photo(?:graph)?|"
    r"headshot|photo(?:graph)?\s*(?:attached|enclosed|here|:))\b|"
    r"புகைப்படம்|फ़ोटो|फोटो)"
)

_GENDER_FIELD_RE = re.compile(
    r"(?im)^[ \t]*(?:gender|sex|marital\s+status|பாலினம்|लिंग|वैवाहिक\s+स्थिति)[ \t]*[:\-][ \t]*[^\n]+$"
)
_GENDER_TITLE_RE = re.compile(r"\b(?:Mr|Mrs|Ms|Miss|Shri|Smt|Kumari)\.\s*")
_GENDER_PRONOUN_RE = re.compile(r"\b(?:he|him|his|himself|she|her|hers|herself)\b", re.IGNORECASE)
_GENDER_WORD_RE = re.compile(r"\b(?:male|female|man|woman|gentleman|lady)\b", re.IGNORECASE)

_AGE_FIELD_RE = re.compile(
    r"(?im)^[ \t]*(?:date\s+of\s+birth|d\.?\s*o\.?\s*b\.?|dob|age|பிறந்த\s+தேதி|வயது|जन्म\s+तिथि|आयु|उम्र)[ \t]*[:\-][ \t]*[^\n]+$"
)

_NAME_FIELD_RE = re.compile(
    r"(?im)^[ \t]*(?:full\s+name|candidate\s+name|name|பெயர்|नाम)[ \t]*[:\-][ \t]*[^\n]+$"
)

_NON_NAME_HEADER_WORDS = {
    "resume", "cv", "curriculum", "vitae", "summary", "profile", "objective",
    "skills", "technical", "experience", "work", "education", "projects",
    "contact", "certifications", "certificates", "awards", "languages",
    "volunteering", "internship", "internships", "developer", "engineer",
    "analyst", "designer", "manager", "architect", "consultant", "specialist",
    "python", "java", "software", "data", "full", "stack", "backend", "frontend",
}

_JD_BIAS_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "jd_gender",
        re.compile(r"\b(?:salesman|manpower|guys|waitress|chairman|spokesman|he/she|male\s+only|female\s+only|preferred\s+gender)\b", re.IGNORECASE),
        "Job description contains gendered phrasing; consider gender-neutral wording.",
    ),
    (
        "jd_age",
        re.compile(r"\b(?:young\s+(?:and\s+)?energetic|digital\s+native|under\s+\d{2}\s+years|maximum\s+age|age\s+limit|fresh\s+young)\b", re.IGNORECASE),
        "Job description may imply an age preference.",
    ),
    (
        "jd_photo_marital",
        re.compile(r"\b(?:attach(?:ed)?\s+(?:recent\s+)?photo|passport\s+photo|marital\s+status|unmarried|single\s+only|date\s+of\s+birth)\b", re.IGNORECASE),
        "Job description requests personal attributes (photo, marital status, or DOB) unrelated to job merit.",
    ),
]

_REASON_BIAS_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "reason_identity",
        re.compile(r"\b(?:male|female|gender|pregnant|married|unmarried|marital|younger|older|age\s+\d{2}|passport\s+photo|headshot)\b", re.IGNORECASE),
        "Evaluation reason mentions a protected/personal attribute — please review manually.",
    ),
    (
        "reason_prestige",
        re.compile(r"\b(?:prestigious\s+(?:university|college|school)|ivy\s+league|tier[- ]?1\s+college|top[- ]?tier\s+university|famous\s+university)\b", re.IGNORECASE),
        "Evaluation reason may reference institution prestige rather than demonstrated skills.",
    ),
]

_NEGATION_RE = re.compile(
    r"\b(?:ignore[sd]?|excluding|excluded|without|not\s+(?:used|considered|scored)|never\s+used|redacted)\b",
    re.IGNORECASE,
)


@dataclass
class RedactionResult:
    """Anonymized resume text and per-category redaction counts."""

    text: str
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return sum(self.counts.values())


def _is_likely_phone(match_str: str) -> bool:
    digits = re.sub(r"\D", "", match_str)
    # Require 10-15 digits and skip date ranges like "2020-2024".
    if not (10 <= len(digits) <= 15):
        return False
    return True


def _looks_like_name_line(line: str) -> bool:
    cleaned = line.strip()
    if not cleaned or len(cleaned) > 48:
        return False
    if any(ch.isdigit() for ch in cleaned):
        return False
    if any(sym in cleaned for sym in ("@", "|", "/", ":", ";", "•", ",", "[", "]")):
        return False
    words = cleaned.split()
    if not (1 <= len(words) <= 4):
        return False
    lower_words = {w.lower().strip(".") for w in words}
    if lower_words & _NON_NAME_HEADER_WORDS:
        return False
    # Accept Title Case or ALL CAPS Latin names, or non-ASCII Indic header names (short).
    if all(w[0].isupper() or w.isupper() for w in words if w[0].isascii() and w[0].isalpha()):
        return True
    if any(ord(ch) > 127 for ch in cleaned) and len(words) <= 3:
        return True
    return False


def redact_pii(text: str) -> RedactionResult:
    """Hide name, email, phone, photo references, gender details, and age/DOB from text."""
    counts = {
        "name": 0,
        "email": 0,
        "phone": 0,
        "photo": 0,
        "gender": 0,
        "age": 0,
    }
    if not text:
        return RedactionResult(text="", counts=counts)

    working = text

    # 1. Emails
    working, n_email = _EMAIL_RE.subn("[REDACTED_EMAIL]", working)
    counts["email"] += n_email

    # 2. Phone numbers (10-15 digits only)
    def _phone_sub(m: re.Match[str]) -> str:
        raw = m.group(0)
        if _is_likely_phone(raw):
            counts["phone"] += 1
            return "[REDACTED_PHONE]"
        return raw

    working = _PHONE_RE.sub(_phone_sub, working)

    # 3. Photo references
    working, n_photo = _PHOTO_RE.subn("[REDACTED_PHOTO]", working)
    counts["photo"] += n_photo

    # 4. Explicit Gender/Sex/Marital fields, titles, pronouns, and standalone gender tokens
    working, n_gf = _GENDER_FIELD_RE.subn("[REDACTED_GENDER]", working)
    counts["gender"] += n_gf
    working, n_gt = _GENDER_TITLE_RE.subn("[REDACTED_GENDER] ", working)
    counts["gender"] += n_gt
    working, n_gp = _GENDER_PRONOUN_RE.subn("[REDACTED_GENDER]", working)
    counts["gender"] += n_gp
    working, n_gw = _GENDER_WORD_RE.subn("[REDACTED_GENDER]", working)
    counts["gender"] += n_gw

    # 5. Age / Date of birth lines
    working, n_age = _AGE_FIELD_RE.subn("[REDACTED_AGE]", working)
    counts["age"] += n_age

    # 6. Explicit Name: field
    working, n_nf = _NAME_FIELD_RE.subn("[REDACTED_NAME]", working)
    counts["name"] += n_nf

    # 7. Heuristic top header line (candidate name on line 1-2)
    lines = working.split("\n")
    for idx in range(min(2, len(lines))):
        line = lines[idx].strip()
        if not line or "[REDACTED_" in line:
            continue
        if _looks_like_name_line(line):
            lines[idx] = "[REDACTED_NAME]"
            counts["name"] += 1
            break

    return RedactionResult(text="\n".join(lines), counts=counts)


def _has_unnegated_hit(text: str, pattern: re.Pattern[str]) -> bool:
    for match in pattern.finditer(text):
        start = max(0, match.start() - 40)
        end = min(len(text), match.end() + 25)
        context = text[start:end]
        if not _NEGATION_RE.search(context):
            return True
    return False


def run_bias_check(
    job_description: str,
    must_have_skills: str,
    results: list[dict[str, Any]],
) -> dict[str, Any]:
    """Run a lightweight, transparent bias check on job rules, reasons, and batch spread."""
    flags: list[dict[str, str]] = []
    jd_combined = f"{job_description}\n{must_have_skills}"

    # 1. Check job description / skill inputs
    for code, pattern, message in _JD_BIAS_PATTERNS:
        if pattern.search(jd_combined):
            flags.append({"code": code, "target": "Job rules", "message": message})

    # 2. Check model-generated reasons & summaries (excluding negated fairness notes)
    valid = [r for r in results if not r.get("error")]
    for r in valid:
        reasons_text = " ".join(
            [
                str(info.get("reason", ""))
                for info in r.get("scores", {}).values()
            ]
            + [str(r.get("overall_summary", ""))]
        )
        for code, pattern, message in _REASON_BIAS_PATTERNS:
            if _has_unnegated_hit(reasons_text, pattern):
                flags.append(
                    {
                        "code": code,
                        "target": r.get("filename", "Candidate"),
                        "message": message,
                    }
                )

    # 3. Check score compression / tie spread when evaluating 3+ candidates
    if len(valid) >= 3:
        scores = [int(r.get("total_score", 0)) for r in valid]
        spread = max(scores) - min(scores)
        if spread <= 3:
            flags.append(
                {
                    "code": "low_spread",
                    "target": "Batch",
                    "message": (
                        f"All {len(valid)} candidate scores are within {spread} points. "
                        "Consider sharpening Must-have skills or adding interview notes."
                    ),
                }
            )

    return {
        "status": "review" if flags else "ok",
        "flag_count": len(flags),
        "flags": flags,
    }
