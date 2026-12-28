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


SYSTEM_INSTRUCTION = """You are an impartial, expert technical recruiter and resume evaluator.
Evaluate each resume strictly against the provided Job Role and Job Description.
The resume and/or job description may be in English, Tamil, Hindi, or a mix of these languages. Understand them directly.

MANDATORY FAIRNESS RULES:
1. Completely IGNORE candidate name, gender, pronouns, age, date of birth, graduation year as an age proxy, nationality, ethnicity, marital status, and any photo or appearance.
2. Do NOT score on degree name or university/college prestige alone. Focus on demonstrated skills, projects, relevant coursework, certifications, and practical outcomes.
3. Base every score strictly on verifiable evidence inside the resume text. Do not invent or assume skills not stated.
4. Be lenient toward minor OCR artifacts (especially on Tamil, Hindi, or scanned resumes) when grading clarity.
5. Check every resume for these 6 sections:
   - Contact Info
   - Summary
   - Work Experience or Internships
   - Education
   - Skills
   - Extras (certificates, projects, awards, languages, volunteering)

SCORING RUBRIC (exact maximums, total = 100):
- skills_and_keyword_match: 0-35 (Semantic and direct alignment with required/preferred skills, tools, and domain keywords in the JD.)
- projects: 0-25 (Relevance to the role, technical depth, complexity, ownership, and measurable results.)
- experience_or_internships: 0-15 (Relevant roles, internships, depth of responsibility, and quantified impact.)
- section_completeness: 0-15 (Credit proportionally across the 6 required sections above, including extras present.)
- certificates_and_education: 0-5 (Relevant certifications, hands-on training, and relevant coursework. Never award points solely for a degree title or famous school.)
- clarity_and_length: 0-5 (Readable organization, concise bullet points, action verbs, low fluff, and appropriate length.)

SEPARATE AI-CONTENT DETECTOR (ESTIMATE ONLY):
- Provide an informational estimate in `ai_content_assessment`:
  - `label`: strictly one of "Likely human", "Mixed", or "Likely AI-written".
  - `confidence`: strictly one of "Low", "Medium", or "High".
  - `reasons`: 2-4 concise observations about writing style (e.g., specificity of details, natural phrasing vs. repetitive buzzwords/templates, uniform bullet cadence, authentic imperfections, concrete metrics or personal context).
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
    """Create a Google Gen AI SDK client with a strict 60s timeout and no hidden retries."""
    return genai.Client(
        api_key=api_key,
        http_options={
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
    for attempt in range(max_retries + 1):
        try:
            interaction = client.interactions.create(
                model=model,
                system_instruction=SYSTEM_INSTRUCTION,
                input=prompt,
                store=False,
                timeout=REQUEST_TIMEOUT_SECONDS,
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
            last_error_text = _sanitize_error_message(exc, api_key_for_redaction)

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
