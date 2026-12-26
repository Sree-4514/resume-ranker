"""Streamlit web application for fair, rubric-based resume ranking."""

from __future__ import annotations

import html
import time
from typing import Any

import pandas as pd
import streamlit as st

from evaluator import (
    DEFAULT_GEMINI_MODEL,
    SCORE_LIMITS,
    create_gemini_client,
    evaluate_resume,
    get_gemini_config,
)
from extractor import extract_resume_text, is_tesseract_available

MAX_RESUMES = 10

CATEGORY_LABELS: dict[str, str] = {
    "skills_and_keyword_match": "Skills & Keyword Match",
    "projects": "Projects",
    "experience_or_internships": "Experience / Internships",
    "section_completeness": "Section Completeness",
    "certificates_and_education": "Certificates & Education",
    "clarity_and_length": "Clarity & Length",
}

st.set_page_config(
    page_title="Resume Ranker",
    page_icon="📄",
    layout="wide",
)

st.markdown(
    """
    <style>
    .winner-card {
        border: 2px solid #16a34a;
        background: linear-gradient(135deg, rgba(22, 163, 74, 0.12), rgba(16, 185, 129, 0.04));
        border-radius: 14px;
        padding: 1.25rem 1.5rem;
        margin-bottom: 1.25rem;
    }
    .winner-badge {
        display: inline-block;
        background-color: #16a34a;
        color: #ffffff;
        font-size: 0.78rem;
        font-weight: 700;
        padding: 0.22rem 0.65rem;
        border-radius: 999px;
        letter-spacing: 0.04em;
        text-transform: uppercase;
        margin-bottom: 0.45rem;
    }
    .chip-group {
        display: flex;
        flex-wrap: wrap;
        gap: 0.4rem;
        margin-top: 0.35rem;
        margin-bottom: 0.6rem;
    }
    .chip {
        font-size: 0.82rem;
        padding: 0.22rem 0.6rem;
        border-radius: 999px;
        font-weight: 500;
        display: inline-block;
    }
    .chip-green {
        background-color: rgba(22, 163, 74, 0.15);
        color: #15803d;
        border: 1px solid rgba(22, 163, 74, 0.35);
    }
    .chip-red {
        background-color: rgba(220, 38, 38, 0.12);
        color: #b91c1c;
        border: 1px solid rgba(220, 38, 38, 0.3);
    }
    .chip-blue {
        background-color: rgba(37, 99, 235, 0.12);
        color: #1d4ed8;
        border: 1px solid rgba(37, 99, 235, 0.3);
    }
    .score-reason-box {
        border-left: 3px solid #6366f1;
        padding: 0.4rem 0.8rem;
        margin: 0.35rem 0 0.75rem 0;
        background-color: rgba(99, 102, 241, 0.05);
        border-radius: 0 8px 8px 0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _render_chips(items: list[str], css_class: str, empty_text: str) -> None:
    if not items:
        st.caption(empty_text)
        return
    chips_html = "".join(
        f'<span class="chip {css_class}">{html.escape(item)}</span>' for item in items
    )
    st.markdown(f'<div class="chip-group">{chips_html}</div>', unsafe_allow_html=True)


def _build_ranked_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort valid resumes descending by score and keep errors at the bottom."""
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


def _build_export_dataframe(ranked: list[dict[str, Any]]) -> pd.DataFrame:
    """Create the flat DataFrame used for CSV download."""
    rows: list[dict[str, Any]] = []
    for r in ranked:
        if r.get("error"):
            rows.append(
                {
                    "Rank": "",
                    "File Name": r["filename"],
                    "Status": "Failed",
                    "Total Score (/100)": "",
                    **{f"{label} (/{SCORE_LIMITS[k]})": "" for k, label in CATEGORY_LABELS.items()},
                    **{f"{label} Reason": "" for label in CATEGORY_LABELS.values()},
                    "Matched Keywords": "",
                    "Missing Keywords": "",
                    "Present Sections": "",
                    "Missing Sections": "",
                    "Extras Found": "",
                    "Overall Summary": "",
                    "Bias Check Note": "",
                    "Extraction Method": r.get("method", ""),
                    "Word Count": r.get("word_count", 0),
                    "Error": r["error"],
                }
            )
            continue

        row: dict[str, Any] = {
            "Rank": r["rank"],
            "File Name": r["filename"],
            "Status": "Scored",
            "Total Score (/100)": r["total_score"],
        }
        for key, label in CATEGORY_LABELS.items():
            row[f"{label} (/{SCORE_LIMITS[key]})"] = r["scores"][key]["score"]
        for key, label in CATEGORY_LABELS.items():
            row[f"{label} Reason"] = r["scores"][key]["reason"]

        row.update(
            {
                "Matched Keywords": ", ".join(r["matched_keywords"]),
                "Missing Keywords": ", ".join(r["missing_keywords"]),
                "Present Sections": ", ".join(r["sections_present"]),
                "Missing Sections": ", ".join(r["sections_missing"]),
                "Extras Found": ", ".join(r["extras_found"]),
                "Overall Summary": r["overall_summary"],
                "Bias Check Note": r["bias_check_note"],
                "Extraction Method": r["method"],
                "Word Count": r["word_count"],
                "Error": "",
            }
        )
        rows.append(row)

    return pd.DataFrame(rows)


def _build_display_dataframe(ranked: list[dict[str, Any]]) -> pd.DataFrame:
    """Create the concise table shown on screen."""
    rows: list[dict[str, Any]] = []
    for r in ranked:
        if r.get("error"):
            rows.append(
                {
                    "Rank": "—",
                    "File Name": r["filename"],
                    "Total (/100)": None,
                    "Skills (/35)": None,
                    "Projects (/25)": None,
                    "Experience (/15)": None,
                    "Sections (/15)": None,
                    "Certs & Edu (/5)": None,
                    "Clarity (/5)": None,
                    "Matched KW": None,
                    "Missing KW": None,
                    "Extraction": r.get("method", "Error"),
                    "Status": f"Error: {r['error'][:60]}",
                }
            )
            continue

        s = r["scores"]
        rows.append(
            {
                "Rank": f"#{r['rank']}",
                "File Name": r["filename"],
                "Total (/100)": r["total_score"],
                "Skills (/35)": s["skills_and_keyword_match"]["score"],
                "Projects (/25)": s["projects"]["score"],
                "Experience (/15)": s["experience_or_internships"]["score"],
                "Sections (/15)": s["section_completeness"]["score"],
                "Certs & Edu (/5)": s["certificates_and_education"]["score"],
                "Clarity (/5)": s["clarity_and_length"]["score"],
                "Matched KW": len(r["matched_keywords"]),
                "Missing KW": len(r["missing_keywords"]),
                "Extraction": r["method"],
                "Status": "Best Match" if r["rank"] == 1 else "Scored",
            }
        )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Sidebar: status, rubric, and fairness details
# ---------------------------------------------------------------------------
api_key, gemini_model = get_gemini_config()
tesseract_ok, tesseract_path = is_tesseract_available()

with st.sidebar:
    st.header("Configuration")

    if api_key and api_key != "your_gemini_api_key_here":
        st.success("`GEMINI_API_KEY` loaded from `.env`")
    else:
        st.error(
            "`GEMINI_API_KEY` is missing in `.env`. Copy `.env.example` to `.env` and add your key."
        )

    st.info(f"**Model:** `{gemini_model}`\n\nDefault: `{DEFAULT_GEMINI_MODEL}`")

    if tesseract_ok:
        st.success(f"Tesseract OCR ready\n\n`{tesseract_path}`")
    else:
        st.warning(f"Tesseract OCR not found at `{tesseract_path}`")

    call_delay = st.number_input(
        "Pause between resumes (sec)",
        min_value=0.0,
        max_value=30.0,
        value=1.0,
        step=0.5,
        help="Small delay between API calls to reduce free-tier rate limits. Rate limit errors are also retried automatically with backoff.",
    )

    st.divider()
    st.subheader("Scoring Rubric (100 pts)")
    rubric_df = pd.DataFrame(
        [
            {"Category": label, "Max": SCORE_LIMITS[key]}
            for key, label in CATEGORY_LABELS.items()
        ]
    )
    st.dataframe(rubric_df, hide_index=True, width="stretch")

    st.divider()
    st.subheader("Fairness Guardrails")
    st.caption(
        "• Evaluates text only (photos are never sent to the model).\n"
        "• Ignores name, gender, age, and photo.\n"
        "• Does not score on degree name alone.\n"
        "• Sets `store=False` on Gemini API requests.\n"
        "• Auto-waits and retries on HTTP 429 rate limits."
    )


# ---------------------------------------------------------------------------
# Main page header & inputs
# ---------------------------------------------------------------------------
st.title("Resume Ranker")
st.caption(
    "Upload up to 10 resumes (PDF, DOCX, JPG, PNG) and rank them objectively against "
    "your Job Role and Job Description using Google Gemini."
)

col_role, col_info = st.columns([2, 1])
with col_role:
    job_role = st.text_input(
        "Job Role *",
        placeholder="e.g., Junior Python Backend Developer",
    )
with col_info:
    st.metric("Max Resumes per Batch", f"{MAX_RESUMES}", help="Accepted: PDF, DOCX, JPG, PNG")

job_description = st.text_area(
    "Job Description *",
    height=180,
    placeholder="Paste the full job description, required skills, tools, responsibilities, and nice-to-haves...",
)

uploaded_files = st.file_uploader(
    "Upload Resumes (PDF, DOCX, JPG, PNG — up to 10 files) *",
    type=["pdf", "docx", "jpg", "jpeg", "png"],
    accept_multiple_files=True,
)

if uploaded_files:
    count = len(uploaded_files)
    if count > MAX_RESUMES:
        st.error(
            f"You uploaded {count} files. Please remove {count - MAX_RESUMES} file(s) "
            f"so there are at most {MAX_RESUMES} resumes."
        )
    else:
        st.caption(f"Selected {count}/{MAX_RESUMES} resume(s).")

btn_col, clear_col = st.columns([1, 4])
with btn_col:
    run_clicked = st.button("Rank Resumes", type="primary", width="stretch")
with clear_col:
    if st.session_state.get("ranking_results") and st.button("Clear Results"):
        st.session_state.pop("ranking_results", None)
        st.session_state.pop("ranking_meta", None)
        st.rerun()


# ---------------------------------------------------------------------------
# Processing pipeline
# ---------------------------------------------------------------------------
if run_clicked:
    validation_errors: list[str] = []
    if not api_key or api_key == "your_gemini_api_key_here":
        validation_errors.append(
            "GEMINI_API_KEY is not configured. Add it to your `.env` file and restart/rerun."
        )
    if not job_role.strip():
        validation_errors.append("Please enter a Job Role.")
    if not job_description.strip():
        validation_errors.append("Please paste a Job Description.")
    if not uploaded_files:
        validation_errors.append("Please upload at least 1 resume.")
    elif len(uploaded_files) > MAX_RESUMES:
        validation_errors.append(f"Please upload at most {MAX_RESUMES} resumes.")

    if validation_errors:
        for err in validation_errors:
            st.error(err)
    else:
        client = create_gemini_client(api_key)
        progress_bar = st.progress(0.0)
        status_box = st.empty()
        raw_results: list[dict[str, Any]] = []
        total_files = len(uploaded_files)

        try:
            for idx, uploaded in enumerate(uploaded_files):
                step_prefix = f"[{idx + 1}/{total_files}] **{uploaded.name}** — "
                status_box.info(f"{step_prefix}Extracting text...")

                extraction = extract_resume_text(uploaded.name, uploaded.getvalue())
                if extraction.error or not extraction.text:
                    raw_results.append(
                        {
                            "filename": uploaded.name,
                            "method": extraction.method,
                            "word_count": extraction.word_count,
                            "page_count": extraction.page_count,
                            "ocr_pages": extraction.ocr_pages,
                            "extracted_text": extraction.text,
                            "error": extraction.error or "No readable text found.",
                        }
                    )
                    progress_bar.progress((idx + 1) / total_files)
                    continue

                def _on_status(msg: str, _prefix: str = step_prefix) -> None:
                    status_box.warning(f"{_prefix}{msg}")

                status_box.info(f"{step_prefix}Evaluating with `{gemini_model}`...")
                try:
                    evaluation = evaluate_resume(
                        client=client,
                        model=gemini_model,
                        job_role=job_role,
                        job_description=job_description,
                        resume_text=extraction.text,
                        word_count=extraction.word_count,
                        status_callback=_on_status,
                    )
                    raw_results.append(
                        {
                            "filename": uploaded.name,
                            "method": extraction.method,
                            "word_count": extraction.word_count,
                            "page_count": extraction.page_count,
                            "ocr_pages": extraction.ocr_pages,
                            "extracted_text": extraction.text,
                            "error": None,
                            **evaluation,
                        }
                    )
                except Exception as exc:
                    raw_results.append(
                        {
                            "filename": uploaded.name,
                            "method": extraction.method,
                            "word_count": extraction.word_count,
                            "page_count": extraction.page_count,
                            "ocr_pages": extraction.ocr_pages,
                            "extracted_text": extraction.text,
                            "error": str(exc),
                        }
                    )

                progress_bar.progress((idx + 1) / total_files)
                if idx < total_files - 1 and call_delay > 0:
                    time.sleep(float(call_delay))
        finally:
            try:
                client.close()
            except Exception:
                pass

        ranked = _build_ranked_results(raw_results)
        st.session_state["ranking_results"] = ranked
        st.session_state["ranking_meta"] = {
            "job_role": job_role.strip(),
            "model": gemini_model,
        }
        status_box.success("Ranking complete!")


# ---------------------------------------------------------------------------
# Results dashboard
# ---------------------------------------------------------------------------
ranked_results: list[dict[str, Any]] | None = st.session_state.get("ranking_results")
if ranked_results:
    meta = st.session_state.get("ranking_meta", {})
    valid_results = [r for r in ranked_results if not r.get("error")]

    st.divider()
    st.subheader(f"Results — {meta.get('job_role', 'Target Role')}")

    # Highlight best resume
    if valid_results:
        best = valid_results[0]
        top_keywords = ", ".join(best["matched_keywords"][:8]) or "None listed"
        st.markdown(
            f"""
            <div class="winner-card">
                <div class="winner-badge">Best Match — Rank #1</div>
                <h2 style="margin: 0.1rem 0 0.35rem 0;">{html.escape(best['filename'])}</h2>
                <p style="font-size: 1.15rem; margin: 0 0 0.5rem 0;">
                    <strong>Score: {best['total_score']} / 100</strong>
                    &nbsp;·&nbsp; Skills: {best['scores']['skills_and_keyword_match']['score']}/35
                    &nbsp;·&nbsp; Projects: {best['scores']['projects']['score']}/25
                    &nbsp;·&nbsp; Experience: {best['scores']['experience_or_internships']['score']}/15
                </p>
                <p style="margin: 0 0 0.4rem 0;">{html.escape(best['overall_summary'])}</p>
                <p style="margin: 0; font-size: 0.9rem; opacity: 0.85;">
                    <strong>Top matched keywords:</strong> {html.escape(top_keywords)}
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.error("None of the uploaded resumes could be scored. Check the error details below.")

    # Ranked summary table
    st.markdown("### Ranked Table")
    display_df = _build_display_dataframe(ranked_results)
    st.dataframe(
        display_df,
        hide_index=True,
        width="stretch",
        column_config={
            "Total (/100)": st.column_config.ProgressColumn(
                "Total (/100)",
                min_value=0,
                max_value=100,
                format="%d",
            ),
        },
    )

    # CSV download
    export_df = _build_export_dataframe(ranked_results)
    csv_bytes = export_df.to_csv(index=False).encode("utf-8-sig")
    safe_role = "".join(c if c.isalnum() else "_" for c in meta.get("job_role", "resumes")).strip("_")
    st.download_button(
        label="Download Results as CSV",
        data=csv_bytes,
        file_name=f"resume_rankings_{safe_role or 'results'}.csv",
        mime="text/csv",
        type="primary",
    )

    # Detailed per-resume breakdown
    st.markdown("### Detailed Resume Breakdown")
    for r in ranked_results:
        if r.get("error"):
            with st.expander(f"⚠️ {r['filename']} — Failed", expanded=False):
                st.error(r["error"])
                st.caption(f"Extraction method: {r.get('method', 'Unknown')}")
            continue

        title_prefix = "🏆 " if r["rank"] == 1 else ""
        expander_title = (
            f"{title_prefix}Rank #{r['rank']} — {r['filename']}  "
            f"({r['total_score']}/100)"
        )
        with st.expander(expander_title, expanded=(r["rank"] == 1)):
            st.markdown(f"**Overall Summary:** {r['overall_summary']}")
            st.caption(
                f"Extraction: `{r['method']}` | Pages: `{r['page_count']}` "
                f"(OCR pages: `{r['ocr_pages']}`) | Words: `{r['word_count']}`"
            )

            st.markdown("#### Score Breakdown & Reasons")
            score_col1, score_col2 = st.columns(2)
            items = list(CATEGORY_LABELS.items())
            for idx, (key, label) in enumerate(items):
                info = r["scores"][key]
                max_pts = info["max"]
                target_col = score_col1 if idx % 2 == 0 else score_col2
                with target_col:
                    st.markdown(f"**{label}:** `{info['score']} / {max_pts}`")
                    st.progress(info["score"] / max_pts if max_pts else 0.0)
                    st.markdown(
                        f'<div class="score-reason-box">{html.escape(info["reason"])}</div>',
                        unsafe_allow_html=True,
                    )

            kw_col1, kw_col2 = st.columns(2)
            with kw_col1:
                st.markdown("#### Matched Keywords")
                _render_chips(r["matched_keywords"], "chip-green", "No matched keywords identified.")
            with kw_col2:
                st.markdown("#### Missing Keywords")
                _render_chips(r["missing_keywords"], "chip-red", "No critical missing keywords.")

            sec_col1, sec_col2, sec_col3 = st.columns(3)
            with sec_col1:
                st.markdown("#### Present Sections")
                _render_chips(r["sections_present"], "chip-green", "None detected.")
            with sec_col2:
                st.markdown("#### Missing Sections")
                _render_chips(r["sections_missing"], "chip-red", "All checked sections present.")
            with sec_col3:
                st.markdown("#### Extras Found")
                _render_chips(r["extras_found"], "chip-blue", "No extras detected.")

            if r.get("bias_check_note"):
                st.info(f"**Fairness check:** {r['bias_check_note']}")

            with st.expander("Preview Extracted Text", expanded=False):
                st.text_area(
                    f"Extracted text — {r['filename']}",
                    value=r.get("extracted_text", ""),
                    height=220,
                    disabled=True,
                    label_visibility="collapsed",
                )
