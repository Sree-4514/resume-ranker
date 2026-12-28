"""UI translations for English (en), Tamil (ta), and Hindi (hi)."""

from __future__ import annotations

LANGUAGES: dict[str, dict[str, str]] = {
    "en": {
        "name": "English",
        "native_label": "English",
        "gemini_name": "English",
        "ocr_default": "eng+tam+hin",
    },
    "ta": {
        "name": "Tamil",
        "native_label": "தமிழ்",
        "gemini_name": "Tamil (தமிழ்)",
        "ocr_default": "tam+eng",
    },
    "hi": {
        "name": "Hindi",
        "native_label": "हिन्दी",
        "gemini_name": "Hindi (हिन्दी)",
        "ocr_default": "hin+eng",
    },
}

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "page_title": "Resume Ranker",
        "app_title": "Resume Ranker",
        "app_subtitle": (
            "Upload up to 10 resumes (PDF, DOCX, JPG, PNG) and rank them fairly against "
            "your job role and description using Google Gemini."
        ),
        "language_label": "Language",
        "sidebar_config": "Configuration",
        "api_key_loaded": "`GEMINI_API_KEY` loaded ({source})",
        "api_key_missing": (
            "`GEMINI_API_KEY` is missing. Add it to `.env` (local) or Streamlit Cloud Secrets."
        ),
        "model_label": "Model",
        "ocr_ready": "Tesseract OCR ready",
        "ocr_langs_available": "OCR languages",
        "ocr_missing": (
            "Tesseract OCR is not installed in this environment. Digital PDFs and DOCX "
            "files still work; scanned PDFs and images require Tesseract."
        ),
        "ocr_lang_selector": "OCR language mode (scanned PDFs / images)",
        "ocr_lang_auto": "Auto (English + Tamil + Hindi)",
        "ocr_lang_eng": "English only",
        "ocr_lang_tam": "Tamil + English",
        "ocr_lang_hin": "Hindi + English",
        "ocr_missing_langs_warn": (
            "Requested OCR language data not available locally: {missing}. Falling back to: {used}."
        ),
        "pause_label": "Pause between resumes (sec)",
        "pause_help": (
            "Small delay between API calls to reduce free-tier rate limits. "
            "Rate limit errors are also retried automatically with backoff."
        ),
        "rubric_title": "Scoring rubric (100 pts)",
        "rubric_col_cat": "Category",
        "rubric_col_max": "Max",
        "fairness_title": "Fairness & privacy",
        "fairness_body": (
            "- Evaluates text only (photos are never sent to Gemini).\n"
            "- Ignores name, gender, age, and photo.\n"
            "- Does not score on degree name alone.\n"
            "- Uses `store=False` and a 60-second request timeout.\n"
            "- AI-content detector is an **estimate only** and never changes scores or ranks."
        ),
        "job_role_label": "Job role *",
        "job_role_placeholder": "e.g., Junior Python Backend Developer",
        "max_batch_label": "Max resumes per batch",
        "max_batch_help": "Accepted formats: PDF, DOCX, JPG, PNG",
        "job_desc_label": "Job description *",
        "job_desc_placeholder": (
            "Paste the full job description, required skills, tools, responsibilities, "
            "and preferred qualifications..."
        ),
        "voice_jd_label": "Dictate job description (English, Tamil, Hindi, or mixed speech)",
        "voice_jd_help": (
            "Record your voice to transcribe it with Gemini. New text is appended below "
            "anything you already typed so nothing is erased."
        ),
        "voice_transcribing": "Transcribing your voice with Gemini...",
        "voice_success": "Transcription added to the Job Description box below. You can edit it anytime.",
        "voice_retry_button": "Retry transcription",
        "voice_err_no_key": (
            "Cannot transcribe audio because `GEMINI_API_KEY` is missing. "
            "Add it to `.env` (local) or Streamlit Cloud Secrets."
        ),
        "voice_err_empty_speech": (
            "No clear speech was detected in that recording. Please try speaking closer to the microphone."
        ),
        "voice_err_empty_file": "The audio recording appears to be empty. Please record again.",
        "voice_err_too_large": "Recording is too large (max ~14 MB). Please record a shorter clip.",
        "voice_err_failed": "Voice transcription failed: {error}",
        "uploader_label": "Upload resumes (PDF, DOCX, JPG, PNG — up to 10 files) *",
        "files_selected": "Selected {count}/{max} resume(s).",
        "too_many_files": (
            "You uploaded {count} files. Please remove {extra} file(s) so there are at most {max}."
        ),
        "rank_button": "Rank resumes",
        "clear_button": "Clear results",
        "err_missing_key": (
            "GEMINI_API_KEY is not configured. Add it to `.env` (local) or Streamlit Cloud Secrets."
        ),
        "err_missing_role": "Please enter a job role.",
        "err_missing_jd": "Please paste a job description.",
        "err_no_files": "Please upload at least 1 resume.",
        "err_max_files": "Please upload at most {max} resumes.",
        "status_extracting": "Extracting text...",
        "status_evaluating": "Evaluating with `{model}` (timeout 60s)...",
        "status_done": "Ranking complete!",
        "status_partial_err": "Completed with some errors — check the failed cards below.",
        "status_none_scored": "None of the uploaded resumes could be scored. Check the error details below.",
        "results_heading": "Results — {role}",
        "kpi_scored": "Resumes scored",
        "kpi_best": "Best score",
        "kpi_average": "Average score",
        "kpi_failed": "Failed files",
        "best_badge": "Best match · Rank #1",
        "score_out_of": "Score: {score} / 100",
        "top_keywords": "Top matched keywords",
        "none_listed": "None listed",
        "chart_heading": "Score comparison",
        "chart_mode_label": "Chart view",
        "chart_mode_total": "Total score",
        "chart_mode_breakdown": "Category breakdown",
        "chart_alt_total": "Bar chart comparing total resume scores out of 100.",
        "chart_alt_breakdown": "Stacked bar chart comparing category scores for each resume.",
        "chart_y_axis": "Score",
        "table_heading": "Ranked table",
        "table_alt": "Ranked summary table of evaluated resumes with scores and AI-content estimate.",
        "download_csv": "Download results as CSV",
        "details_heading": "Detailed resume breakdown",
        "failed_label": "Failed",
        "rank_prefix": "Rank #{rank}",
        "overall_summary": "Overall summary",
        "meta_line": "Extraction: `{method}` · Pages: `{pages}` (OCR pages: `{ocr}`) · Words: `{words}`",
        "breakdown_heading": "Score breakdown & reasons",
        "matched_kw_heading": "Matched keywords",
        "missing_kw_heading": "Missing keywords",
        "no_matched_kw": "No matched keywords identified.",
        "no_missing_kw": "No critical missing keywords.",
        "present_sec_heading": "Present sections",
        "missing_sec_heading": "Missing sections",
        "extras_heading": "Extras found",
        "none_detected": "None detected.",
        "all_sections_present": "All checked sections present.",
        "no_extras": "No extras detected.",
        "fairness_check_title": "Fairness check",
        "ai_detector_heading": "AI-content detector (estimate only)",
        "ai_detector_disclaimer": (
            "Estimate only: automated AI-text detection can be wrong and must not be used alone "
            "for hiring decisions. It does NOT affect the score or rank."
        ),
        "ai_label_human": "Likely human",
        "ai_label_mixed": "Mixed",
        "ai_label_ai": "Likely AI-written",
        "ai_label_unknown": "Unavailable",
        "ai_confidence": "Confidence: {level}",
        "ai_conf_low": "Low",
        "ai_conf_medium": "Medium",
        "ai_conf_high": "High",
        "ai_reasons_label": "Why it was estimated this way",
        "preview_text_label": "Preview extracted text",
        "col_rank": "Rank",
        "col_file": "File name",
        "col_total": "Total (/100)",
        "col_skills": "Skills (/35)",
        "col_projects": "Projects (/25)",
        "col_exp": "Experience (/15)",
        "col_sections": "Sections (/15)",
        "col_edu": "Certs & edu (/5)",
        "col_clarity": "Clarity (/5)",
        "col_matched_kw": "Matched KW",
        "col_missing_kw": "Missing KW",
        "col_ai_est": "AI estimate",
        "col_extraction": "Extraction",
        "col_status": "Status",
        "status_best": "Best match",
        "status_scored": "Scored",
        "status_failed": "Failed",
        "cat_skills_and_keyword_match": "Skills & Keyword Match",
        "cat_projects": "Projects",
        "cat_experience_or_internships": "Experience / Internships",
        "cat_section_completeness": "Section Completeness",
        "cat_certificates_and_education": "Certificates & Education",
        "cat_clarity_and_length": "Clarity & Length",
        "must_have_label": "Must-have skills",
        "must_have_placeholder": "e.g., Python, FastAPI, SQL (comma-separated)",
        "nice_to_have_label": "Nice-to-have skills",
        "nice_to_have_placeholder": "e.g., Docker, AWS, Redis (comma-separated)",
        "exp_level_label": "Experience level",
        "exp_any": "Any / Not specified",
        "exp_entry": "Fresher / Entry-level (0–1 yr)",
        "exp_junior": "Junior (1–3 yrs)",
        "exp_mid": "Mid-level (3–5 yrs)",
        "exp_senior": "Senior (5+ yrs)",
        "redact_toggle_label": "Hide name, email, phone, photo & gender details before sending to AI",
        "redact_toggle_help": (
            "Applies privacy redaction locally before the text leaves your session. "
            "Resumes and results stay only in your browser session (no shared database)."
        ),
        "redaction_summary": "Privacy redaction applied: {total} item(s) hidden ({details}).",
        "redaction_none": "Privacy redaction enabled (no personal identifiers detected to hide).",
        "redaction_off": "Privacy redaction turned off for this run.",
        "session_privacy_note": "Session-only mode: resumes, notes, reviews, and audit logs are NOT saved to any database.",
        "clear_session_button": "Clear results & session data",
        "interview_notes_label": "Interview notes (manual, used when re-ranking)",
        "interview_notes_placeholder": "Add observations from screening or interview...",
        "rerank_button": "Re-rank with interview notes",
        "rerank_help": "Re-evaluates the current resumes using saved text, job rules, and your interview notes, showing old vs. new scores.",
        "status_reranking": "Re-ranking with interview notes...",
        "status_rerank_done": "Re-ranking complete! Old and new scores are shown below.",
        "col_old_score": "Old (/100)",
        "col_delta": "Change",
        "col_review": "Human review",
        "col_notes": "Interview notes",
        "old_to_new_label": "Old → New: {old} → {new} ({delta})",
        "review_heading": "Human review decision (manual only)",
        "review_unreviewed": "Unreviewed",
        "review_shortlist": "Shortlist",
        "review_hold": "Hold",
        "review_reject": "Reject",
        "review_note": "You choose Shortlist / Hold / Reject manually — the app never decides automatically.",
        "kpi_shortlisted": "Shortlisted",
        "kpi_hold_reject": "Hold / Reject",
        "bias_heading": "Bias check",
        "bias_ok": "No potential bias flags detected in job rules, reasons, or score spread.",
        "bias_review": "{count} potential fairness flag(s) found — please review manually.",
        "download_json": "Download ATS JSON",
        "exports_heading": "Export results",
        "audit_heading": "Session audit log",
        "audit_empty": "No ranking runs in this session yet.",
        "audit_desc": "Records timestamp, job rules, model, fairness setting, scores, reasons, notes, and review choices for this session only.",
        "download_audit_json": "Download audit log (JSON)",
        "download_audit_csv": "Download audit log (CSV)",
        "audit_run_initial": "Initial rank",
        "audit_run_rerank": "Re-rank",
        "must_have_audit_heading": "Must-have skill evidence check (code-enforced)",
        "mh_evidenced": "Evidenced (full credit)",
        "mh_listed_only": "Listed only (½ credit)",
        "mh_missing": "Missing (0 credit)",
        "mh_none": "None",
        "mh_cap_notice": "Total capped at 40/100 because most must-have skills are missing (raw sum: {raw}/100).",
        "mh_skills_cap_note": "Skills score capped at {cap}/35 based on must-have evidence.",
    },
    "ta": {
        "page_title": "Resume Ranker — சுயவிவர தரவரிசை",
        "app_title": "சுயவிவர தரவரிசை (Resume Ranker)",
        "app_subtitle": (
            "10 சுயவிவரங்கள் (PDF, DOCX, JPG, PNG) வரை பதிவேற்றி, Google Gemini மூலம் "
            "பணிப்பங்கு மற்றும் பணி விவரத்திற்கு ஏற்ப நியாயமாக தரவரிசைப்படுத்தவும்."
        ),
        "language_label": "மொழி",
        "sidebar_config": "அமைப்புகள்",
        "api_key_loaded": "`GEMINI_API_KEY` ஏற்றப்பட்டது ({source})",
        "api_key_missing": (
            "`GEMINI_API_KEY` இல்லை. `.env` கோப்பிலோ (உள்ளூர்) அல்லது Streamlit Cloud Secrets-இலோ சேர்க்கவும்."
        ),
        "model_label": "மாதிரி (Model)",
        "ocr_ready": "Tesseract OCR தயாராக உள்ளது",
        "ocr_langs_available": "OCR மொழிகள்",
        "ocr_missing": (
            "இந்த சூழலில் Tesseract OCR நிறுவப்படவில்லை. டிஜிட்டல் PDF மற்றும் DOCX கோப்புகள் "
            "தொடர்ந்து செயல்படும்; ஸ்கேன் செய்த PDF மற்றும் படங்களுக்கு Tesseract தேவை."
        ),
        "ocr_lang_selector": "OCR மொழி (ஸ்கேன் PDF / படங்கள்)",
        "ocr_lang_auto": "தானியங்கி (ஆங்கிலம் + தமிழ் + இந்தி)",
        "ocr_lang_eng": "ஆங்கிலம் மட்டும்",
        "ocr_lang_tam": "தமிழ் + ஆங்கிலம்",
        "ocr_lang_hin": "இந்தி + ஆங்கிலம்",
        "ocr_missing_langs_warn": (
            "கோரப்பட்ட OCR மொழித் தரவு கிடைக்கவில்லை: {missing}. மாற்றாகப் பயன்படுத்தப்படுவது: {used}."
        ),
        "pause_label": "சுயவிவரங்களுக்கு இடையிலான இடைவெளி (விநாடி)",
        "pause_help": (
            "இலவச API வரம்புகளைத் தவிர்க்க சிறிய இடைவெளி. 429 வரம்புப் பிழைகள் தானாகவே மீண்டும் முயற்சிக்கப்படும்."
        ),
        "rubric_title": "மதிப்பெண் அளவுகோல் (100)",
        "rubric_col_cat": "பிரிவு",
        "rubric_col_max": "அதிகபட்சம்",
        "fairness_title": "நியாயம் & தனியுரிமை",
        "fairness_body": (
            "- உரை மட்டுமே மதிப்பிடப்படுகிறது (புகைப்படங்கள் அனுப்பப்படுவதில்லை).\n"
            "- பெயர், பாலினம், வயது மற்றும் புகைப்படம் புறக்கணிக்கப்படும்.\n"
            "- பட்டத்தின் பெயரை மட்டுமே கொண்டு மதிப்பெண் வழங்கப்படாது.\n"
            "- `store=False` மற்றும் 60 விநாடி நேர வரம்பு (timeout) பயன்படுத்தப்படுகிறது.\n"
            "- AI-உள்ளடக்க கணிப்பு **மதிப்பீடு மட்டுமே**; இது மதிப்பெண் அல்லது தரவரிசையை மாற்றாது."
        ),
        "job_role_label": "பணிப்பங்கு (Job Role) *",
        "job_role_placeholder": "எ.கா., Junior Python Backend Developer",
        "max_batch_label": "அதிகபட்ச சுயவிவரங்கள்",
        "max_batch_help": "ஏற்கப்படும் வடிவங்கள்: PDF, DOCX, JPG, PNG",
        "job_desc_label": "பணி விவரம் (Job Description) *",
        "job_desc_placeholder": (
            "தேவையான திறன்கள், கருவிகள், பொறுப்புகள் மற்றும் தகுதிகளை இங்கே ஒட்டவும்..."
        ),
        "voice_jd_label": "பணி விவரத்தை குரல் மூலம் பதிவு செய்யவும் (ஆங்கிலம், தமிழ், இந்தி அல்லது கலப்பு)",
        "voice_jd_help": (
            "உங்கள் குரலை Gemini மூலம் உரையாக மாற்றும். புதிய உரை ஏற்கனவே தட்டச்சு செய்ததை "
            "அழிக்காமல் அதன் கீழே சேர்க்கப்படும்."
        ),
        "voice_transcribing": "Gemini மூலம் உங்கள் குரல் உரையாக மாற்றப்படுகிறது...",
        "voice_success": "மொழிபெயர்ப்பு பணி விவரப் பெட்டியில் சேர்க்கப்பட்டது. நீங்கள் எப்போது வேண்டுமானாலும் திருத்தலாம்.",
        "voice_retry_button": "மீண்டும் முயற்சி செய்",
        "voice_err_no_key": (
            "`GEMINI_API_KEY` இல்லாததால் குரலை உரையாக மாற்ற முடியவில்லை. "
            "`.env` அல்லது Streamlit Cloud Secrets-இல் சேர்க்கவும்."
        ),
        "voice_err_empty_speech": (
            "பதிவில் தெளிவான பேச்சு கண்டறியப்படவில்லை. மைக்ரோஃபோனுக்கு அருகில் பேசி மீண்டும் முயற்சிக்கவும்."
        ),
        "voice_err_empty_file": "ஒலிப்பதிவு காலியாக உள்ளது. மீண்டும் பதிவு செய்யவும்.",
        "voice_err_too_large": "ஒலிப்பதிவு மிகவும் பெரியது (அதிகபட்சம் ~14 MB). குறுகிய பதிவைச் செய்யவும்.",
        "voice_err_failed": "குரல்-உரை மாற்றம் தோல்வியடைந்தது: {error}",
        "uploader_label": "சுயவிவரங்களைப் பதிவேற்றவும் (PDF, DOCX, JPG, PNG — அதிகபட்சம் 10) *",
        "files_selected": "{count}/{max} சுயவிவரங்கள் தேர்ந்தெடுக்கப்பட்டுள்ளன.",
        "too_many_files": (
            "நீங்கள் {count} கோப்புகளைப் பதிவேற்றியுள்ளீர்கள். அதிகபட்சம் {max} இருக்கும்படி {extra} கோப்புகளை நீக்கவும்."
        ),
        "rank_button": "தரவரிசைப்படுத்து",
        "clear_button": "முடிவுகளை அழி",
        "err_missing_key": (
            "GEMINI_API_KEY அமைக்கப்படவில்லை. `.env` அல்லது Streamlit Cloud Secrets-இல் சேர்க்கவும்."
        ),
        "err_missing_role": "பணிப்பங்கை (Job Role) உள்ளிடவும்.",
        "err_missing_jd": "பணி விவரத்தை (Job Description) உள்ளிடவும்.",
        "err_no_files": "குறைந்தது 1 சுயவிவரத்தையாவது பதிவேற்றவும்.",
        "err_max_files": "அதிகபட்சம் {max} சுயவிவரங்களை மட்டுமே பதிவேற்றவும்.",
        "status_extracting": "உரை பிரித்தெடுக்கப்படுகிறது...",
        "status_evaluating": "`{model}` மூலம் மதிப்பிடப்படுகிறது (நேர வரம்பு 60 விநாடி)...",
        "status_done": "தரவரிசைப்படுத்தல் முடிந்தது!",
        "status_partial_err": "சில பிழைகளுடன் முடிந்தது — கீழே உள்ள பிழை விவரங்களைப் பார்க்கவும்.",
        "status_none_scored": "எந்த சுயவிவரமும் மதிப்பிடப்படவில்லை. கீழே உள்ள பிழை விவரங்களைச் சரிபார்க்கவும்.",
        "results_heading": "முடிவுகள் — {role}",
        "kpi_scored": "மதிப்பிடப்பட்டவை",
        "kpi_best": "சிறந்த மதிப்பெண்",
        "kpi_average": "சராசரி மதிப்பெண்",
        "kpi_failed": "தோல்வியடைந்தவை",
        "best_badge": "சிறந்த பொருத்தம் · தரம் #1",
        "score_out_of": "மதிப்பெண்: {score} / 100",
        "top_keywords": "பொருந்திய முக்கியச் சொற்கள்",
        "none_listed": "பட்டியலிடப்படவில்லை",
        "chart_heading": "மதிப்பெண் ஒப்பீடு",
        "chart_mode_label": "வரைபடக் காட்சி",
        "chart_mode_total": "மொத்த மதிப்பெண்",
        "chart_mode_breakdown": "பிரிவு வாரியான ஒப்பீடு",
        "chart_alt_total": "சுயவிவரங்களின் 100-க்கு ஆன மொத்த மதிப்பெண்களை ஒப்பிடும் பட்டை வரைபடம்.",
        "chart_alt_breakdown": "ஒவ்வொரு சுயவிவரத்தின் பிரிவு வாரியான மதிப்பெண்களை ஒப்பிடும் பட்டை வரைபடம்.",
        "chart_y_axis": "மதிப்பெண்",
        "table_heading": "தரவரிசை அட்டவணை",
        "table_alt": "மதிப்பிடப்பட்ட சுயவிவரங்களின் மதிப்பெண்கள் மற்றும் AI மதிப்பீட்டைக் காட்டும் அட்டவணை.",
        "download_csv": "முடிவுகளை CSV ஆகப் பதிவிறக்கு",
        "details_heading": "விரிவான சுயவிவர மதிப்பீடு",
        "failed_label": "தோல்வி",
        "rank_prefix": "தரம் #{rank}",
        "overall_summary": "ஒட்டுமொத்த சுருக்கம்",
        "meta_line": "பிரித்தெடுப்பு: `{method}` · பக்கங்கள்: `{pages}` (OCR: `{ocr}`) · சொற்கள்: `{words}`",
        "breakdown_heading": "மதிப்பெண் பிரிவுகள் & காரணங்கள்",
        "matched_kw_heading": "பொருந்திய சொற்கள்",
        "missing_kw_heading": "விடுபட்ட சொற்கள்",
        "no_matched_kw": "பொருந்திய சொற்கள் கண்டறியப்படவில்லை.",
        "no_missing_kw": "முக்கியமான விடுபட்ட சொற்கள் இல்லை.",
        "present_sec_heading": "உள்ள பிரிவுகள்",
        "missing_sec_heading": "விடுபட்ட பிரிவுகள்",
        "extras_heading": "கூடுதல் விவரங்கள்",
        "none_detected": "கண்டறியப்படவில்லை.",
        "all_sections_present": "சரிபார்க்கப்பட்ட அனைத்து பிரிவுகளும் உள்ளன.",
        "no_extras": "கூடுதல் விவரங்கள் கண்டறியப்படவில்லை.",
        "fairness_check_title": "நியாயச் சரிபார்ப்பு",
        "ai_detector_heading": "AI-உள்ளடக்க கண்டறிதல் (மதிப்பீடு மட்டுமே)",
        "ai_detector_disclaimer": (
            "மதிப்பீடு மட்டுமே: தானியங்கி AI-உரை கண்டறிதல் தவறாகவும் இருக்கலாம்; இதை மட்டுமே "
            "பணித்தேர்வு முடிவுக்குப் பயன்படுத்தக் கூடாது. இது மதிப்பெண் அல்லது தரவரிசையை மாற்றாது."
        ),
        "ai_label_human": "மனிதரால் எழுதப்பட்டிருக்கலாம்",
        "ai_label_mixed": "கலப்பு (Mixed)",
        "ai_label_ai": "AI மூலம் எழுதப்பட்டிருக்கலாம்",
        "ai_label_unknown": "கிடைக்கவில்லை",
        "ai_confidence": "நம்பகத்தன்மை: {level}",
        "ai_conf_low": "குறைவு",
        "ai_conf_medium": "நடுத்தரம்",
        "ai_conf_high": "அதிகம்",
        "ai_reasons_label": "இவ்வாறு மதிப்பிடப்பட்ட காரணங்கள்",
        "preview_text_label": "பிரித்தெடுக்கப்பட்ட உரையைப் பார்",
        "col_rank": "தரம்",
        "col_file": "கோப்பு பெயர்",
        "col_total": "மொத்தம் (/100)",
        "col_skills": "திறன்கள் (/35)",
        "col_projects": "திட்டங்கள் (/25)",
        "col_exp": "அனுபவம் (/15)",
        "col_sections": "பிரிவுகள் (/15)",
        "col_edu": "சான்று & கல்வி (/5)",
        "col_clarity": "தெளிவு (/5)",
        "col_matched_kw": "பொருந்தியவை",
        "col_missing_kw": "விடுபட்டவை",
        "col_ai_est": "AI மதிப்பீடு",
        "col_extraction": "பிரித்தெடுப்பு",
        "col_status": "நிலை",
        "status_best": "சிறந்த பொருத்தம்",
        "status_scored": "மதிப்பிடப்பட்டது",
        "status_failed": "தோல்வி",
        "cat_skills_and_keyword_match": "திறன்கள் & சொல் பொருத்தம்",
        "cat_projects": "திட்டங்கள் (Projects)",
        "cat_experience_or_internships": "அனுபவம் / பயிற்சி",
        "cat_section_completeness": "பிரிவு முழுமை",
        "cat_certificates_and_education": "சான்றிதழ்கள் & கல்வி",
        "cat_clarity_and_length": "தெளிவு & நீளம்",
        "must_have_label": "கட்டாயத் திறன்கள் (Must-have)",
        "must_have_placeholder": "எ.கா., Python, FastAPI, SQL (காற்புள்ளியுடன்)",
        "nice_to_have_label": "கூடுதல் திறன்கள் (Nice-to-have)",
        "nice_to_have_placeholder": "எ.கா., Docker, AWS, Redis (காற்புள்ளியுடன்)",
        "exp_level_label": "அனுபவ நிலை",
        "exp_any": "எதுவும் / குறிப்பிடப்படவில்லை",
        "exp_entry": "புதியவர் / ஆரம்ப நிலை (0–1 ஆண்டு)",
        "exp_junior": "இளநிலை (1–3 ஆண்டுகள்)",
        "exp_mid": "நடுத்தர நிலை (3–5 ஆண்டுகள்)",
        "exp_senior": "மூத்த நிலை (5+ ஆண்டுகள்)",
        "redact_toggle_label": "AI-க்கு அனுப்பும் முன் பெயர், மின்னஞ்சல், தொலைபேசி, புகைப்படம் & பாலின விவரங்களை மறை",
        "redact_toggle_help": (
            "உரையை AI-க்கு அனுப்பும் முன் உங்கள் அமர்விலேயே தனிப்பட்ட விவரங்களை மறைக்கும். "
            "தரவு எதுவும் பகிரப்பட்ட தரவுத்தளத்தில் சேமிக்கப்படாது."
        ),
        "redaction_summary": "தனியுரிமை மறைப்பு: {total} உருப்படிகள் மறைக்கப்பட்டன ({details}).",
        "redaction_none": "தனியுரிமை மறைப்பு இயக்கப்பட்டுள்ளது (மறைக்க தனிப்பட்ட விவரங்கள் ஏதும் கண்டறியப்படவில்லை).",
        "redaction_off": "இந்த இயக்கத்திற்கு தனியுரிமை மறைப்பு அணைக்கப்பட்டுள்ளது.",
        "session_privacy_note": "அமர்வு மட்டும்: சுயவிவரங்கள், குறிப்புகள், மதிப்பாய்வு மற்றும் பதிவுகள் எந்த தரவுத்தளத்திலும் சேமிக்கப்படாது.",
        "clear_session_button": "முடிவுகள் & அமர்வுத் தரவை அழி",
        "interview_notes_label": "நேர்காணல் குறிப்புகள் (மீண்டும் தரவரிசைப்படுத்தப் பயன்படும்)",
        "interview_notes_placeholder": "நேர்காணல் அல்லது சரிபார்ப்பு குறிப்புகளைச் சேர்க்கவும்...",
        "rerank_button": "குறிப்புகளுடன் மீண்டும் தரவரிசைப்படுத்து",
        "rerank_help": "சேமித்த உரை, பணி விதிகள் மற்றும் நேர்காணல் குறிப்புகளைக் கொண்டு பழைய vs புதிய மதிப்பெண்களுடன் மீண்டும் மதிப்பிடும்.",
        "status_reranking": "நேர்காணல் குறிப்புகளுடன் மீண்டும் தரவரிசைப்படுத்தப்படுகிறது...",
        "status_rerank_done": "மீண்டும் தரவரிசைப்படுத்தல் முடிந்தது! பழைய மற்றும் புதிய மதிப்பெண்கள் கீழே உள்ளன.",
        "col_old_score": "பழைய (/100)",
        "col_delta": "மாற்றம்",
        "col_review": "மனித மதிப்பாய்வு",
        "col_notes": "நேர்காணல் குறிப்புகள்",
        "old_to_new_label": "பழைய → புதிய: {old} → {new} ({delta})",
        "review_heading": "மனித மதிப்பாய்வு முடிவு (கைமுறையாக மட்டும்)",
        "review_unreviewed": "மதிப்பாய்வு செய்யப்படவில்லை",
        "review_shortlist": "தேர்வு (Shortlist)",
        "review_hold": "காத்திருப்பு (Hold)",
        "review_reject": "நிராகரி (Reject)",
        "review_note": "Shortlist / Hold / Reject நீங்களே தேர்வு செய்ய வேண்டும் — தானாக முடிவு செய்யப்படாது.",
        "kpi_shortlisted": "தேர்வு செய்யப்பட்டவை",
        "kpi_hold_reject": "காத்திருப்பு / நிராகரிப்பு",
        "bias_heading": "பாகுபாடு சரிபார்ப்பு (Bias check)",
        "bias_ok": "பணி விதிகள், காரணங்கள் அல்லது மதிப்பெண் பரவலில் பாகுபாடு எச்சரிக்கைகள் இல்லை.",
        "bias_review": "{count} நியாய எச்சரிக்கை(கள்) கண்டறியப்பட்டன — கைமுறையாகச் சரிபார்க்கவும்.",
        "download_json": "ATS JSON பதிவிறக்கு",
        "exports_heading": "முடிவுகளைப் பதிவிறக்கு",
        "audit_heading": "அமர்வு தணிக்கைப் பதிவு (Audit log)",
        "audit_empty": "இந்த அமர்வில் இன்னும் தரவரிசை இயக்கங்கள் இல்லை.",
        "audit_desc": "இந்த அமர்விற்கான நேரம், பணி விதிகள், மாதிரி, மதிப்பெண்கள், காரணங்கள், குறிப்புகள் மற்றும் மதிப்பாய்வு முடிவுகளைப் பதிவு செய்கிறது.",
        "download_audit_json": "தணிக்கைப் பதிவு (JSON)",
        "download_audit_csv": "தணிக்கைப் பதிவு (CSV)",
        "audit_run_initial": "முதல் தரவரிசை",
        "audit_run_rerank": "மீண்டும் தரவரிசை",
        "must_have_audit_heading": "கட்டாயத் திறன் ஆதாரச் சரிபார்ப்பு (குறியீட்டால் கணக்கிடப்பட்டது)",
        "mh_evidenced": "ஆதாரம் உள்ளது (முழு மதிப்பெண்)",
        "mh_listed_only": "பட்டியலிடப்பட்டது மட்டும் (½ மதிப்பெண்)",
        "mh_missing": "இல்லை (0 மதிப்பெண்)",
        "mh_none": "ஏதுமில்லை",
        "mh_cap_notice": "பெரும்பாலான கட்டாயத் திறன்கள் இல்லாததால் மொத்த மதிப்பெண் 40/100 ஆக வரம்பிடப்பட்டது (முந்தைய கூட்டுத்தொகை: {raw}/100).",
        "mh_skills_cap_note": "கட்டாயத் திறன் ஆதாரத்தின் அடிப்படையில் திறன்கள் மதிப்பெண் {cap}/35 ஆக வரம்பிடப்பட்டது.",
    },
    "hi": {
        "page_title": "Resume Ranker — रिज्यूमे रैंकर",
        "app_title": "रिज्यूमे रैंकर (Resume Ranker)",
        "app_subtitle": (
            "10 रिज्यूमे (PDF, DOCX, JPG, PNG) तक अपलोड करें और Google Gemini की मदद से "
            "जॉब रोल और विवरण के अनुसार निष्पक्ष रैंकिंग प्राप्त करें।"
        ),
        "language_label": "भाषा",
        "sidebar_config": "सेटिंग्स",
        "api_key_loaded": "`GEMINI_API_KEY` लोड की गई ({source})",
        "api_key_missing": (
            "`GEMINI_API_KEY` नहीं मिली। इसे `.env` (लोकल) या Streamlit Cloud Secrets में जोड़ें।"
        ),
        "model_label": "मॉडल",
        "ocr_ready": "Tesseract OCR तैयार है",
        "ocr_langs_available": "OCR भाषाएँ",
        "ocr_missing": (
            "इस वातावरण में Tesseract OCR इंस्टॉल नहीं है। डिजिटल PDF और DOCX फाइलें "
            "चलती रहेंगी; स्कैन की गई PDF और छवियों के लिए Tesseract आवश्यक है।"
        ),
        "ocr_lang_selector": "OCR भाषा मोड (स्कैन PDF / छवियाँ)",
        "ocr_lang_auto": "ऑटो (अंग्रेज़ी + तमिल + हिन्दी)",
        "ocr_lang_eng": "केवल अंग्रेज़ी",
        "ocr_lang_tam": "तमिल + अंग्रेज़ी",
        "ocr_lang_hin": "हिन्दी + अंग्रेज़ी",
        "ocr_missing_langs_warn": (
            "चयनित OCR भाषा डेटा उपलब्ध नहीं है: {missing}। इसके बजाय उपयोग किया गया: {used}।"
        ),
        "pause_label": "रिज्यूमे के बीच विराम (सेकंड)",
        "pause_help": (
            "फ्री-टियर रेट लिमिट कम करने के लिए छोटा विराम। 429 रेट लिमिट त्रुटियों पर स्वतः पुनः प्रयास होगा।"
        ),
        "rubric_title": "स्कोरिंग मानदंड (100 अंक)",
        "rubric_col_cat": "श्रेणी",
        "rubric_col_max": "अधिकतम",
        "fairness_title": "निष्पक्षता और गोपनीयता",
        "fairness_body": (
            "- केवल टेक्स्ट का मूल्यांकन होता है (फ़ोटो Gemini को नहीं भेजे जाते)।\n"
            "- नाम, लिंग, उम्र और फ़ोटो को अनदेखा किया जाता है।\n"
            "- केवल डिग्री के नाम पर स्कोर नहीं दिया जाता।\n"
            "- `store=False` और 60 सेकंड का टाइमआउट उपयोग होता है।\n"
            "- AI-कंटेंट डिटेक्टर केवल **अनुमान** है और स्कोर या रैंक को नहीं बदलता।"
        ),
        "job_role_label": "जॉब रोल *",
        "job_role_placeholder": "जैसे, Junior Python Backend Developer",
        "max_batch_label": "अधिकतम रिज्यूमे",
        "max_batch_help": "स्वीकृत प्रारूप: PDF, DOCX, JPG, PNG",
        "job_desc_label": "जॉब विवरण (Job Description) *",
        "job_desc_placeholder": (
            "आवश्यक कौशल, टूल्स, ज़िम्मेदारियाँ और योग्यताएँ यहाँ पेस्ट करें..."
        ),
        "voice_jd_label": "बोलकर जॉब विवरण जोड़ें (अंग्रेज़ी, तमिल, हिन्दी या मिश्रित भाषा)",
        "voice_jd_help": (
            "Gemini से आपकी आवाज़ टेक्स्ट में बदली जाएगी। नया टेक्स्ट पहले से लिखे गए "
            "टेक्स्ट को मिटाए बिना उसके नीचे जोड़ा जाएगा।"
        ),
        "voice_transcribing": "Gemini से आपकी आवाज़ को टेक्स्ट में बदला जा रहा है...",
        "voice_success": "ट्रांसक्रिप्शन नीचे जॉब विवरण बॉक्स में जोड़ दिया गया है। आप इसे कभी भी संपादित कर सकते हैं।",
        "voice_retry_button": "पुनः प्रयास करें",
        "voice_err_no_key": (
            "`GEMINI_API_KEY` न होने के कारण ऑडियो ट्रांसक्राइब नहीं हो सका। "
            "इसे `.env` या Streamlit Cloud Secrets में जोड़ें।"
        ),
        "voice_err_empty_speech": (
            "रिकॉर्डिंग में स्पष्ट आवाज़ नहीं मिली। कृपया माइक्रोफ़ोन के पास बोलकर पुनः प्रयास करें।"
        ),
        "voice_err_empty_file": "ऑडियो रिकॉर्डिंग खाली है। कृपया फिर से रिकॉर्ड करें।",
        "voice_err_too_large": "रिकॉर्डिंग बहुत बड़ी है (अधिकतम ~14 MB)। कृपया छोटी क्लिप रिकॉर्ड करें।",
        "voice_err_failed": "वॉइस ट्रांसक्रिप्शन विफल रहा: {error}",
        "uploader_label": "रिज्यूमे अपलोड करें (PDF, DOCX, JPG, PNG — अधिकतम 10 फाइलें) *",
        "files_selected": "{count}/{max} रिज्यूमे चुने गए हैं।",
        "too_many_files": (
            "आपने {count} फाइलें अपलोड की हैं। कृपया {extra} फाइल(ें) हटाएँ ताकि अधिकतम {max} हों।"
        ),
        "rank_button": "रैंक करें",
        "clear_button": "परिणाम साफ़ करें",
        "err_missing_key": (
            "GEMINI_API_KEY सेट नहीं है। इसे `.env` या Streamlit Cloud Secrets में जोड़ें।"
        ),
        "err_missing_role": "कृपया जॉब रोल दर्ज करें।",
        "err_missing_jd": "कृपया जॉब विवरण पेस्ट करें।",
        "err_no_files": "कृपया कम से कम 1 रिज्यूमे अपलोड करें।",
        "err_max_files": "कृपया अधिकतम {max} रिज्यूमे अपलोड करें।",
        "status_extracting": "टेक्स्ट निकाला जा रहा है...",
        "status_evaluating": "`{model}` से मूल्यांकन हो रहा है (टाइमआउट 60 सेकंड)...",
        "status_done": "रैंकिंग पूरी हुई!",
        "status_partial_err": "कुछ त्रुटियों के साथ पूर्ण हुआ — नीचे त्रुटि विवरण देखें।",
        "status_none_scored": "किसी भी रिज्यूमे का स्कोर नहीं बन सका। नीचे त्रुटि विवरण देखें।",
        "results_heading": "परिणाम — {role}",
        "kpi_scored": "मूल्यांकित रिज्यूमे",
        "kpi_best": "सर्वश्रेष्ठ स्कोर",
        "kpi_average": "औसत स्कोर",
        "kpi_failed": "विफल फाइलें",
        "best_badge": "सर्वश्रेष्ठ मिलान · रैंक #1",
        "score_out_of": "स्कोर: {score} / 100",
        "top_keywords": "मिले हुए प्रमुख कीवर्ड",
        "none_listed": "कोई सूचीबद्ध नहीं",
        "chart_heading": "स्कोर तुलना",
        "chart_mode_label": "चार्ट दृश्य",
        "chart_mode_total": "कुल स्कोर",
        "chart_mode_breakdown": "श्रेणी विभाजन",
        "chart_alt_total": "100 में से कुल रिज्यूमे स्कोर की तुलना करने वाला बार चार्ट।",
        "chart_alt_breakdown": "प्रत्येक रिज्यूमे के श्रेणी-वार स्कोर की तुलना करने वाला स्टैक्ड बार चार्ट।",
        "chart_y_axis": "स्कोर",
        "table_heading": "रैंक की गई तालिका",
        "table_alt": "मूल्यांकित रिज्यूमे के स्कोर और AI अनुमान की रैंक तालिका।",
        "download_csv": "परिणाम CSV में डाउनलोड करें",
        "details_heading": "प्रत्येक रिज्यूमे का विस्तृत विवरण",
        "failed_label": "विफल",
        "rank_prefix": "रैंक #{rank}",
        "overall_summary": "समग्र सारांश",
        "meta_line": "निष्कर्षण: `{method}` · पृष्ठ: `{pages}` (OCR: `{ocr}`) · शब्द: `{words}`",
        "breakdown_heading": "स्कोर विभाजन और कारण",
        "matched_kw_heading": "मिले हुए कीवर्ड",
        "missing_kw_heading": "छूटे हुए कीवर्ड",
        "no_matched_kw": "कोई मेल खाने वाला कीवर्ड नहीं मिला।",
        "no_missing_kw": "कोई महत्वपूर्ण कीवर्ड नहीं छूटा।",
        "present_sec_heading": "मौजूद सेक्शन",
        "missing_sec_heading": "छूटे हुए सेक्शन",
        "extras_heading": "अतिरिक्त जानकारी",
        "none_detected": "कुछ नहीं मिला।",
        "all_sections_present": "सभी जाँचे गए सेक्शन मौजूद हैं।",
        "no_extras": "कोई अतिरिक्त जानकारी नहीं मिली।",
        "fairness_check_title": "निष्पक्षता जाँच",
        "ai_detector_heading": "AI-कंटेंट डिटेक्टर (केवल अनुमान)",
        "ai_detector_disclaimer": (
            "केवल अनुमान: स्वचालित AI-टेक्स्ट पहचान गलत भी हो सकती है और इसे अकेले "
            "भर्ती निर्णय के लिए उपयोग नहीं किया जाना चाहिए। यह स्कोर या रैंक को प्रभावित नहीं करता।"
        ),
        "ai_label_human": "संभवतः मानव लिखित",
        "ai_label_mixed": "मिश्रित (Mixed)",
        "ai_label_ai": "संभवतः AI लिखित",
        "ai_label_unknown": "अनुपलब्ध",
        "ai_confidence": "विश्वास स्तर: {level}",
        "ai_conf_low": "कम",
        "ai_conf_medium": "मध्यम",
        "ai_conf_high": "उच्च",
        "ai_reasons_label": "इस अनुमान के कारण",
        "preview_text_label": "निकाला गया टेक्स्ट देखें",
        "col_rank": "रैंक",
        "col_file": "फ़ाइल का नाम",
        "col_total": "कुल (/100)",
        "col_skills": "कौशल (/35)",
        "col_projects": "प्रोजेक्ट्स (/25)",
        "col_exp": "अनुभव (/15)",
        "col_sections": "सेक्शन (/15)",
        "col_edu": "सर्टिफिकेट व शिक्षा (/5)",
        "col_clarity": "स्पष्टता (/5)",
        "col_matched_kw": "मिले KW",
        "col_missing_kw": "छूटे KW",
        "col_ai_est": "AI अनुमान",
        "col_extraction": "निष्कर्षण",
        "col_status": "स्थिति",
        "status_best": "सर्वश्रेष्ठ मिलान",
        "status_scored": "मूल्यांकित",
        "status_failed": "विफल",
        "cat_skills_and_keyword_match": "कौशल और कीवर्ड मिलान",
        "cat_projects": "प्रोजेक्ट्स",
        "cat_experience_or_internships": "अनुभव / इंटर्नशिप",
        "cat_section_completeness": "सेक्शन पूर्णता",
        "cat_certificates_and_education": "सर्टिफिकेट और शिक्षा",
        "cat_clarity_and_length": "स्पष्टता और लंबाई",
        "must_have_label": "अनिवार्य कौशल (Must-have)",
        "must_have_placeholder": "जैसे, Python, FastAPI, SQL (कॉमा से अलग)",
        "nice_to_have_label": "अतिरिक्त कौशल (Nice-to-have)",
        "nice_to_have_placeholder": "जैसे, Docker, AWS, Redis (कॉमा से अलग)",
        "exp_level_label": "अनुभव स्तर",
        "exp_any": "कोई भी / निर्दिष्ट नहीं",
        "exp_entry": "फ्रेशर / एंट्री-लेवल (0–1 वर्ष)",
        "exp_junior": "जूनियर (1–3 वर्ष)",
        "exp_mid": "मिड-लेवल (3–5 वर्ष)",
        "exp_senior": "सीनियर (5+ वर्ष)",
        "redact_toggle_label": "AI को भेजने से पहले नाम, ईमेल, फ़ोन, फ़ोटो और लिंग विवरण छुपाएँ",
        "redact_toggle_help": (
            "टेक्स्ट AI को भेजने से पहले आपके सत्र में ही निजी जानकारी छुपाई जाती है। "
            "कोई भी साझा डेटाबेस उपयोग नहीं होता।"
        ),
        "redaction_summary": "गोपनीयता छुपाव लागू: {total} आइटम छुपाए गए ({details})।",
        "redaction_none": "गोपनीयता छुपाव चालू है (छुपाने योग्य कोई निजी विवरण नहीं मिला)।",
        "redaction_off": "इस रन के लिए गोपनीयता छुपाव बंद था।",
        "session_privacy_note": "केवल सत्र मोड: रिज्यूमे, नोट्स, समीक्षाएँ और ऑडिट लॉग किसी डेटाबेस में सेव नहीं होते।",
        "clear_session_button": "परिणाम व सत्र डेटा साफ़ करें",
        "interview_notes_label": "इंटरव्यू नोट्स (री-रैंक के लिए उपयोग)",
        "interview_notes_placeholder": "स्क्रीनिंग या इंटरव्यू की टिप्पणियाँ जोड़ें...",
        "rerank_button": "इंटरव्यू नोट्स के साथ री-रैंक करें",
        "rerank_help": "सेव किए गए टेक्स्ट, जॉब नियमों और इंटरव्यू नोट्स से दोबारा मूल्यांकन करता है तथा पुराना व नया स्कोर दिखाता है।",
        "status_reranking": "इंटरव्यू नोट्स के साथ री-रैंक किया जा रहा है...",
        "status_rerank_done": "री-रैंकिंग पूरी हुई! पुराना और नया स्कोर नीचे दिखाया गया है।",
        "col_old_score": "पुराना (/100)",
        "col_delta": "बदलाव",
        "col_review": "मानव समीक्षा",
        "col_notes": "इंटरव्यू नोट्स",
        "old_to_new_label": "पुराना → नया: {old} → {new} ({delta})",
        "review_heading": "मानव समीक्षा निर्णय (केवल मैन्युअल)",
        "review_unreviewed": "समीक्षा बाकी",
        "review_shortlist": "शॉर्टलिस्ट (Shortlist)",
        "review_hold": "होल्ड (Hold)",
        "review_reject": "अस्वीकृत (Reject)",
        "review_note": "Shortlist / Hold / Reject आप स्वयं चुनते हैं — ऐप कभी स्वतः निर्णय नहीं लेता।",
        "kpi_shortlisted": "शॉर्टलिस्ट किए गए",
        "kpi_hold_reject": "होल्ड / अस्वीकृत",
        "bias_heading": "पूर्वाग्रह जाँच (Bias check)",
        "bias_ok": "जॉब नियमों, कारणों या स्कोर वितरण में कोई पूर्वाग्रह संकेत नहीं मिला।",
        "bias_review": "{count} संभावित निष्पक्षता संकेत मिले — कृपया मैन्युअल समीक्षा करें।",
        "download_json": "ATS JSON डाउनलोड करें",
        "exports_heading": "परिणाम निर्यात करें",
        "audit_heading": "सत्र ऑडिट लॉग (Audit log)",
        "audit_empty": "इस सत्र में अभी कोई रैंकिंग रन नहीं है।",
        "audit_desc": "इस सत्र के प्रत्येक रन का समय, जॉब नियम, मॉडल, स्कोर, कारण, नोट्स और समीक्षा निर्णय दर्ज करता है।",
        "download_audit_json": "ऑडिट लॉग (JSON)",
        "download_audit_csv": "ऑडिट लॉग (CSV)",
        "audit_run_initial": "प्रारंभिक रैंक",
        "audit_run_rerank": "री-रैंक",
        "must_have_audit_heading": "अनिवार्य कौशल प्रमाण जाँच (कोड द्वारा गणना)",
        "mh_evidenced": "प्रमाणित (पूरे अंक)",
        "mh_listed_only": "केवल सूचीबद्ध (½ अंक)",
        "mh_missing": "अनुपस्थित (0 अंक)",
        "mh_none": "कोई नहीं",
        "mh_cap_notice": "अधिकांश अनिवार्य कौशल न होने के कारण कुल स्कोर 40/100 तक सीमित किया गया (मूल योग: {raw}/100)।",
        "mh_skills_cap_note": "अनिवार्य कौशल प्रमाण के आधार पर कौशल स्कोर {cap}/35 तक सीमित।",
    },
}


def t(lang: str, key: str, **kwargs: object) -> str:
    """Translate a key into the selected language with English fallback."""
    table = STRINGS.get(lang, STRINGS["en"])
    template = table.get(key, STRINGS["en"].get(key, key))
    return template.format(**kwargs) if kwargs else template


def ai_label_text(lang: str, canonical_label: str) -> str:
    """Map canonical AI-detector label to localized display text."""
    mapping = {
        "Likely human": "ai_label_human",
        "Mixed": "ai_label_mixed",
        "Likely AI-written": "ai_label_ai",
    }
    return t(lang, mapping.get(canonical_label, "ai_label_unknown"))


def ai_confidence_text(lang: str, canonical_confidence: str) -> str:
    """Map canonical confidence level to localized display text."""
    mapping = {
        "Low": "ai_conf_low",
        "Medium": "ai_conf_medium",
        "High": "ai_conf_high",
    }
    return t(lang, mapping.get(canonical_confidence, "ai_conf_low"))
