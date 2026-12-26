"""Gemini API resume evaluation using the official google-genai SDK."""

from __future__ import annotations

import os
import random
import re
import time
from typing import Callable, Optional

from dotenv import load_dotenv
from google import genai
from pydantic import BaseModel, Field

load_dotenv()

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"

SCORE_LIMITS: dict[str, int] = {
    "skills_and_keyword_match": 35,
    "projects": 25,
    "experience_or_internships": 15,
    "section_completeness": 15,
    "certificates_and_education": 5,
    "clarity_and_length": 5,
}

REQUIRED_SECTIONS: tuple[str, ...] = (
    "Contact Info",
    "Summary",
    "Work Experience or Internships",
    "Education",
    "Skills",
    "Extras (certificates, projects, awards, languages, volunteering)",
)

MAX_RESUME_CHARS = 30_000


class CategoryScore(BaseModel):
    score: int = Field(description="Integer score within the allowed rubric range.")
    reason: str = Field(description="Concise 1-2 sentence evidence-based reason for this score.")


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
            "List of detected sections chosen from: 'Contact Info', 'Summary', "
            "'Work Experience or Internships', 'Education', 'Skills', "
            "'Extras (certificates, projects, awards, languages, volunteering)'."
        )
    )
    missing: list[str] = Field(
        description=(
            "List of missing sections chosen from: 'Contact Info', 'Summary', "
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


class ResumeEvaluation(BaseModel):
    scores: ScoreBreakdown
    matched_keywords: list[str] = Field(
        description="Key skills, tools, frameworks, and requirements from the Job Description clearly evidenced in the resume."
    )
    missing_keywords: list[str] = Field(
        description="Important skills, tools, frameworks, or requirements from the Job Description missing from the resume."
    )
    sections: SectionsAssessment
    overall_summary: str = Field(
        description="2-3 sentence objective summary of how well the candidate fits the target role."
    )
    bias_check_note: str = Field(
        description="Short confirmation stating what merit factors drove the score and that name, gender, age, photo, and degree name alone were excluded."
    )


SYSTEM_INSTRUCTION = """You are an impartial, expert technical recruiter and resume evaluator.
Evaluate each resume strictly against the provided Job Role and Job Description.

MANDATORY FAIRNESS RULES:
1. Completely IGNORE candidate name, gender, pronouns, age, date of birth, graduation year as an age proxy, nationality, ethnicity, marital status, and any photo or appearance.
2. Do NOT score on degree name or university/college prestige alone. Focus on demonstrated skills, projects, relevant coursework, certifications, and practical outcomes.
3. Base every score strictly on verifiable evidence inside the resume text. Do not invent or assume skills not stated.
4. Be lenient toward minor OCR artifacts (e.g., stray spacing or slight character glitches from scanned PDFs/images) when grading clarity.
5. Check every resume for these 6 sections:
   - Contact Info
   - Summary
   - Work Experience or Internships
   - Education
   - Skills
   - Extras (certificates, projects, awards, languages, volunteering)

SCORING RUBRIC (exact maximums, total = 100):
- skills_and_keyword_match: 0-35 (Direct and strong semantic alignment with required/preferred skills, tools, and domain keywords in the JD.)
- projects: 0-25 (Relevance to the role, technical depth, architecture/problem-solving complexity, ownership, and measurable results.)
- experience_or_internships: 0-15 (Relevant roles, internships, duration/depth of responsibility, and quantified impact.)
- section_completeness: 0-15 (Award credit proportionally across the 6 required sections above, including extras present.)
- certificates_and_education: 0-5 (Relevant certifications, hands-on training, and relevant coursework/academic preparation. Never award points solely for having a particular degree title or famous school.)
- clarity_and_length: 0-5 (Readable organization, concise bullet points, strong action verbs, low fluff, and appropriate length for the candidate's experience level.)

Output ONLY valid JSON matching the requested schema. Give a clear, concise, evidence-based reason for each of the 6 scores."""


def get_gemini_config() -> tuple[str, str]:
    """Read GEMINI_API_KEY and GEMINI_MODEL from environment (.env)."""
    load_dotenv(override=False)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_GEMINI_MODEL
    return api_key, model


def create_gemini_client(api_key: str) -> genai.Client:
    """Create a Google Gen AI SDK client."""
    return genai.Client(api_key=api_key)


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


def _normalize_evaluation(evaluation: ResumeEvaluation) -> dict:
    """Clamp category scores, recompute exact total /100, and clean lists."""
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

    # Ensure sections don't appear in both present and missing.
    present_lower = {s.lower() for s in present}
    missing = [s for s in missing if s.lower() not in present_lower]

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


def _is_non_retryable_auth_error(exc: Exception) -> bool:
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
        )
    )


def _is_rate_limit_or_transient_error(exc: Exception) -> bool:
    code = _extract_status_code(exc)
    if code in {429, 500, 502, 503, 504}:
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
            "503",
            "unavailable",
            "overloaded",
            "deadline_exceeded",
            "timeout",
            "temporarily",
        )
    )


def _parse_retry_delay_seconds(exc: Exception) -> Optional[float]:
    """Read Retry-After header or retry delay hint from a Gemini error message."""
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
    """Detect daily quota exhaustion so we don't retry indefinitely."""
    msg = str(exc).lower()
    return (
        "perday" in msg
        or "per day" in msg
        or "daily quota" in msg
        or "requestsperday" in msg
    )


def _build_prompt(job_role: str, job_description: str, resume_text: str, word_count: int) -> str:
    clipped = resume_text[:MAX_RESUME_CHARS]
    truncation_note = (
        f"\n[Note: Resume text truncated to first {MAX_RESUME_CHARS:,} characters.]"
        if len(resume_text) > MAX_RESUME_CHARS
        else ""
    )
    return (
        f"TARGET JOB ROLE:\n{job_role.strip()}\n\n"
        f"JOB DESCRIPTION:\n{job_description.strip()}\n\n"
        f"RESUME METADATA:\nEstimated word count: {word_count}{truncation_note}\n\n"
        f"RESUME TEXT:\n\"\"\"\n{clipped}\n\"\"\"\n\n"
        "Evaluate this resume strictly against the target job role and job description "
        "using the exact rubric and fairness rules."
    )


def evaluate_resume(
    client: genai.Client,
    model: str,
    job_role: str,
    job_description: str,
    resume_text: str,
    word_count: int,
    max_retries: int = 5,
    base_delay_seconds: float = 8.0,
    max_delay_seconds: float = 90.0,
    status_callback: Optional[Callable[[str], None]] = None,
) -> dict:
    """Evaluate a single resume via Gemini Interactions API with rate-limit retries."""
    prompt = _build_prompt(job_role, job_description, resume_text, word_count)
    schema = ResumeEvaluation.model_json_schema()

    last_error: Optional[Exception] = None
    for attempt in range(max_retries + 1):
        try:
            interaction = client.interactions.create(
                model=model,
                system_instruction=SYSTEM_INSTRUCTION,
                input=prompt,
                store=False,
                generation_config={
                    "thinking_level": "low",
                    "seed": 42,
                },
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
            return _normalize_evaluation(parsed)

        except Exception as exc:
            last_error = exc

            if _is_non_retryable_auth_error(exc):
                raise RuntimeError(f"Gemini API error (not retryable): {exc}") from exc

            if _is_daily_quota_exhausted(exc):
                raise RuntimeError(
                    "Gemini API daily free-tier quota appears to be exhausted. "
                    f"Try again later or switch GEMINI_MODEL in .env. Details: {exc}"
                ) from exc

            if attempt < max_retries and _is_rate_limit_or_transient_error(exc):
                suggested = _parse_retry_delay_seconds(exc)
                if suggested is not None:
                    delay = min(max_delay_seconds, suggested + random.uniform(1.0, 3.0))
                else:
                    delay = min(
                        max_delay_seconds,
                        base_delay_seconds * (2 ** attempt) + random.uniform(0.5, 2.5),
                    )
                wait_secs = round(delay, 1)
                if status_callback:
                    status_callback(
                        f"Rate limit or temporary API limit hit — waiting {wait_secs}s "
                        f"before retry {attempt + 1}/{max_retries}..."
                    )
                time.sleep(delay)
                continue

            # Retry once on malformed JSON / transient parsing issue.
            if attempt < 1 and isinstance(exc, ValueError):
                if status_callback:
                    status_callback("Response parsing issue — retrying once...")
                time.sleep(1.5)
                continue

            break

    raise RuntimeError(f"Failed to evaluate resume after retries: {last_error}") from last_error
