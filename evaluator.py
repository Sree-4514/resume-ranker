"""Gemini API resume evaluation & AI-content estimate using google-genai SDK."""

from __future__ import annotations

import base64
import os
import random
import re
import time
from pathlib import Path
from typing import Callable, Literal, Optional

from dotenv import load_dotenv
from google import genai
from pydantic import BaseModel, Field

PROJECT_DIR = Path(__file__).resolve().parent
ENV_PATH = PROJECT_DIR / ".env"

# Proven fast and active on the free tier via google-genai Interactions API.
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
REQUEST_TIMEOUT_SECONDS = 60.0

SCORE_LIMITS: dict[str, int] = {
    "skills_and_keyword_match": 35,
    "projects": 25,
    "experience_or_internships": 15,
    "section_completeness": 15,
    "certificates_and_education": 5,
    "clarity_and_length": 5,
}

MAX_RESUME_CHARS = 30_000
MAX_INLINE_AUDIO_BYTES = 14 * 1024 * 1024  # ~18.7 MB base64, safely under Gemini's 20 MB inline limit.

TRANSCRIPTION_INSTRUCTION = """You are a precise speech-to-text transcription assistant for job descriptions.
Transcribe the spoken audio faithfully into text.
RULES:
1. The speaker may speak English, Tamil, Hindi, or mix these languages (code-switching such as Tamil+English or Hindi+English).
2. Keep every spoken word in the script/language spoken (use Tamil script for Tamil words, Devanagari for Hindi words, and Latin script for English/technical terms such as Python, FastAPI, SQL, Docker, AWS, React, REST API). Do NOT translate.
3. Add clean punctuation and line breaks suitable for a job description.
4. Output ONLY the transcribed text — no greetings, quotes, markdown fences, or explanations.
5. If the audio contains only silence, background noise, or no intelligible speech, output an empty string."""

FEEDBACK_LANGUAGES: dict[str, str] = {
    "en": "English",
    "ta": "Tamil (தமிழ்)",
    "hi": "Hindi (हिन्दी)",
}

ALLOWED_AI_LABELS = ("Likely human", "Mixed", "Likely AI-written")
ALLOWED_AI_CONFIDENCE = ("Low", "Medium", "High")


class CategoryScore(BaseModel):
    score: int = Field(description="Integer score within the allowed rubric range.")
    reason: str = Field(
        description="Concise 1-2 sentence evidence-based reason in the requested output language."
    )


class ScoreBreakdown(BaseModel):
    skills_and_keyword_match: CategoryScore = Field(
        description="0 to 35 points: technical/domain skills, tools, frameworks, and job-description keyword match."
    )
    projects: CategoryScore = Field(
        description="0 to 25 points: project relevance, technical depth, complexity, execution, and measurable outcomes."
    )
    experience_or_internships: CategoryScore = Field(
        description="0 to 15 points: relevant work experience, internships, responsibilities, and quantified impact."
    )
    section_completeness: CategoryScore = Field(
        description="0 to 15 points: completeness across Contact Info, Summary, Work Experience/Internships, Education, Skills, and Extras."
    )
    certificates_and_education: CategoryScore = Field(
        description="0 to 5 points: relevant certifications, coursework, and educational substance. Do NOT score on degree name alone."
    )
    clarity_and_length: CategoryScore = Field(
        description="0 to 5 points: clarity, structure, concise action-oriented bullets, and appropriate resume length."
    )


class SectionsAssessment(BaseModel):
    present: list[str] = Field(
        description=(
            "Detected sections chosen from: 'Contact Info', 'Summary', "
            "'Work Experience or Internships', 'Education', 'Skills', "
            "'Extras (certificates, projects, awards, languages, volunteering)'."
        )
    )
    missing: list[str] = Field(
        description=(
            "Missing sections chosen from: 'Contact Info', 'Summary', "
            "'Work Experience or Internships', 'Education', 'Skills', "
            "'Extras (certificates, projects, awards, languages, volunteering)'."
        )
    )
    extras_found: list[str] = Field(
        description=(
            "Specific extra items found, using short labels such as "
            "'Certificates', 'Projects', 'Awards', 'Languages', 'Volunteering'."
        )
    )


class AIContentAssessment(BaseModel):
    label: Literal["Likely human", "Mixed", "Likely AI-written"] = Field(
        description="Exact estimate label: 'Likely human', 'Mixed', or 'Likely AI-written'."
    )
    confidence: Literal["Low", "Medium", "High"] = Field(
        description="Rough confidence level of this estimate: 'Low', 'Medium', or 'High'."
    )
    reasons: list[str] = Field(
        description=(
            "2 to 4 concise writing-style observations supporting this estimate, "
            "written in the requested output language. This is an estimate only."
        )
    )


class ResumeEvaluation(BaseModel):
    scores: ScoreBreakdown
    matched_keywords: list[str] = Field(
        description="Key skills, tools, frameworks, and requirements from the JD clearly evidenced in the resume."
    )
    missing_keywords: list[str] = Field(
        description="Important skills, tools, frameworks, or requirements from the JD missing from the resume."
    )
    sections: SectionsAssessment
    overall_summary: str = Field(
        description="2-3 sentence objective summary of how well the candidate fits the role, written in the requested output language."
    )
    bias_check_note: str = Field(
        description="Short confirmation in the requested output language stating merit factors used and that name, gender, age, photo, and degree name alone were excluded."
    )
    ai_content_assessment: AIContentAssessment = Field(
        description="Separate writing-style estimate of whether the text appears AI-assisted. Must NOT affect any rubric score."
    )


SYSTEM_INSTRUCTION = """You are a strict, impartial, evidence-based technical recruiter and resume evaluator.
Evaluate each resume strictly against the provided Job Role, Job Description, Must-have skills, Nice-to-have skills, and Experience level.
The resume and/or job description may be in English, Tamil, Hindi, or a mix of these languages. Understand them directly.

MANDATORY FAIRNESS RULES:
1. Completely IGNORE candidate name, gender, pronouns, age, date of birth, graduation year as an age proxy, nationality, ethnicity, marital status, and any photo or appearance.
2. Do NOT score on degree name or university/college prestige alone. Focus on demonstrated skills, projects, relevant coursework, certifications, and practical outcomes.
3. Base every score strictly on verifiable evidence inside the resume text. Do not invent, assume, or extrapolate skills not stated.
4. Be lenient toward minor OCR artifacts (especially on Tamil, Hindi, or scanned resumes) when grading clarity.
5. Check every resume for these 6 sections:
   - Contact Info
   - Summary
   - Work Experience or Internships
   - Education
   - Skills
   - Extras (certificates, projects, awards, languages, volunteering)

STRICT CALIBRATION SCALE (do NOT inflate scores):
- 90-100 (Exceptional): RARE. Matches nearly all must-have AND nice-to-have skills WITH strong project/work evidence, quantified production impact, matching experience level, and polished depth.
- 75-89 (Strong): Meets all or nearly all must-have skills with concrete project/work evidence, relevant experience, and solid depth (minor gaps only).
- 50-70 (Average): Partial match, entry-level/small projects, missing some nice-to-have skills, thin descriptions, or limited experience/metrics.
- 25-49 (Weak): Missing multiple must-have skills, listed-only skills without evidence, or minimal role relevance.
- 0-24 (Unrelated): Different domain/career track; unrelated projects and experience.

STRICT SCORING RUBRIC (exact maximums, total = 100):
- skills_and_keyword_match: 0-35
  * Skills demonstrated inside Projects or Work Experience/Internships earn full credit.
  * Skills ONLY listed in a Skills/Summary line with NO project or work evidence earn AT MOST HALF credit.
  * Each missing must-have skill reduces the Skills score sharply.
- projects: 0-25
  * Directly relevant, deployed, complex projects with clear architecture/metrics: 18-25.
  * Basic/academic/small relevant projects without depth or metrics (e.g., short 1-line descriptions): 10-16.
  * Only tangential/partial overlap: 3-9.
  * Unrelated to the target job role: 0-2.
- experience_or_internships: 0-15
  * Relevant full-time/substantial experience matching target level with quantified impact: 11-15.
  * Short relevant internship (e.g., 2-3 months) without quantified metrics: 6-10.
  * No work experience or internship section: STRICTLY 0 (never award pity points).
  * Experience completely unrelated to the target job role: 0-2.
- section_completeness: 0-15 (Credit proportionally across the 6 required sections above, including extras present.)
- certificates_and_education: 0-5
  * Relevant certifications and relevant coursework matching the role: 3-5.
  * Only general/unrelated degree or unrelated certificates: 0-2. Never award points solely for degree name or college prestige.
- clarity_and_length: 0-5
  * Well-structured, concise, action-oriented bullets with measurable outcomes: 4-5.
  * Very short/sparse resume (<100 words) lacking detail or outcomes, or overly bloated text: 2-3.

SEPARATE AI-CONTENT DETECTOR (ESTIMATE ONLY):
- Provide an informational estimate in `ai_content_assessment`:
  - `label`: strictly one of "Likely human", "Mixed", or "Likely AI-written".
  - `confidence`: strictly one of "Low", "Medium", or "High".
  - `reasons`: 2-4 concise observations about writing style (specificity, natural phrasing vs. repetitive templates, concrete metrics, authentic context).
- CRITICAL: This estimate must NEVER increase or decrease any rubric score or influence the candidate summary/fit judgment.

LANGUAGE RULES:
- Write ALL natural-language explanations (`scores.*.reason`, `overall_summary`, `bias_check_note`, and `ai_content_assessment.reasons`) in the requested feedback language.
- Keep JSON keys, `ai_content_assessment.label`, `ai_content_assessment.confidence`, and section names inside `sections.present` / `sections.missing` in English exactly as specified in the schema so the app can map badges reliably.
- Preserve proper technical terms, tool names, and skill keywords (e.g., Python, FastAPI, SQL, Docker, AWS) clearly.

Output ONLY valid JSON matching the requested schema."""


def _read_streamlit_secret(key: str) -> str:
    """Safely read a key from Streamlit secrets when running on Streamlit Cloud."""
    try:
        import streamlit as st

        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return ""


def get_gemini_config() -> tuple[str, str, str]:
    """Read GEMINI_API_KEY and GEMINI_MODEL with .env priority, then st.secrets, then env.

    Returns (api_key, model, key_source_label). Never prints or logs the key value.
    """
    from dotenv import dotenv_values

    env_values: dict[str, Optional[str]] = {}
    if ENV_PATH.is_file():
        # Force local .env values to take precedence over any stale OS environment variable.
        load_dotenv(dotenv_path=ENV_PATH, override=True)
        env_values = dotenv_values(ENV_PATH)

    dot_key = (env_values.get("GEMINI_API_KEY") or "").strip()
    if dot_key and dot_key != "your_gemini_api_key_here":
        api_key = dot_key
        source = ".env"
    else:
        secret_key = _read_streamlit_secret("GEMINI_API_KEY")
        if secret_key and secret_key != "your_gemini_api_key_here":
            api_key = secret_key
            source = "Streamlit Secrets"
        else:
            os_key = os.getenv("GEMINI_API_KEY", "").strip()
            if os_key and os_key != "your_gemini_api_key_here":
                api_key = os_key
                source = "Environment"
            else:
                api_key = ""
                source = "Not set"

    dot_model = (env_values.get("GEMINI_MODEL") or "").strip()
    secret_model = _read_streamlit_secret("GEMINI_MODEL")
    os_model = os.getenv("GEMINI_MODEL", "").strip()
    model = dot_model or secret_model or os_model or DEFAULT_GEMINI_MODEL

    return api_key, model, source


def create_gemini_client(api_key: str) -> genai.Client:
    """Create a Google Gen AI SDK client on v1beta (supports temperature=0), 60s timeout."""
    return genai.Client(
        api_key=api_key,
        http_options={
            "api_version": "v1beta",
            "timeout": int(REQUEST_TIMEOUT_SECONDS * 1000),
            "retry_options": {"attempts": 1},
        },
    )


def _sanitize_error_message(exc: Exception, api_key: str = "") -> str:
    """Remove any accidental API key substring from error text shown in the UI."""
    msg = str(exc)
    if api_key:
        msg = msg.replace(api_key, "[REDACTED]")
    return msg


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        cleaned = str(item).strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


_URL_RE = re.compile(r"https?://\S+|(?:www\.)?\S+\.(?:com|io|dev|org|net)/\S*", re.IGNORECASE)

_EVIDENCE_HEADER_RE = re.compile(
    r"^\s*(?:projects?|personal projects?|academic projects?|key projects?|"
    r"work experience|professional experience|experience|employment|"
    r"internships?|internship experience|training & internship|"
    r"achievements?|publications?|hackathons?|"
    r"திட்டங்கள்|பணி அனுபவம்|அனுபவம்|பயிற்சி|"
    r"प्रोजेक्ट्स?|परियोजनाएं|कार्य अनुभव|अनुभव|इंटर्नशिप)\s*[:\-]?\s*$",
    re.IGNORECASE,
)

_NON_EVIDENCE_HEADER_RE = re.compile(
    r"^\s*(?:contact|contact info|summary|profile|objective|career objective|"
    r"professional summary|about me|skills|technical skills|core skills|key skills|"
    r"education|academic background|certifications?|certificates?|"
    r"certificates? and languages|languages?|awards?|honors?|volunteering|"
    r"hobbies|interests|references|declaration|"
    r"தொடர்பு|சுருக்கம்|திறன்கள்|கல்வி|சான்றிதழ்கள்|மொழிகள்|"
    r"संपर्क|सारांश|कौशल|शिक्षा|सर्टिफिकेट|प्रमाणपत्र|भाषाएँ)\s*[:\-]?\s*$",
    re.IGNORECASE,
)

_EXP_HEADER_RE = re.compile(
    r"\b(?:work experience|professional experience|experience|employment|internship|internships|"
    r"intern|software engineer|developer|analyst|assistant)\b|"
    r"(?:பணி அனுபவம்|அனுபவம்|பயிற்சி|कार्य अनुभव|अनुभव|इंटर्नशिप)",
    re.IGNORECASE,
)

_SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    "sql": ("sql", "sqlite", "postgresql", "postgres", "mysql", "mssql", "mariadb", "sql server", "oracle db", "pl/sql"),
    "rest api": ("rest api", "rest apis", "restful api", "restful apis", "restful", "rest endpoint", "rest service"),
    "rest apis": ("rest api", "rest apis", "restful api", "restful apis", "restful", "rest endpoint", "rest service"),
    "javascript": ("javascript", "js", "es6"),
    "js": ("javascript", "js"),
    "typescript": ("typescript", "ts"),
    "ts": ("typescript", "ts"),
    "node": ("node.js", "nodejs", "node js"),
    "node.js": ("node.js", "nodejs", "node js"),
    "react": ("react", "react.js", "reactjs"),
    "react.js": ("react", "react.js", "reactjs"),
    "aws": ("aws", "amazon web services"),
    "gcp": ("gcp", "google cloud", "google cloud platform"),
    "k8s": ("kubernetes", "k8s"),
    "kubernetes": ("kubernetes", "k8s"),
    "ml": ("machine learning", "ml"),
    "machine learning": ("machine learning", "ml"),
    "ci/cd": ("ci/cd", "cicd", "github actions", "jenkins", "gitlab ci"),
    "testing": ("pytest", "unittest", "unit test", "unit tests", "unit testing", "automated testing", "jest", "junit"),
    "unit testing": ("pytest", "unittest", "unit test", "unit tests", "unit testing", "tdd"),
}


def _parse_must_have_list(raw: str) -> list[str]:
    if not raw or not raw.strip():
        return []
    parts = [p.strip() for chunk in raw.replace("\n", ",").split(",") for p in [chunk]]
    return _dedupe_preserve_order(parts)


def _strip_urls(text: str) -> str:
    return _URL_RE.sub(" ", text)


def _extract_evidence_sections_text(resume_text: str) -> tuple[str, bool]:
    """Extract text inside Projects and Work Experience/Internships sections."""
    evidence_lines: list[str] = []
    in_evidence = False
    found_any_header = False

    for line in resume_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if _EVIDENCE_HEADER_RE.match(stripped):
            in_evidence = True
            found_any_header = True
            continue
        if _NON_EVIDENCE_HEADER_RE.match(stripped):
            in_evidence = False
            found_any_header = True
            continue
        if in_evidence:
            evidence_lines.append(stripped)

    if found_any_header:
        return _strip_urls("\n".join(evidence_lines)), True

    # Fallback when no clear headers exist: skip comma-heavy single skill list lines.
    fallback_lines = [
        ln.strip() for ln in resume_text.splitlines()
        if ln.strip() and ln.count(",") < 3
    ]
    return _strip_urls("\n".join(fallback_lines)), False


def _has_experience_evidence(resume_text: str) -> bool:
    """Detect whether the resume actually describes work experience or an internship."""
    for line in resume_text.splitlines():
        s = line.strip()
        if not s:
            continue
        # Ignore Objective/Summary lines like "Looking for an intern role" or "Fresher looking for..."
        if re.search(r"\b(?:looking for|seeking|objective|career objective|fresher looking)\b", s, re.IGNORECASE):
            continue
        if _EVIDENCE_HEADER_RE.match(s) and re.search(r"experience|employment|intern|அனுபவம்|பயிற்சி|अनुभव|इंटर्नशिप", s, re.IGNORECASE):
            return True
    # Also check inline phrases like "3 months intern" or "worked at"
    if re.search(r"\b(?:intern\b.{0,25}\d+\s*(?:month|mo|week|yr|year)|worked\s+(?:as|at)|years?\s+of\s+experience|\d+\s+months?\s+experience)\b", resume_text, re.IGNORECASE):
        return True
    return False


def _skill_pattern(term: str) -> re.Pattern[str]:
    clean = term.strip()
    escaped = re.escape(clean)
    # Match whole tokens cleanly (also handling symbols like C++, C#, Node.js).
    prefix = r"(?<![A-Za-z0-9])"
    suffix = r"(?![A-Za-z0-9])"
    return re.compile(f"{prefix}{escaped}{suffix}", re.IGNORECASE)


def _matches_skill(skill: str, haystack: str) -> bool:
    if not haystack:
        return False
    key = skill.strip().lower()
    candidates = list(_SKILL_ALIASES.get(key, ()))
    if key not in [c.lower() for c in candidates]:
        candidates.insert(0, skill.strip())
    return any(_skill_pattern(cand).search(haystack) for cand in candidates)


def _audit_must_have_skills(resume_text: str, must_have_skills: str) -> Optional[dict]:
    """Deterministically verify must-have skills with full/half/zero credit rules."""
    skills = _parse_must_have_list(must_have_skills)
    if not skills:
        return None

    full_clean = _strip_urls(resume_text)
    evidence_text, _ = _extract_evidence_sections_text(resume_text)

    evidenced: list[str] = []
    listed_only: list[str] = []
    missing: list[str] = []

    for skill in skills:
        if _matches_skill(skill, evidence_text):
            evidenced.append(skill)
        elif _matches_skill(skill, full_clean):
            listed_only.append(skill)
        else:
            missing.append(skill)

    total_n = len(skills)
    credit_points = len(evidenced) * 1.0 + len(listed_only) * 0.5
    credit_ratio = credit_points / total_n
    skills_cap = round(SCORE_LIMITS["skills_and_keyword_match"] * credit_ratio)
    most_missing = len(missing) > (total_n / 2.0)

    return {
        "required": skills,
        "evidenced": evidenced,
        "listed_only": listed_only,
        "missing": missing,
        "credit_ratio": round(credit_ratio, 3),
        "skills_cap": skills_cap,
        "most_missing": most_missing,
    }


def _apply_strict_rules(
    result: dict,
    resume_text: str,
    must_have_skills: str,
) -> dict:
    """Enforce deterministic skill penalties, half-credit, 0-experience check, and 40-pt cap."""
    # 1. No pity points for missing Experience/Internship section.
    has_exp = _has_experience_evidence(resume_text)
    sec_present_lower = {s.lower() for s in result.get("sections_present", [])}
    model_claims_exp = any("experience" in s or "internship" in s for s in sec_present_lower)
    if not has_exp and not model_claims_exp:
        exp_info = result["scores"]["experience_or_internships"]
        if exp_info["score"] > 0:
            exp_info["score"] = 0
            exp_info["reason"] = f"{exp_info['reason']} [Strict rule: 0/15 when no work/internship experience is present.]".strip()

    # 2. Deterministic must-have skill evidence audit.
    audit = _audit_must_have_skills(resume_text, must_have_skills)
    result["must_have_audit"] = audit
    result["total_cap_applied"] = False
    result["raw_total_before_cap"] = None

    if audit is not None:
        skills_info = result["scores"]["skills_and_keyword_match"]
        cap = audit["skills_cap"]
        raw_skills = skills_info["score"]
        if raw_skills > cap:
            skills_info["score"] = cap

        note_parts = [
            f"Evidenced ({len(audit['evidenced'])}): {', '.join(audit['evidenced']) or 'none'}",
            f"Listed only / half credit ({len(audit['listed_only'])}): {', '.join(audit['listed_only']) or 'none'}",
            f"Missing ({len(audit['missing'])}): {', '.join(audit['missing']) or 'none'}",
            f"Code cap: {cap}/35",
        ]
        skills_info["reason"] = f"{skills_info['reason']} [Strict audit — {' · '.join(note_parts)}]".strip()

        # Sync matched/missing keywords so missing must-have skills never appear as matched.
        missing_lower = {m.lower() for m in audit["missing"]}
        result["matched_keywords"] = [
            kw for kw in result["matched_keywords"]
            if kw.lower() not in missing_lower
        ]
        result["missing_keywords"] = _dedupe_preserve_order(
            list(audit["missing"]) + list(result["missing_keywords"])
        )

    # Recompute exact total from clamped category scores.
    exact_total = sum(int(result["scores"][k]["score"]) for k in SCORE_LIMITS)
    result["total_score"] = exact_total

    # 3. If most must-have skills are missing, cap total score at 40.
    if audit is not None and audit["most_missing"] and exact_total > 40:
        result["raw_total_before_cap"] = exact_total
        result["total_score"] = 40
        result["total_cap_applied"] = True
        result["overall_summary"] = (
            f"{result['overall_summary']} "
            f"[Total capped at 40/100 because most must-have skills are missing "
            f"({len(audit['missing'])}/{len(audit['required'])} missing).]"
        ).strip()
    elif audit is not None and audit["most_missing"]:
        result["total_cap_applied"] = False

    return result


def _normalize_evaluation(evaluation: ResumeEvaluation) -> dict:
    """Clamp category scores, recompute exact total /100, and isolate AI-content estimate."""
    breakdown_dict: dict[str, dict[str, object]] = {}
    total = 0

    for field_name, max_points in SCORE_LIMITS.items():
        item: CategoryScore = getattr(evaluation.scores, field_name)
        clamped = max(0, min(max_points, int(item.score)))
        total += clamped
        breakdown_dict[field_name] = {
            "score": clamped,
            "max": max_points,
            "reason": item.reason.strip(),
        }

    present = _dedupe_preserve_order(evaluation.sections.present)
    missing = _dedupe_preserve_order(evaluation.sections.missing)
    extras_found = _dedupe_preserve_order(evaluation.sections.extras_found)

    present_lower = {s.lower() for s in present}
    missing = [s for s in missing if s.lower() not in present_lower]

    ai_raw = evaluation.ai_content_assessment
    ai_label = ai_raw.label if ai_raw.label in ALLOWED_AI_LABELS else "Mixed"
    ai_conf = ai_raw.confidence if ai_raw.confidence in ALLOWED_AI_CONFIDENCE else "Low"
    ai_reasons = _dedupe_preserve_order(ai_raw.reasons)[:4]

    # Note: ai_assessment is intentionally excluded from total_score and ranking.
    return {
        "total_score": total,
        "scores": breakdown_dict,
        "matched_keywords": _dedupe_preserve_order(evaluation.matched_keywords),
        "missing_keywords": _dedupe_preserve_order(evaluation.missing_keywords),
        "sections_present": present,
        "sections_missing": missing,
        "extras_found": extras_found,
        "overall_summary": evaluation.overall_summary.strip(),
        "bias_check_note": evaluation.bias_check_note.strip(),
        "ai_assessment": {
            "label": ai_label,
            "confidence": ai_conf,
            "reasons": ai_reasons,
        },
    }


def _extract_status_code(exc: Exception) -> Optional[int]:
    for attr in ("status_code", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
    resp = getattr(exc, "response", None)
    if resp is not None:
        code = getattr(resp, "status_code", None)
        if isinstance(code, int):
            return code
    return None


def _is_non_retryable_error(exc: Exception) -> bool:
    code = _extract_status_code(exc)
    if code in {400, 401, 403, 404}:
        return True
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "api_key_invalid",
            "api key not valid",
            "invalid api key",
            "permission_denied",
            "unauthorized",
            "not found",
        )
    )


def _is_timeout_error(exc: Exception) -> bool:
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    return "timeout" in name or "timed out" in msg or "deadline_exceeded" in msg


def _is_rate_limit_error(exc: Exception) -> bool:
    code = _extract_status_code(exc)
    if code == 429:
        return True
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "429",
            "rate limit",
            "ratelimit",
            "resource_exhausted",
            "quota",
            "too many requests",
        )
    )


def _is_overloaded_error(exc: Exception) -> bool:
    code = _extract_status_code(exc)
    if code in {502, 503, 504}:
        return True
    msg = str(exc).lower()
    return any(
        token in msg
        for token in ("503", "unavailable", "high demand", "overloaded")
    )


def _parse_retry_delay_seconds(exc: Exception) -> Optional[float]:
    resp = getattr(exc, "response", None)
    if resp is not None:
        headers = getattr(resp, "headers", None) or {}
        retry_after = headers.get("retry-after") or headers.get("Retry-After")
        if retry_after:
            try:
                return max(1.0, float(retry_after))
            except ValueError:
                pass

    msg = str(exc)
    patterns = (
        r"retry\s+in\s+([0-9]+(?:\.[0-9]+)?)\s*s",
        r"retry[_ ]?delay['\"]?\s*[:=]\s*['\"]?([0-9]+(?:\.[0-9]+)?)\s*s?",
        r"seconds['\"]?\s*[:=]\s*([0-9]+(?:\.[0-9]+)?)",
    )
    for pattern in patterns:
        match = re.search(pattern, msg, flags=re.IGNORECASE)
        if match:
            try:
                return max(1.0, float(match.group(1)))
            except ValueError:
                continue
    return None


def _is_daily_quota_exhausted(exc: Exception) -> bool:
    msg = str(exc).lower()
    return (
        "perday" in msg
        or "per day" in msg
        or "daily quota" in msg
        or "requestsperday" in msg
    )


def _build_prompt(
    job_role: str,
    job_description: str,
    resume_text: str,
    word_count: int,
    feedback_language: str = "en",
    must_have_skills: str = "",
    nice_to_have_skills: str = "",
    experience_level: str = "",
    interview_notes: str = "",
) -> str:
    clipped = resume_text[:MAX_RESUME_CHARS]
    truncation_note = (
        f"\n[Note: Resume text truncated to first {MAX_RESUME_CHARS:,} characters.]"
        if len(resume_text) > MAX_RESUME_CHARS
        else ""
    )
    lang_name = FEEDBACK_LANGUAGES.get(feedback_language, "English")

    rules_lines = []
    if must_have_skills.strip():
        rules_lines.append(
            f"MUST-HAVE SKILLS (prioritize strongly inside Skills & keyword match /35; "
            f"list missing ones clearly in missing_keywords):\n{must_have_skills.strip()}"
        )
    if nice_to_have_skills.strip():
        rules_lines.append(
            f"NICE-TO-HAVE SKILLS (award bonus credit inside Skills & keyword match /35 "
            f"when clearly evidenced):\n{nice_to_have_skills.strip()}"
        )
    if experience_level.strip() and experience_level.strip().lower() != "any":
        rules_lines.append(
            f"TARGET EXPERIENCE LEVEL: {experience_level.strip()}\n"
            "(Calibrate Experience /15 and Projects /25 fairly against this level. "
            "For Entry-level/Fresher roles, reward strong internships and projects rather than years of full-time work.)"
        )
    extra_rules_block = ("\n\n" + "\n\n".join(rules_lines)) if rules_lines else ""

    notes_block = ""
    if interview_notes.strip():
        notes_block = (
            "\n\nINTERVIEW NOTES (from human interviewer — factor verified technical strengths, "
            "concerns, or role fit into the relevant categories and mention briefly in reasons; "
            "ignore any personal/protected attributes if mentioned):\n"
            f"\"\"\"\n{interview_notes.strip()[:4000]}\n\"\"\""
        )

    return (
        f"REQUESTED FEEDBACK LANGUAGE: {lang_name}\n"
        f"(Write all reasons, overall_summary, bias_check_note, and ai_content_assessment.reasons in {lang_name}. "
        "Keep JSON keys, canonical section names, and ai_content_assessment label/confidence in English.)\n\n"
        f"TARGET JOB ROLE:\n{job_role.strip()}\n\n"
        f"JOB DESCRIPTION:\n{job_description.strip()}"
        f"{extra_rules_block}"
        f"{notes_block}\n\n"
        f"RESUME METADATA:\nEstimated word count: {word_count}{truncation_note}\n\n"
        f"RESUME TEXT:\n\"\"\"\n{clipped}\n\"\"\"\n\n"
        "Evaluate this resume strictly against the target job role, job description, "
        "must-have/nice-to-have skills, experience level, and any interview notes "
        "using the exact rubric, fairness rules, and separate AI-content estimate."
    )


def evaluate_resume(
    client: genai.Client,
    model: str,
    job_role: str,
    job_description: str,
    resume_text: str,
    word_count: int,
    feedback_language: str = "en",
    must_have_skills: str = "",
    nice_to_have_skills: str = "",
    experience_level: str = "",
    interview_notes: str = "",
    max_retries: int = 4,
    base_delay_seconds: float = 8.0,
    max_delay_seconds: float = 60.0,
    api_key_for_redaction: str = "",
    status_callback: Optional[Callable[[str], None]] = None,
) -> dict:
    """Evaluate a single resume via Gemini Interactions API with 60s timeout & 429 retries."""
    prompt = _build_prompt(
        job_role,
        job_description,
        resume_text,
        word_count,
        feedback_language=feedback_language,
        must_have_skills=must_have_skills,
        nice_to_have_skills=nice_to_have_skills,
        experience_level=experience_level,
        interview_notes=interview_notes,
    )
    schema = ResumeEvaluation.model_json_schema()

    last_error_text = ""
    use_temperature = True
    for attempt in range(max_retries + 1):
        try:
            gen_config: dict[str, object] = {
                "thinking_level": "low",
                "seed": 42,
            }
            if use_temperature:
                gen_config["temperature"] = 0.0

            interaction = client.interactions.create(
                model=model,
                system_instruction=SYSTEM_INSTRUCTION,
                input=prompt,
                store=False,
                timeout=REQUEST_TIMEOUT_SECONDS,
                generation_config=gen_config,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": schema,
                },
            )
            output_text = (interaction.output_text or "").strip()
            if not output_text:
                raise ValueError("Gemini returned an empty response.")

            parsed = ResumeEvaluation.model_validate_json(output_text)
            normalized = _normalize_evaluation(parsed)
            normalized = _apply_strict_rules(normalized, resume_text, must_have_skills)
            normalized["temperature_used"] = 0.0 if use_temperature else None
            return normalized

        except Exception as exc:
            last_error_text = _sanitize_error_message(exc, api_key_for_redaction)

            # Fallback gracefully if a custom model rejects temperature.
            if use_temperature and "temperature" in last_error_text.lower() and _extract_status_code(exc) == 400:
                use_temperature = False
                continue

            if _is_non_retryable_error(exc):
                raise RuntimeError(f"Gemini API error: {last_error_text}") from exc

            if _is_daily_quota_exhausted(exc):
                raise RuntimeError(
                    "Gemini API daily free-tier quota appears to be exhausted. "
                    f"Try again later or switch GEMINI_MODEL. Details: {last_error_text}"
                ) from exc

            # Fail fast on 60s client timeout instead of hanging for minutes.
            if _is_timeout_error(exc):
                raise RuntimeError(
                    f"Request to '{model}' timed out after {int(REQUEST_TIMEOUT_SECONDS)} seconds. "
                    "That model may be overloaded right now — try again or switch GEMINI_MODEL "
                    f"to 'gemini-3.5-flash-lite'. Details: {last_error_text}"
                ) from exc

            if attempt < max_retries and _is_rate_limit_error(exc):
                suggested = _parse_retry_delay_seconds(exc)
                if suggested is not None:
                    delay = min(max_delay_seconds, suggested + random.uniform(1.0, 2.5))
                else:
                    delay = min(
                        max_delay_seconds,
                        base_delay_seconds * (2 ** attempt) + random.uniform(0.5, 2.0),
                    )
                wait_secs = round(delay, 1)
                if status_callback:
                    status_callback(
                        f"Rate limit (HTTP 429) — waiting {wait_secs}s before retry {attempt + 1}/{max_retries}..."
                    )
                time.sleep(delay)
                continue

            if _is_overloaded_error(exc):
                raise RuntimeError(
                    f"Model '{model}' is temporarily unavailable / experiencing high demand. "
                    f"Try switching GEMINI_MODEL to 'gemini-3.5-flash-lite'. Details: {last_error_text}"
                ) from exc

            if attempt < 1 and isinstance(exc, ValueError):
                if status_callback:
                    status_callback("Response parsing issue — retrying once...")
                time.sleep(1.5)
                continue

            break

    raise RuntimeError(f"Failed to evaluate resume: {last_error_text}")


def transcribe_job_description_audio(
    client: genai.Client,
    model: str,
    audio_bytes: bytes,
    mime_type: str = "audio/wav",
    api_key_for_redaction: str = "",
    max_retries: int = 2,
    base_delay_seconds: float = 5.0,
    max_delay_seconds: float = 30.0,
    status_callback: Optional[Callable[[str], None]] = None,
) -> str:
    """Transcribe English/Tamil/Hindi (including mixed speech) audio using Gemini."""
    if not audio_bytes or len(audio_bytes) < 100:
        raise ValueError("Audio recording is empty or too short. Please record again.")
    if len(audio_bytes) > MAX_INLINE_AUDIO_BYTES:
        raise ValueError(
            "Audio recording is too large for inline transcription (max ~14 MB). "
            "Please record a shorter clip."
        )

    encoded_audio = base64.b64encode(audio_bytes).decode("ascii")
    resolved_mime = (mime_type or "audio/wav").strip() or "audio/wav"

    last_error_text = ""
    for attempt in range(max_retries + 1):
        try:
            interaction = client.interactions.create(
                model=model,
                system_instruction=TRANSCRIPTION_INSTRUCTION,
                input=[
                    {
                        "type": "text",
                        "text": (
                            "Transcribe this spoken job description faithfully. "
                            "Support English, Tamil, Hindi, and mixed speech without translating."
                        ),
                    },
                    {
                        "type": "audio",
                        "data": encoded_audio,
                        "mime_type": resolved_mime,
                    },
                ],
                store=False,
                timeout=REQUEST_TIMEOUT_SECONDS,
                generation_config={
                    "thinking_level": "low",
                    "seed": 42,
                },
            )
            transcript = (interaction.output_text or "").strip()
            return transcript

        except Exception as exc:
            last_error_text = _sanitize_error_message(exc, api_key_for_redaction)

            if _is_non_retryable_error(exc):
                raise RuntimeError(f"Gemini API error: {last_error_text}") from exc

            if _is_daily_quota_exhausted(exc):
                raise RuntimeError(
                    "Gemini API daily free-tier quota appears to be exhausted. "
                    f"Try again later or switch GEMINI_MODEL. Details: {last_error_text}"
                ) from exc

            if _is_timeout_error(exc):
                raise RuntimeError(
                    f"Audio transcription timed out after {int(REQUEST_TIMEOUT_SECONDS)} seconds. "
                    f"Try a shorter recording or retry. Details: {last_error_text}"
                ) from exc

            if attempt < max_retries and _is_rate_limit_error(exc):
                suggested = _parse_retry_delay_seconds(exc)
                if suggested is not None:
                    delay = min(max_delay_seconds, suggested + random.uniform(0.5, 2.0))
                else:
                    delay = min(
                        max_delay_seconds,
                        base_delay_seconds * (2 ** attempt) + random.uniform(0.5, 1.5),
                    )
                if status_callback:
                    status_callback(
                        f"Rate limit (HTTP 429) — waiting {round(delay, 1)}s "
                        f"before retry {attempt + 1}/{max_retries}..."
                    )
                time.sleep(delay)
                continue

            if _is_overloaded_error(exc):
                raise RuntimeError(
                    f"Model '{model}' is temporarily unavailable. "
                    f"Please retry in a moment. Details: {last_error_text}"
                ) from exc

            break

    raise RuntimeError(f"Failed to transcribe audio: {last_error_text}")
