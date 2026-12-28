"""Streamlit web application for fair, multi-language resume ranking."""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any

import pandas as pd
import streamlit as st

from evaluator import (
    DEFAULT_GEMINI_MODEL,
    MAX_INLINE_AUDIO_BYTES,
    REQUEST_TIMEOUT_SECONDS,
    SCORE_LIMITS,
    create_gemini_client,
    evaluate_resume,
    get_gemini_config,
    transcribe_job_description_audio,
)
from extractor import (
    extract_resume_text,
    get_available_ocr_languages,
    is_tesseract_available,
)
from fairness import redact_pii, run_bias_check
from i18n import LANGUAGES, ai_confidence_text, ai_label_text, t

MAX_RESUMES = 10
CATEGORY_KEYS: list[str] = list(SCORE_LIMITS.keys())

AI_BADGE_COLORS: dict[str, str] = {
    "Likely human": "green",
    "Mixed": "orange",
    "Likely AI-written": "red",
}

REVIEW_OPTIONS = ("Unreviewed", "Shortlist", "Hold", "Reject")
REVIEW_BADGE_COLORS: dict[str, str] = {
    "Unreviewed": "gray",
    "Shortlist": "green",
    "Hold": "orange",
    "Reject": "red",
}

EXP_LEVEL_KEYS: dict[str, str] = {
    "Any": "exp_any",
    "Entry-level (0-1 yr)": "exp_entry",
    "Junior (1-3 yrs)": "exp_junior",
    "Mid-level (3-5 yrs)": "exp_mid",
    "Senior (5+ yrs)": "exp_senior",
}

st.set_page_config(
    page_title="Resume Ranker",
    page_icon=":material/description:",
    layout="wide",
)


def _cat_label(lang: str, key: str) -> str:
    return t(lang, f"cat_{key}")


def _ai_badge_markdown(lang: str, canonical_label: str) -> str:
    color = AI_BADGE_COLORS.get(canonical_label, "gray")
    return f":{color}-badge[{ai_label_text(lang, canonical_label)}]"


def _review_label(lang: str, canonical: str) -> str:
    mapping = {
        "Unreviewed": "review_unreviewed",
        "Shortlist": "review_shortlist",
        "Hold": "review_hold",
        "Reject": "review_reject",
    }
    return t(lang, mapping.get(canonical, "review_unreviewed"))


def _review_badge_markdown(lang: str, canonical: str) -> str:
    color = REVIEW_BADGE_COLORS.get(canonical, "gray")
    return f":{color}-badge[{_review_label(lang, canonical)}]"


def _format_delta(delta: int | None) -> str:
    if delta is None:
        return "—"
    if delta > 0:
        return f"+{delta}"
    return str(delta)


def _render_badges(items: list[str], color: str, empty_text: str) -> None:
    if not items:
        st.caption(empty_text)
        return
    badges = " ".join(
        f":{color}-badge[{str(item).replace('[', '(').replace(']', ')')}]"
        for item in items
    )
    st.markdown(badges)


def _short_label(name: str, limit: int = 24) -> str:
    return name if len(name) <= limit else f"{name[:limit - 1]}…"


def _parse_skill_list(raw: str) -> list[str]:
    parts = [p.strip() for chunk in raw.replace("\n", ",").split(",") for p in [chunk]]
    seen: set[str] = set()
    out: list[str] = []
    for p in parts:
        if p and p.lower() not in seen:
            seen.add(p.lower())
            out.append(p)
    return out


def _build_ranked_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort valid resumes descending by score. AI-content estimate and review NEVER auto-rank."""
    valid = [r for r in results if not r.get("error")]
    failed = [r for r in results if r.get("error")]

    valid.sort(
        key=lambda r: (
            r["total_score"],
            r["scores"]["skills_and_keyword_match"]["score"],
            r["scores"]["projects"]["score"],
        ),
        reverse=True,
    )

    ranked: list[dict[str, Any]] = []
    for idx, item in enumerate(valid, start=1):
        entry = dict(item)
        entry["rank"] = idx
        ranked.append(entry)

    for item in failed:
        entry = dict(item)
        entry["rank"] = None
        ranked.append(entry)

    return ranked


def _append_audit_entry(
    run_type: str,
    job_rules: dict[str, Any],
    model: str,
    feedback_lang: str,
    redact_enabled: bool,
    ranked: list[dict[str, Any]],
    bias_check: dict[str, Any],
    interview_notes_map: dict[str, str],
    human_reviews_map: dict[str, str],
) -> None:
    """Append a run record strictly to the current user's session audit log."""
    now_utc = datetime.now(timezone.utc)
    candidates_snapshot: list[dict[str, Any]] = []
    for r in ranked:
        cid = r.get("candidate_id", r["filename"])
        if r.get("error"):
            candidates_snapshot.append(
                {
                    "candidate_id": cid,
                    "filename": r["filename"],
                    "status": "Failed",
                    "error": r["error"],
                    "human_review": human_reviews_map.get(cid, "Unreviewed"),
                }
            )
            continue

        old_score = r.get("previous_total_score")
        new_score = r["total_score"]
        candidates_snapshot.append(
            {
                "candidate_id": cid,
                "filename": r["filename"],
                "status": "Scored",
                "rank": r["rank"],
                "old_score": old_score,
                "new_score": new_score,
                "score_delta": (new_score - old_score) if old_score is not None else None,
                "category_scores": {k: r["scores"][k]["score"] for k in CATEGORY_KEYS},
                "category_reasons": {k: r["scores"][k]["reason"] for k in CATEGORY_KEYS},
                "matched_keywords": r["matched_keywords"],
                "missing_keywords": r["missing_keywords"],
                "sections_present": r["sections_present"],
                "sections_missing": r["sections_missing"],
                "ai_content_estimate": r.get("ai_assessment", {}),
                "redaction_counts": r.get("redaction_counts", {}),
                "interview_notes": interview_notes_map.get(cid, ""),
                "human_review": human_reviews_map.get(cid, "Unreviewed"),
            }
        )

    entry = {
        "run_id": str(uuid.uuid4())[:8],
        "timestamp_utc": now_utc.isoformat(),
        "run_type": run_type,
        "model": model,
        "timeout_seconds": int(REQUEST_TIMEOUT_SECONDS),
        "feedback_language": feedback_lang,
        "privacy_redaction_enabled": redact_enabled,
        "job_rules": job_rules,
        "bias_check": bias_check,
        "candidates": candidates_snapshot,
    }
    log: list[dict[str, Any]] = st.session_state.setdefault("audit_log", [])
    log.append(entry)


def _build_audit_csv_bytes(audit_log: list[dict[str, Any]]) -> bytes:
    """Flatten the session audit log into CSV bytes for download."""
    rows: list[dict[str, Any]] = []
    for run in audit_log:
        rules = run.get("job_rules", {})
        bias = run.get("bias_check", {})
        for cand in run.get("candidates", []):
            row: dict[str, Any] = {
                "Run ID": run["run_id"],
                "Timestamp (UTC)": run["timestamp_utc"],
                "Run Type": run["run_type"],
                "Model": run["model"],
                "Feedback Language": run["feedback_language"],
                "Privacy Redaction": run["privacy_redaction_enabled"],
                "Job Role": rules.get("job_role", ""),
                "Must-have Skills": ", ".join(rules.get("must_have_skills", [])),
                "Nice-to-have Skills": ", ".join(rules.get("nice_to_have_skills", [])),
                "Experience Level": rules.get("experience_level", ""),
                "Bias Check Status": bias.get("status", ""),
                "Bias Flag Count": bias.get("flag_count", 0),
                "File Name": cand.get("filename", ""),
                "Status": cand.get("status", ""),
                "Rank": cand.get("rank", ""),
                "Old Score (/100)": "" if cand.get("old_score") is None else cand.get("old_score"),
                "New Score (/100)": "" if cand.get("new_score") is None else cand.get("new_score"),
                "Score Delta": "" if cand.get("score_delta") is None else cand.get("score_delta"),
                "Human Review (Manual)": cand.get("human_review", "Unreviewed"),
                "Interview Notes": cand.get("interview_notes", ""),
                "Error": cand.get("error", ""),
            }
            scores = cand.get("category_scores", {})
            reasons = cand.get("category_reasons", {})
            for key in CATEGORY_KEYS:
                row[f"{_cat_label('en', key)} (/{SCORE_LIMITS[key]})"] = scores.get(key, "")
            for key in CATEGORY_KEYS:
                row[f"{_cat_label('en', key)} Reason"] = reasons.get(key, "")
            rows.append(row)
    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8-sig")


def _build_comparison_chart_spec(
    ranked_valid: list[dict[str, Any]],
    lang: str,
    mode: str,
) -> dict[str, Any]:
    """Build an Apache ECharts option dict comparing scored resumes."""
    names = [f"#{r['rank']} {_short_label(r['filename'], 20)}" for r in ranked_valid]
    has_old = any(r.get("previous_total_score") is not None for r in ranked_valid)

    if mode == "total":
        series: list[dict[str, Any]] = []
        if has_old:
            series.append(
                {
                    "name": t(lang, "col_old_score"),
                    "type": "bar",
                    "barMaxWidth": 36,
                    "data": [
                        r.get("previous_total_score") if r.get("previous_total_score") is not None else r["total_score"]
                        for r in ranked_valid
                    ],
                }
            )
        series.append(
            {
                "name": t(lang, "col_total"),
                "type": "bar",
                "barMaxWidth": 36 if has_old else 52,
                "label": {"show": True, "position": "top", "formatter": "{c}/100"},
                "data": [
                    {"value": r["total_score"], "itemStyle": {"borderRadius": [6, 6, 0, 0]}}
                    for r in ranked_valid
                ],
            }
        )
        return {
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
            "legend": {"top": 0} if has_old else {"show": False},
            "grid": {
                "left": "3%",
                "right": "4%",
                "bottom": "14%",
                "top": "14%" if has_old else "10%",
                "containLabel": True,
            },
            "xAxis": {
                "type": "category",
                "data": names,
                "axisLabel": {"interval": 0, "rotate": 18 if len(names) > 4 else 0},
            },
            "yAxis": {"type": "value", "min": 0, "max": 100, "name": t(lang, "chart_y_axis")},
            "series": series,
        }

    # Stacked category breakdown
    stack_series = [
        {
            "name": _cat_label(lang, key),
            "type": "bar",
            "stack": "total",
            "barMaxWidth": 52,
            "emphasis": {"focus": "series"},
            "data": [r["scores"][key]["score"] for r in ranked_valid],
        }
        for key in CATEGORY_KEYS
    ]
    return {
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "legend": {"top": 0, "type": "scroll"},
        "grid": {"left": "3%", "right": "4%", "bottom": "14%", "top": "16%", "containLabel": True},
        "xAxis": {
            "type": "category",
            "data": names,
            "axisLabel": {"interval": 0, "rotate": 18 if len(names) > 4 else 0},
        },
        "yAxis": {"type": "value", "min": 0, "max": 100, "name": t(lang, "chart_y_axis")},
        "series": stack_series,
    }


def _build_display_dataframe(
    ranked: list[dict[str, Any]],
    lang: str,
    human_reviews: dict[str, str],
) -> pd.DataFrame:
    """Create the ranked summary table shown on screen."""
    rows: list[dict[str, Any]] = []
    for r in ranked:
        cid = r.get("candidate_id", r["filename"])
        review = _review_label(lang, human_reviews.get(cid, "Unreviewed"))
        if r.get("error"):
            rows.append(
                {
                    t(lang, "col_rank"): "—",
                    t(lang, "col_file"): r["filename"],
                    t(lang, "col_total"): None,
                    t(lang, "col_old_score"): None,
                    t(lang, "col_delta"): "—",
                    t(lang, "col_review"): review,
                    t(lang, "col_skills"): None,
                    t(lang, "col_projects"): None,
                    t(lang, "col_exp"): None,
                    t(lang, "col_sections"): None,
                    t(lang, "col_edu"): None,
                    t(lang, "col_clarity"): None,
                    t(lang, "col_ai_est"): "—",
                    t(lang, "col_extraction"): r.get("method", "Error"),
                    t(lang, "col_status"): f"{t(lang, 'status_failed')}: {r['error'][:50]}",
                }
            )
            continue

        s = r["scores"]
        old = r.get("previous_total_score")
        delta = (r["total_score"] - old) if old is not None else None
        ai = r.get("ai_assessment", {})
        ai_txt = ai_label_text(lang, ai.get("label", "")) if ai else "—"
        rows.append(
            {
                t(lang, "col_rank"): f"#{r['rank']}",
                t(lang, "col_file"): r["filename"],
                t(lang, "col_total"): r["total_score"],
                t(lang, "col_old_score"): old,
                t(lang, "col_delta"): _format_delta(delta),
                t(lang, "col_review"): review,
                t(lang, "col_skills"): s["skills_and_keyword_match"]["score"],
                t(lang, "col_projects"): s["projects"]["score"],
                t(lang, "col_exp"): s["experience_or_internships"]["score"],
                t(lang, "col_sections"): s["section_completeness"]["score"],
                t(lang, "col_edu"): s["certificates_and_education"]["score"],
                t(lang, "col_clarity"): s["clarity_and_length"]["score"],
                t(lang, "col_ai_est"): ai_txt,
                t(lang, "col_extraction"): r["method"],
                t(lang, "col_status"): t(lang, "status_best") if r["rank"] == 1 else t(lang, "status_scored"),
            }
        )
    return pd.DataFrame(rows)


def _build_export_dataframe(
    ranked: list[dict[str, Any]],
    meta: dict[str, Any],
    interview_notes: dict[str, str],
    human_reviews: dict[str, str],
    bias_check: dict[str, Any],
) -> pd.DataFrame:
    """Create the flat English-header DataFrame used for CSV export."""
    rules = meta.get("job_rules", {})
    rows: list[dict[str, Any]] = []
    for r in ranked:
        cid = r.get("candidate_id", r["filename"])
        review = human_reviews.get(cid, "Unreviewed")
        notes = interview_notes.get(cid, "")
        if r.get("error"):
            rows.append(
                {
                    "Rank": "",
                    "File Name": r["filename"],
                    "Status": "Failed",
                    "New Score (/100)": "",
                    "Old Score (/100)": "",
                    "Score Delta": "",
                    "Human Review (Manual)": review,
                    "Interview Notes": notes,
                    **{f"{_cat_label('en', k)} (/{SCORE_LIMITS[k]})": "" for k in CATEGORY_KEYS},
                    **{f"{_cat_label('en', k)} Reason": "" for k in CATEGORY_KEYS},
                    "Matched Keywords": "",
                    "Missing Keywords": "",
                    "Present Sections": "",
                    "Missing Sections": "",
                    "Extras Found": "",
                    "Must-have Skills Rule": ", ".join(rules.get("must_have_skills", [])),
                    "Nice-to-have Skills Rule": ", ".join(rules.get("nice_to_have_skills", [])),
                    "Experience Level Rule": rules.get("experience_level", ""),
                    "Privacy Redaction Enabled": meta.get("redact_enabled", True),
                    "Bias Check Status": bias_check.get("status", "ok"),
                    "AI Estimate (Does Not Affect Score)": "",
                    "AI Confidence (Estimate Only)": "",
                    "AI Estimate Reasons": "",
                    "Overall Summary": "",
                    "Bias Check Note": "",
                    "Extraction Method": r.get("method", ""),
                    "Word Count": r.get("word_count", 0),
                    "Error": r["error"],
                }
            )
            continue

        old = r.get("previous_total_score")
        delta = (r["total_score"] - old) if old is not None else ""
        ai = r.get("ai_assessment", {})
        row: dict[str, Any] = {
            "Rank": r["rank"],
            "File Name": r["filename"],
            "Status": "Scored",
            "New Score (/100)": r["total_score"],
            "Old Score (/100)": "" if old is None else old,
            "Score Delta": delta,
            "Human Review (Manual)": review,
            "Interview Notes": notes,
        }
        for key in CATEGORY_KEYS:
            row[f"{_cat_label('en', key)} (/{SCORE_LIMITS[key]})"] = r["scores"][key]["score"]
        for key in CATEGORY_KEYS:
            row[f"{_cat_label('en', key)} Reason"] = r["scores"][key]["reason"]

        row.update(
            {
                "Matched Keywords": ", ".join(r["matched_keywords"]),
                "Missing Keywords": ", ".join(r["missing_keywords"]),
                "Present Sections": ", ".join(r["sections_present"]),
                "Missing Sections": ", ".join(r["sections_missing"]),
                "Extras Found": ", ".join(r["extras_found"]),
                "Must-have Skills Rule": ", ".join(rules.get("must_have_skills", [])),
                "Nice-to-have Skills Rule": ", ".join(rules.get("nice_to_have_skills", [])),
                "Experience Level Rule": rules.get("experience_level", ""),
                "Privacy Redaction Enabled": meta.get("redact_enabled", True),
                "Bias Check Status": bias_check.get("status", "ok"),
                "AI Estimate (Does Not Affect Score)": ai.get("label", ""),
                "AI Confidence (Estimate Only)": ai.get("confidence", ""),
                "AI Estimate Reasons": " | ".join(ai.get("reasons", [])),
                "Must-have Evidenced": ", ".join((r.get("must_have_audit") or {}).get("evidenced", [])),
                "Must-have Listed Only (Half Credit)": ", ".join((r.get("must_have_audit") or {}).get("listed_only", [])),
                "Must-have Missing": ", ".join((r.get("must_have_audit") or {}).get("missing", [])),
                "Total Capped at 40": bool(r.get("total_cap_applied", False)),
                "Temperature Used": r.get("temperature_used"),
                "Overall Summary": r["overall_summary"],
                "Bias Check Note": r["bias_check_note"],
                "Extraction Method": r["method"],
                "Word Count": r["word_count"],
                "Error": "",
            }
        )
        rows.append(row)

    return pd.DataFrame(rows)


def _build_ats_json_payload(
    ranked: list[dict[str, Any]],
    meta: dict[str, Any],
    interview_notes: dict[str, str],
    human_reviews: dict[str, str],
    bias_check: dict[str, Any],
) -> dict[str, Any]:
    """Build a structured, ATS-ready JSON export payload (no API keys included)."""
    candidates: list[dict[str, Any]] = []
    for r in ranked:
        cid = r.get("candidate_id", r["filename"])
        if r.get("error"):
            candidates.append(
                {
                    "candidate_id": cid,
                    "file_name": r["filename"],
                    "status": "failed",
                    "error": r["error"],
                    "human_review_decision": human_reviews.get(cid, "Unreviewed"),
                    "interview_notes": interview_notes.get(cid, ""),
                    "extraction_meta": {
                        "method": r.get("method", ""),
                        "page_count": r.get("page_count", 0),
                        "ocr_pages": r.get("ocr_pages", 0),
                        "word_count": r.get("word_count", 0),
                    },
                }
            )
            continue

        old = r.get("previous_total_score")
        candidates.append(
            {
                "candidate_id": cid,
                "file_name": r["filename"],
                "status": "scored",
                "rank": r["rank"],
                "previous_rank": r.get("previous_rank"),
                "score": r["total_score"],
                "previous_score": old,
                "score_delta": (r["total_score"] - old) if old is not None else None,
                "score_scale": 100,
                "category_scores": {
                    key: {
                        "score": r["scores"][key]["score"],
                        "max": r["scores"][key]["max"],
                        "reason": r["scores"][key]["reason"],
                    }
                    for key in CATEGORY_KEYS
                },
                "matched_keywords": r["matched_keywords"],
                "missing_keywords": r["missing_keywords"],
                "sections_present": r["sections_present"],
                "sections_missing": r["sections_missing"],
                "extras_found": r["extras_found"],
                "overall_summary": r["overall_summary"],
                "human_review_decision": human_reviews.get(cid, "Unreviewed"),
                "human_review_is_manual": True,
                "interview_notes": interview_notes.get(cid, ""),
                "ai_content_estimate": {
                    **r.get("ai_assessment", {}),
                    "estimate_only": True,
                    "affects_score_or_rank": False,
                },
                "fairness": {
                    "redaction_enabled": meta.get("redact_enabled", True),
                    "redaction_counts": r.get("redaction_counts", {}),
                    "bias_check_note": r.get("bias_check_note", ""),
                },
                "must_have_audit": r.get("must_have_audit"),
                "total_cap_applied": bool(r.get("total_cap_applied", False)),
                "raw_total_before_cap": r.get("raw_total_before_cap"),
                "temperature_used": r.get("temperature_used"),
                "extraction_meta": {
                    "method": r.get("method", ""),
                    "page_count": r.get("page_count", 1),
                    "ocr_pages": r.get("ocr_pages", 0),
                    "word_count": r.get("word_count", 0),
                },
            }
        )

    return {
        "schema_version": "1.0",
        "source": "Resume Ranker",
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "storage_mode": "session_only_no_database",
        "model": meta.get("model", ""),
        "feedback_language": meta.get("feedback_lang", "en"),
        "job_rules": meta.get("job_rules", {}),
        "fairness": {
            "privacy_redaction_enabled": meta.get("redact_enabled", True),
            "bias_check": bias_check,
        },
        "candidates": candidates,
    }


def _run_evaluation_pass(
    items: list[dict[str, Any]],
    *,
    api_key: str,
    model: str,
    job_rules: dict[str, Any],
    feedback_lang: str,
    redact_enabled: bool,
    call_delay: float,
    interview_notes_map: dict[str, str],
    is_rerank: bool,
    status_box: Any,
    progress_bar: Any,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run initial scoring or re-ranking with interview notes using saved extracted text."""
    client = create_gemini_client(api_key)
    raw_results: list[dict[str, Any]] = []
    total_items = len(items)
    must_have_str = ", ".join(job_rules.get("must_have_skills", []))
    nice_to_have_str = ", ".join(job_rules.get("nice_to_have_skills", []))
    exp_level = job_rules.get("experience_level", "Any")

    try:
        for idx, item in enumerate(items):
            cid = item["candidate_id"]
            fname = item["filename"]
            step_prefix = f"[{idx + 1}/{total_items}] **{fname}** — "

            if not item.get("extracted_text"):
                raw_results.append(dict(item))
                progress_bar.progress((idx + 1) / total_items)
                continue

            if redact_enabled:
                redacted = redact_pii(item["extracted_text"])
                text_for_ai = redacted.text
                redaction_counts = redacted.counts
            else:
                text_for_ai = item["extracted_text"]
                redaction_counts = {}

            notes = interview_notes_map.get(cid, "")

            def _on_status(msg: str, _prefix: str = step_prefix) -> None:
                status_box.warning(f"{_prefix}{msg}")

            action_msg = (
                t(feedback_lang, "status_reranking")
                if is_rerank
                else t(feedback_lang, "status_evaluating", model=model)
            )
            status_box.info(f"{step_prefix}{action_msg}")

            prev_score = item.get("total_score") if is_rerank and not item.get("error") else item.get("previous_total_score")
            prev_rank = item.get("rank") if is_rerank and not item.get("error") else item.get("previous_rank")

            try:
                evaluation = evaluate_resume(
                    client=client,
                    model=model,
                    job_role=job_rules["job_role"],
                    job_description=job_rules["job_description"],
                    resume_text=text_for_ai,
                    word_count=item["word_count"],
                    feedback_language=feedback_lang,
                    must_have_skills=must_have_str,
                    nice_to_have_skills=nice_to_have_str,
                    experience_level=exp_level,
                    interview_notes=notes,
                    api_key_for_redaction=api_key,
                    status_callback=_on_status,
                )
                raw_results.append(
                    {
                        "candidate_id": cid,
                        "filename": fname,
                        "method": item["method"],
                        "word_count": item["word_count"],
                        "page_count": item.get("page_count", 1),
                        "ocr_pages": item.get("ocr_pages", 0),
                        "warning": item.get("warning"),
                        "extracted_text": item["extracted_text"],
                        "redaction_counts": redaction_counts,
                        "previous_total_score": prev_score,
                        "previous_rank": prev_rank,
                        "error": None,
                        **evaluation,
                    }
                )
            except Exception as exc:
                raw_results.append(
                    {
                        "candidate_id": cid,
                        "filename": fname,
                        "method": item["method"],
                        "word_count": item["word_count"],
                        "page_count": item.get("page_count", 1),
                        "ocr_pages": item.get("ocr_pages", 0),
                        "warning": item.get("warning"),
                        "extracted_text": item["extracted_text"],
                        "redaction_counts": redaction_counts,
                        "previous_total_score": prev_score,
                        "previous_rank": prev_rank,
                        "error": str(exc),
                    }
                )

            progress_bar.progress((idx + 1) / total_items)
            if idx < total_items - 1 and call_delay > 0:
                time.sleep(float(call_delay))
    finally:
        try:
            client.close()
        except Exception:
            pass

    ranked = _build_ranked_results(raw_results)
    bias_check = run_bias_check(
        job_rules["job_description"],
        must_have_str,
        ranked,
    )
    return ranked, bias_check


# ---------------------------------------------------------------------------
# Session state initialization (strictly per-user session, NO shared database)
# ---------------------------------------------------------------------------
if "ui_lang" not in st.session_state:
    st.session_state["ui_lang"] = "en"
if "interview_notes" not in st.session_state:
    st.session_state["interview_notes"] = {}
if "human_reviews" not in st.session_state:
    st.session_state["human_reviews"] = {}
if "audit_log" not in st.session_state:
    st.session_state["audit_log"] = []

# Configuration read safely (API key value is never displayed or printed)
api_key, gemini_model, key_source = get_gemini_config()
tesseract_ok, _ = is_tesseract_available()
available_ocr_langs = get_available_ocr_languages()

# Header row with global language switcher
head_col, lang_col = st.columns([3, 1.4], vertical_alignment="bottom")
with lang_col:
    selected_lang = st.segmented_control(
        "Language / மொழி / भाषा",
        options=list(LANGUAGES.keys()),
        format_func=lambda code: LANGUAGES[code]["native_label"],
        key="ui_lang",
        width="stretch",
    )
lang = selected_lang if selected_lang in LANGUAGES else "en"

with head_col:
    st.title(f":material/description: {t(lang, 'app_title')}")
    st.caption(t(lang, "app_subtitle"))


# ---------------------------------------------------------------------------
# Sidebar: config status, OCR mode, rubric, fairness note
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header(f":material/settings: {t(lang, 'sidebar_config')}")

    if api_key:
        st.success(t(lang, "api_key_loaded", source=key_source))
    else:
        st.error(t(lang, "api_key_missing"))

    st.info(
        f"**{t(lang, 'model_label')}:** `{gemini_model}`\n\n"
        f"Default: `{DEFAULT_GEMINI_MODEL}` · Timeout: `{int(REQUEST_TIMEOUT_SECONDS)}s`"
    )

    if tesseract_ok:
        langs_display = ", ".join(available_ocr_langs) if available_ocr_langs else "eng"
        st.success(
            f"**{t(lang, 'ocr_ready')}**\n\n"
            f"{t(lang, 'ocr_langs_available')}: `{langs_display}`"
        )
    else:
        st.warning(t(lang, "ocr_missing"))

    ocr_options = {
        "eng+tam+hin": t(lang, "ocr_lang_auto"),
        "eng": t(lang, "ocr_lang_eng"),
        "tam+eng": t(lang, "ocr_lang_tam"),
        "hin+eng": t(lang, "ocr_lang_hin"),
    }
    selected_ocr_lang = st.selectbox(
        t(lang, "ocr_lang_selector"),
        options=list(ocr_options.keys()),
        format_func=lambda code: ocr_options[code],
        index=0,
        key="ocr_lang_choice",
    )

    call_delay = st.number_input(
        t(lang, "pause_label"),
        min_value=0.0,
        max_value=30.0,
        value=1.0,
        step=0.5,
        help=t(lang, "pause_help"),
    )

    st.divider()
    st.subheader(f":material/checklist: {t(lang, 'rubric_title')}")
    rubric_df = pd.DataFrame(
        [
            {
                t(lang, "rubric_col_cat"): _cat_label(lang, key),
                t(lang, "rubric_col_max"): SCORE_LIMITS[key],
            }
            for key in CATEGORY_KEYS
        ]
    )
    st.dataframe(rubric_df, hide_index=True, width="stretch")

    st.divider()
    st.subheader(f":material/verified_user: {t(lang, 'fairness_title')}")
    st.caption(t(lang, "fairness_body"))
    st.caption(f":material/lock: {t(lang, 'session_privacy_note')}")


# ---------------------------------------------------------------------------
# Input section
# ---------------------------------------------------------------------------
with st.container(border=True):
    col_role, col_info = st.columns([2.6, 1], vertical_alignment="bottom")
    with col_role:
        job_role = st.text_input(
            t(lang, "job_role_label"),
            placeholder=t(lang, "job_role_placeholder"),
            key="job_role_input",
        )
    with col_info:
        st.metric(
            t(lang, "max_batch_label"),
            f"{MAX_RESUMES}",
            help=t(lang, "max_batch_help"),
        )

    # Separate inputs: Must-have skills, Nice-to-have skills, Experience level
    rule_col1, rule_col2, rule_col3 = st.columns([1.3, 1.3, 1.0])
    with rule_col1:
        must_have_input = st.text_input(
            t(lang, "must_have_label"),
            placeholder=t(lang, "must_have_placeholder"),
            key="must_have_input",
        )
    with rule_col2:
        nice_to_have_input = st.text_input(
            t(lang, "nice_to_have_label"),
            placeholder=t(lang, "nice_to_have_placeholder"),
            key="nice_to_have_input",
        )
    with rule_col3:
        exp_level_choice = st.selectbox(
            t(lang, "exp_level_label"),
            options=list(EXP_LEVEL_KEYS.keys()),
            format_func=lambda k: t(lang, EXP_LEVEL_KEYS[k]),
            index=0,
            key="exp_level_input",
        )

    # Voice-to-text recorder for Job Description (appends without erasing existing text)
    jd_audio = st.audio_input(
        t(lang, "voice_jd_label"),
        sample_rate=16000,
        help=t(lang, "voice_jd_help"),
        key="jd_audio_input",
    )

    if jd_audio is None:
        st.session_state.pop("last_audio_hash", None)
        st.session_state.pop("voice_jd_error", None)
        st.session_state.pop("voice_jd_success", None)
        st.session_state.pop("voice_retry_requested", None)
    else:
        try:
            audio_bytes = jd_audio.getvalue()
        except Exception as exc:
            audio_bytes = b""
            st.session_state["voice_jd_error"] = t(lang, "voice_err_failed", error=str(exc))

        if audio_bytes:
            audio_hash = hashlib.sha256(audio_bytes).hexdigest()
            should_transcribe = (
                audio_hash != st.session_state.get("last_audio_hash")
                or bool(st.session_state.get("voice_retry_requested"))
            )
            if should_transcribe:
                st.session_state["voice_retry_requested"] = False
                st.session_state["last_audio_hash"] = audio_hash
                st.session_state.pop("voice_jd_success", None)

                if not api_key:
                    st.session_state["voice_jd_error"] = t(lang, "voice_err_no_key")
                elif len(audio_bytes) > MAX_INLINE_AUDIO_BYTES:
                    st.session_state["voice_jd_error"] = t(lang, "voice_err_too_large")
                else:
                    voice_status = st.empty()
                    voice_client = create_gemini_client(api_key)
                    try:
                        with st.spinner(t(lang, "voice_transcribing")):
                            transcript = transcribe_job_description_audio(
                                client=voice_client,
                                model=gemini_model,
                                audio_bytes=audio_bytes,
                                mime_type=getattr(jd_audio, "type", None) or "audio/wav",
                                api_key_for_redaction=api_key,
                                status_callback=lambda msg: voice_status.warning(msg),
                            )
                        voice_status.empty()
                        if transcript:
                            st.session_state["pending_jd_transcript"] = transcript
                            st.session_state["voice_jd_error"] = ""
                            st.session_state["voice_jd_success"] = True
                            st.rerun()
                        else:
                            st.session_state["voice_jd_error"] = t(lang, "voice_err_empty_speech")
                    except Exception as exc:
                        voice_status.empty()
                        st.session_state["voice_jd_error"] = t(
                            lang, "voice_err_failed", error=str(exc)
                        )
                    finally:
                        try:
                            voice_client.close()
                        except Exception:
                            pass
        elif not st.session_state.get("voice_jd_error"):
            st.session_state["voice_jd_error"] = t(lang, "voice_err_empty_file")

    if st.session_state.get("voice_jd_error"):
        st.error(st.session_state["voice_jd_error"])
        if jd_audio is not None and st.button(
            t(lang, "voice_retry_button"),
            icon=":material/refresh:",
            key="voice_retry_btn",
        ):
            st.session_state["voice_retry_requested"] = True
            st.session_state["voice_jd_error"] = ""
            st.rerun()
    elif st.session_state.get("voice_jd_success"):
        st.success(t(lang, "voice_success"))

    # Apply queued transcript safely BEFORE instantiating st.text_area (never erases existing text)
    pending_transcript = st.session_state.pop("pending_jd_transcript", None)
    if pending_transcript:
        existing_jd = st.session_state.get("job_desc_input", "")
        st.session_state["job_desc_input"] = (
            f"{existing_jd.rstrip()}\n{pending_transcript}"
            if existing_jd.strip()
            else pending_transcript
        )

    job_description = st.text_area(
        t(lang, "job_desc_label"),
        height=165,
        placeholder=t(lang, "job_desc_placeholder"),
        key="job_desc_input",
    )

    redact_enabled = st.toggle(
        t(lang, "redact_toggle_label"),
        value=True,
        help=t(lang, "redact_toggle_help"),
        key="redact_pii_toggle",
    )

    uploaded_files = st.file_uploader(
        t(lang, "uploader_label"),
        type=["pdf", "docx", "jpg", "jpeg", "png"],
        accept_multiple_files=True,
        key="resume_uploader",
    )

    if uploaded_files:
        count = len(uploaded_files)
        if count > MAX_RESUMES:
            st.error(
                t(
                    lang,
                    "too_many_files",
                    count=count,
                    extra=count - MAX_RESUMES,
                    max=MAX_RESUMES,
                )
            )
        else:
            st.caption(t(lang, "files_selected", count=count, max=MAX_RESUMES))

    with st.container(horizontal=True):
        run_clicked = st.button(
            t(lang, "rank_button"),
            type="primary",
            icon=":material/rocket_launch:",
        )
        has_session_data = bool(
            st.session_state.get("ranking_results") or st.session_state.get("audit_log")
        )
        clear_clicked = bool(
            has_session_data
            and st.button(
                t(lang, "clear_session_button"),
                icon=":material/delete_sweep:",
            )
        )

if clear_clicked:
    for key in (
        "ranking_results",
        "ranking_meta",
        "bias_check",
        "last_audio_hash",
        "voice_jd_error",
        "voice_jd_success",
    ):
        st.session_state.pop(key, None)
    st.session_state["interview_notes"] = {}
    st.session_state["human_reviews"] = {}
    st.session_state["audit_log"] = []
    st.rerun()


# ---------------------------------------------------------------------------
# Initial ranking pipeline
# ---------------------------------------------------------------------------
if run_clicked:
    validation_errors: list[str] = []
    if not api_key:
        validation_errors.append(t(lang, "err_missing_key"))
    if not job_role.strip():
        validation_errors.append(t(lang, "err_missing_role"))
    if not job_description.strip():
        validation_errors.append(t(lang, "err_missing_jd"))
    if not uploaded_files:
        validation_errors.append(t(lang, "err_no_files"))
    elif len(uploaded_files) > MAX_RESUMES:
        validation_errors.append(t(lang, "err_max_files", max=MAX_RESUMES))

    if validation_errors:
        for err in validation_errors:
            st.error(err)
    else:
        progress_bar = st.progress(0.0)
        status_box = st.empty()
        extracted_items: list[dict[str, Any]] = []
        total_files = len(uploaded_files)

        for idx, uploaded in enumerate(uploaded_files):
            raw_bytes = uploaded.getvalue()
            cid = f"{idx}_{hashlib.sha1(uploaded.name.encode('utf-8') + raw_bytes[:256]).hexdigest()[:8]}"
            status_box.info(
                f"[{idx + 1}/{total_files}] **{uploaded.name}** — {t(lang, 'status_extracting')}"
            )
            extraction = extract_resume_text(
                uploaded.name,
                raw_bytes,
                ocr_lang=selected_ocr_lang,
            )
            extracted_items.append(
                {
                    "candidate_id": cid,
                    "filename": uploaded.name,
                    "method": extraction.method,
                    "word_count": extraction.word_count,
                    "page_count": extraction.page_count,
                    "ocr_pages": extraction.ocr_pages,
                    "warning": extraction.warning,
                    "extracted_text": extraction.text,
                    "error": extraction.error or ("" if extraction.text else "No readable text found."),
                }
            )
            st.session_state["human_reviews"].setdefault(cid, "Unreviewed")

        job_rules = {
            "job_role": job_role.strip(),
            "job_description": job_description.strip(),
            "must_have_skills": _parse_skill_list(must_have_input),
            "nice_to_have_skills": _parse_skill_list(nice_to_have_input),
            "experience_level": exp_level_choice,
        }

        ranked, bias_check = _run_evaluation_pass(
            extracted_items,
            api_key=api_key,
            model=gemini_model,
            job_rules=job_rules,
            feedback_lang=lang,
            redact_enabled=redact_enabled,
            call_delay=float(call_delay),
            interview_notes_map=st.session_state["interview_notes"],
            is_rerank=False,
            status_box=status_box,
            progress_bar=progress_bar,
        )

        st.session_state["ranking_results"] = ranked
        st.session_state["bias_check"] = bias_check
        st.session_state["ranking_meta"] = {
            "job_role": job_rules["job_role"],
            "model": gemini_model,
            "feedback_lang": lang,
            "redact_enabled": redact_enabled,
            "job_rules": job_rules,
        }
        _append_audit_entry(
            run_type="initial_rank",
            job_rules=job_rules,
            model=gemini_model,
            feedback_lang=lang,
            redact_enabled=redact_enabled,
            ranked=ranked,
            bias_check=bias_check,
            interview_notes_map=st.session_state["interview_notes"],
            human_reviews_map=st.session_state["human_reviews"],
        )

        if any(r.get("error") for r in ranked) and any(not r.get("error") for r in ranked):
            status_box.warning(t(lang, "status_partial_err"))
        elif not any(not r.get("error") for r in ranked):
            status_box.error(t(lang, "status_none_scored"))
        else:
            status_box.success(t(lang, "status_done"))


# ---------------------------------------------------------------------------
# Results dashboard
# ---------------------------------------------------------------------------
ranked_results: list[dict[str, Any]] | None = st.session_state.get("ranking_results")
if ranked_results:
    meta = st.session_state.get("ranking_meta", {})
    bias_check = st.session_state.get("bias_check", {"status": "ok", "flag_count": 0, "flags": []})
    interview_notes_map: dict[str, str] = st.session_state.setdefault("interview_notes", {})
    human_reviews_map: dict[str, str] = st.session_state.setdefault("human_reviews", {})

    valid_results = [r for r in ranked_results if not r.get("error")]
    failed_results = [r for r in ranked_results if r.get("error")]
    shortlisted_count = sum(
        1 for r in ranked_results
        if human_reviews_map.get(r.get("candidate_id", r["filename"])) == "Shortlist"
    )
    hold_reject_count = sum(
        1 for r in ranked_results
        if human_reviews_map.get(r.get("candidate_id", r["filename"])) in {"Hold", "Reject"}
    )

    st.divider()
    header_l, header_r = st.columns([2.6, 1.4], vertical_alignment="center")
    with header_l:
        st.subheader(f":material/analytics: {t(lang, 'results_heading', role=meta.get('job_role', ''))}")
    with header_r:
        rerank_clicked = st.button(
            t(lang, "rerank_button"),
            icon=":material/sync:",
            help=t(lang, "rerank_help"),
            width="stretch",
            key="rerank_btn",
        )

    if rerank_clicked:
        if not api_key:
            st.error(t(lang, "err_missing_key"))
        else:
            rerank_rules = {
                "job_role": (job_role.strip() or meta.get("job_rules", {}).get("job_role", "")),
                "job_description": (
                    job_description.strip() or meta.get("job_rules", {}).get("job_description", "")
                ),
                "must_have_skills": _parse_skill_list(must_have_input)
                if must_have_input.strip()
                else meta.get("job_rules", {}).get("must_have_skills", []),
                "nice_to_have_skills": _parse_skill_list(nice_to_have_input)
                if nice_to_have_input.strip()
                else meta.get("job_rules", {}).get("nice_to_have_skills", []),
                "experience_level": exp_level_choice,
            }
            rr_progress = st.progress(0.0)
            rr_status = st.empty()
            new_ranked, new_bias = _run_evaluation_pass(
                ranked_results,
                api_key=api_key,
                model=gemini_model,
                job_rules=rerank_rules,
                feedback_lang=lang,
                redact_enabled=redact_enabled,
                call_delay=float(call_delay),
                interview_notes_map=interview_notes_map,
                is_rerank=True,
                status_box=rr_status,
                progress_bar=rr_progress,
            )
            st.session_state["ranking_results"] = new_ranked
            st.session_state["bias_check"] = new_bias
            st.session_state["ranking_meta"] = {
                "job_role": rerank_rules["job_role"],
                "model": gemini_model,
                "feedback_lang": lang,
                "redact_enabled": redact_enabled,
                "job_rules": rerank_rules,
            }
            _append_audit_entry(
                run_type="re_rank",
                job_rules=rerank_rules,
                model=gemini_model,
                feedback_lang=lang,
                redact_enabled=redact_enabled,
                ranked=new_ranked,
                bias_check=new_bias,
                interview_notes_map=interview_notes_map,
                human_reviews_map=human_reviews_map,
            )
            rr_status.success(t(lang, "status_rerank_done"))
            st.rerun()

    # KPI Score Cards Row
    kpi_cols = st.columns(5)
    best_score_val = f"{valid_results[0]['total_score']}/100" if valid_results else "—"
    avg_score_val = (
        f"{sum(r['total_score'] for r in valid_results) / len(valid_results):.1f}/100"
        if valid_results
        else "—"
    )
    kpis = [
        (t(lang, "kpi_scored"), str(len(valid_results))),
        (t(lang, "kpi_best"), best_score_val),
        (t(lang, "kpi_average"), avg_score_val),
        (t(lang, "kpi_shortlisted"), str(shortlisted_count)),
        (t(lang, "kpi_hold_reject"), str(hold_reject_count)),
    ]
    for col, (label, value) in zip(kpi_cols, kpis):
        with col:
            with st.container(border=True):
                st.metric(label, value)

    # Simple Bias Check summary
    with st.container(border=True):
        st.markdown(f"**{t(lang, 'bias_heading')}**")
        if bias_check.get("status") == "review" and bias_check.get("flags"):
            st.warning(t(lang, "bias_review", count=len(bias_check["flags"])))
            for flag in bias_check["flags"]:
                st.caption(f"• **{flag['target']}**: {flag['message']}")
        else:
            st.success(t(lang, "bias_ok"))

    # Best candidate highlighted card
    if valid_results:
        best = valid_results[0]
        best_cid = best.get("candidate_id", best["filename"])
        best_ai = best.get("ai_assessment", {})
        best_old = best.get("previous_total_score")
        best_review = human_reviews_map.get(best_cid, "Unreviewed")
        with st.container(border=True):
            top_left, top_right = st.columns([3, 1.1], vertical_alignment="center")
            with top_left:
                st.markdown(
                    f":green-badge[{t(lang, 'best_badge')}] &nbsp; "
                    f"{_review_badge_markdown(lang, best_review)}"
                )
                st.markdown(f"## {best['filename']}")
                st.markdown(best["overall_summary"])
                st.caption(
                    f"**{t(lang, 'top_keywords')}:** "
                    + (", ".join(best["matched_keywords"][:8]) or t(lang, "none_listed"))
                )
            with top_right:
                delta_str = _format_delta(best["total_score"] - best_old) if best_old is not None else None
                st.metric(
                    t(lang, "kpi_best"),
                    f"{best['total_score']}/100",
                    delta=delta_str,
                )
                st.progress(best["total_score"] / 100.0)
                if best_old is not None:
                    st.caption(
                        t(
                            lang,
                            "old_to_new_label",
                            old=best_old,
                            new=best["total_score"],
                            delta=delta_str,
                        )
                    )
                if best_ai:
                    st.markdown(_ai_badge_markdown(lang, best_ai["label"]))
                    st.caption(t(lang, "ai_detector_heading"))

        # Comparison Bar Chart (Apache ECharts)
        st.markdown(f"### :material/bar_chart: {t(lang, 'chart_heading')}")
        with st.container(border=True):
            chart_mode = st.segmented_control(
                t(lang, "chart_mode_label"),
                options=["total", "breakdown"],
                format_func=lambda m: (
                    t(lang, "chart_mode_total") if m == "total" else t(lang, "chart_mode_breakdown")
                ),
                default="total",
                key="comparison_chart_mode",
            )
            mode_val = chart_mode or "total"
            chart_spec = _build_comparison_chart_spec(valid_results, lang, mode_val)
            st.echarts_chart(
                chart_spec,
                height=360,
                alt=(
                    t(lang, "chart_alt_total")
                    if mode_val == "total"
                    else t(lang, "chart_alt_breakdown")
                ),
            )
    else:
        st.error(t(lang, "status_none_scored"))

    # Ranked Summary Table
    st.markdown(f"### :material/table_chart: {t(lang, 'table_heading')}")
    display_df = _build_display_dataframe(ranked_results, lang, human_reviews_map)
    total_col = t(lang, "col_total")
    st.dataframe(
        display_df,
        hide_index=True,
        width="stretch",
        alt=t(lang, "table_alt"),
        column_config={
            total_col: st.column_config.ProgressColumn(
                total_col,
                min_value=0,
                max_value=100,
                format="%d",
            ),
        },
    )

    # Exports: CSV & ATS JSON
    st.markdown(f"### :material/download: {t(lang, 'exports_heading')}")
    safe_role = "".join(
        c if c.isalnum() else "_" for c in meta.get("job_role", "resumes")
    ).strip("_") or "results"

    export_df = _build_export_dataframe(
        ranked_results, meta, interview_notes_map, human_reviews_map, bias_check
    )
    csv_bytes = export_df.to_csv(index=False).encode("utf-8-sig")
    ats_json_bytes = json.dumps(
        _build_ats_json_payload(
            ranked_results, meta, interview_notes_map, human_reviews_map, bias_check
        ),
        ensure_ascii=False,
        indent=2,
    ).encode("utf-8")

    with st.container(horizontal=True):
        st.download_button(
            label=t(lang, "download_csv"),
            data=csv_bytes,
            file_name=f"resume_rankings_{safe_role}.csv",
            mime="text/csv",
            type="primary",
            icon=":material/download:",
        )
        st.download_button(
            label=t(lang, "download_json"),
            data=ats_json_bytes,
            file_name=f"resume_rankings_ats_{safe_role}.json",
            mime="application/json",
            icon=":material/data_object:",
        )

    # Detailed per-resume breakdown
    st.markdown(f"### :material/fact_check: {t(lang, 'details_heading')}")
    for r in ranked_results:
        cid = r.get("candidate_id", r["filename"])
        if r.get("error"):
            with st.expander(
                f":material/error: {r['filename']} — {t(lang, 'failed_label')}",
                expanded=True,
            ):
                st.error(r["error"])
                st.caption(f"{t(lang, 'col_extraction')}: `{r.get('method', 'Error')}`")
            continue

        old = r.get("previous_total_score")
        score_tag = (
            f"{old} → {r['total_score']}/100 ({_format_delta(r['total_score'] - old)})"
            if old is not None
            else f"{r['total_score']}/100"
        )
        rank_text = t(lang, "rank_prefix", rank=r["rank"])
        icon_prefix = ":material/workspace_premium: " if r["rank"] == 1 else ""
        current_review = human_reviews_map.get(cid, "Unreviewed")
        expander_title = f"{icon_prefix}{rank_text} — {r['filename']} ({score_tag})"

        with st.expander(expander_title, expanded=(r["rank"] == 1)):
            st.markdown(
                f"**{t(lang, 'overall_summary')}:** {r['overall_summary']}"
            )
            st.caption(
                t(
                    lang,
                    "meta_line",
                    method=r["method"],
                    pages=r["page_count"],
                    ocr=r["ocr_pages"],
                    words=r["word_count"],
                )
            )
            if r.get("warning"):
                st.warning(r["warning"])

            # Privacy redaction indicator
            if meta.get("redact_enabled", True):
                rcounts = r.get("redaction_counts", {})
                total_redacted = sum(rcounts.values())
                if total_redacted > 0:
                    details = ", ".join(f"{k}: {v}" for k, v in rcounts.items() if v > 0)
                    st.caption(
                        f":material/shield: {t(lang, 'redaction_summary', total=total_redacted, details=details)}"
                    )
                else:
                    st.caption(f":material/shield: {t(lang, 'redaction_none')}")
            else:
                st.caption(f":material/warning: {t(lang, 'redaction_off')}")

            # Manual Human Review + Interview Notes
            rev_col, note_col = st.columns([1.1, 1.9])
            with rev_col:
                with st.container(border=True):
                    st.markdown(f"**{t(lang, 'review_heading')}**")
                    chosen_review = st.segmented_control(
                        t(lang, "col_review"),
                        options=list(REVIEW_OPTIONS),
                        format_func=lambda opt: _review_label(lang, opt),
                        default=current_review if current_review in REVIEW_OPTIONS else "Unreviewed",
                        key=f"review_{cid}",
                        label_visibility="collapsed",
                        width="stretch",
                    )
                    human_reviews_map[cid] = chosen_review or "Unreviewed"
                    st.caption(t(lang, "review_note"))
            with note_col:
                with st.container(border=True):
                    note_val = st.text_area(
                        t(lang, "interview_notes_label"),
                        value=interview_notes_map.get(cid, ""),
                        placeholder=t(lang, "interview_notes_placeholder"),
                        height=95,
                        key=f"notes_{cid}",
                    )
                    interview_notes_map[cid] = note_val

            if r.get("total_cap_applied"):
                st.warning(t(lang, "mh_cap_notice", raw=r.get("raw_total_before_cap", r["total_score"])))

            audit = r.get("must_have_audit")
            if audit:
                with st.container(border=True):
                    st.markdown(f"**{t(lang, 'must_have_audit_heading')}**")
                    mh_c1, mh_c2, mh_c3 = st.columns(3)
                    with mh_c1:
                        st.caption(t(lang, "mh_evidenced"))
                        _render_badges(audit.get("evidenced", []), "green", t(lang, "mh_none"))
                    with mh_c2:
                        st.caption(t(lang, "mh_listed_only"))
                        _render_badges(audit.get("listed_only", []), "orange", t(lang, "mh_none"))
                    with mh_c3:
                        st.caption(t(lang, "mh_missing"))
                        _render_badges(audit.get("missing", []), "red", t(lang, "mh_none"))
                    st.caption(t(lang, "mh_skills_cap_note", cap=audit.get("skills_cap", 35)))

            # Score cards & progress bars (2 columns)
            st.markdown(f"#### :material/speed: {t(lang, 'breakdown_heading')}")
            score_col1, score_col2 = st.columns(2)
            for idx, key in enumerate(CATEGORY_KEYS):
                info = r["scores"][key]
                max_pts = info["max"]
                target_col = score_col1 if idx % 2 == 0 else score_col2
                with target_col:
                    with st.container(border=True):
                        c_title, c_val = st.columns([3, 1], vertical_alignment="center")
                        with c_title:
                            st.markdown(f"**{_cat_label(lang, key)}**")
                        with c_val:
                            st.markdown(f"**`{info['score']} / {max_pts}`**")
                        st.progress(info["score"] / max_pts if max_pts else 0.0)
                        st.caption(info["reason"])

            # Keywords
            kw_col1, kw_col2 = st.columns(2)
            with kw_col1:
                with st.container(border=True):
                    st.markdown(f"**{t(lang, 'matched_kw_heading')}**")
                    _render_badges(r["matched_keywords"], "green", t(lang, "no_matched_kw"))
            with kw_col2:
                with st.container(border=True):
                    st.markdown(f"**{t(lang, 'missing_kw_heading')}**")
                    _render_badges(r["missing_keywords"], "red", t(lang, "no_missing_kw"))

            # Sections
            sec_col1, sec_col2, sec_col3 = st.columns(3)
            with sec_col1:
                with st.container(border=True):
                    st.markdown(f"**{t(lang, 'present_sec_heading')}**")
                    _render_badges(r["sections_present"], "green", t(lang, "none_detected"))
            with sec_col2:
                with st.container(border=True):
                    st.markdown(f"**{t(lang, 'missing_sec_heading')}**")
                    _render_badges(r["sections_missing"], "red", t(lang, "all_sections_present"))
            with sec_col3:
                with st.container(border=True):
                    st.markdown(f"**{t(lang, 'extras_heading')}**")
                    _render_badges(r["extras_found"], "blue", t(lang, "no_extras"))

            # AI-content detector (estimate only — does NOT affect score or rank)
            ai = r.get("ai_assessment")
            if ai:
                with st.container(border=True):
                    st.markdown(f"#### :material/psychology: {t(lang, 'ai_detector_heading')}")
                    st.markdown(
                        f"{_ai_badge_markdown(lang, ai['label'])} &nbsp; "
                        f":gray-badge[{t(lang, 'ai_confidence', level=ai_confidence_text(lang, ai['confidence']))}]"
                    )
                    st.caption(t(lang, "ai_detector_disclaimer"))
                    if ai.get("reasons"):
                        st.markdown(f"**{t(lang, 'ai_reasons_label')}:**")
                        for reason in ai["reasons"]:
                            st.markdown(f"- {reason}")

            if r.get("bias_check_note"):
                st.info(r["bias_check_note"], title=t(lang, "fairness_check_title"))

            with st.expander(t(lang, "preview_text_label"), expanded=False):
                st.text_area(
                    f"{t(lang, 'preview_text_label')} — {r['filename']}",
                    value=r.get("extracted_text", ""),
                    height=220,
                    disabled=True,
                    label_visibility="collapsed",
                    key=f"preview_{cid}",
                )

# ---------------------------------------------------------------------------
# Session Audit Log (strictly per-session, downloadable JSON & CSV)
# ---------------------------------------------------------------------------
audit_log: list[dict[str, Any]] = st.session_state.get("audit_log", [])
st.divider()
with st.expander(f":material/history: {t(lang, 'audit_heading')} ({len(audit_log)})", expanded=False):
    st.caption(t(lang, "audit_desc"))
    if not audit_log:
        st.caption(t(lang, "audit_empty"))
    else:
        summary_rows = []
        for entry in reversed(audit_log):
            r_type = (
                t(lang, "audit_run_rerank")
                if entry["run_type"] == "re_rank"
                else t(lang, "audit_run_initial")
            )
            summary_rows.append(
                {
                    "Run ID": entry["run_id"],
                    "Timestamp (UTC)": entry["timestamp_utc"],
                    "Type": r_type,
                    "Model": entry["model"],
                    "Job Role": entry["job_rules"].get("job_role", ""),
                    "Candidates": len(entry["candidates"]),
                    "Bias Status": entry["bias_check"].get("status", "ok"),
                }
            )
        st.dataframe(pd.DataFrame(summary_rows), hide_index=True, width="stretch")

        audit_json_bytes = json.dumps(audit_log, ensure_ascii=False, indent=2).encode("utf-8")
        audit_csv_bytes = _build_audit_csv_bytes(audit_log)
        with st.container(horizontal=True):
            st.download_button(
                label=t(lang, "download_audit_json"),
                data=audit_json_bytes,
                file_name="resume_ranker_audit_log.json",
                mime="application/json",
                icon=":material/download:",
                key="dl_audit_json",
            )
            st.download_button(
                label=t(lang, "download_audit_csv"),
                data=audit_csv_bytes,
                file_name="resume_ranker_audit_log.csv",
                mime="text/csv",
                icon=":material/table_view:",
                key="dl_audit_csv",
            )
