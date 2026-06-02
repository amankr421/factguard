import streamlit as st
import fitz  # PyMuPDF
import requests
import json
import re
import time
from datetime import datetime


GEMINI_MODEL = "gemini-2.5-flash"


def post_json_with_retry(url, payload, timeout=30, max_attempts=3, backoff_seconds=2):
    """POST JSON with a small retry loop for transient upstream failures."""
    last_error = None
    for attempt in range(1, max_attempts + 1):
        try:
            resp = requests.post(url, json=payload, timeout=timeout)
            if resp.status_code in {429, 500, 502, 503, 504}:
                raise requests.HTTPError(f"{resp.status_code} Server Error: {resp.text[:300]}", response=resp)
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            last_error = exc
            if attempt == max_attempts:
                break
            time.sleep(backoff_seconds * attempt)
    raise last_error


def parse_gemini_json(raw_text, default_value):
    """Parse Gemini output that may include fences, extra prose, or malformed wrappers."""
    if not raw_text:
        return default_value

    cleaned = re.sub(r"```(?:json)?|```", "", raw_text, flags=re.IGNORECASE).strip()

    candidates = [cleaned]
    array_match = re.search(r"\[[\s\S]*\]", cleaned)
    if array_match:
        candidates.append(array_match.group(0))
    object_match = re.search(r"\{[\s\S]*\}", cleaned)
    if object_match:
        candidates.append(object_match.group(0))

    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue

    return default_value

# ─── Page Config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="FactGuard – AI Fact Checker",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── Custom CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

.main-header {
    background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
    padding: 2.5rem 2rem;
    border-radius: 16px;
    margin-bottom: 2rem;
    text-align: center;
    border: 1px solid rgba(255,255,255,0.08);
}

.main-header h1 {
    color: #e94560;
    font-size: 2.8rem;
    font-weight: 700;
    margin: 0;
    letter-spacing: -0.5px;
}

.main-header p {
    color: #a8b2d8;
    font-size: 1.05rem;
    margin: 0.5rem 0 0 0;
}

.claim-card {
    background: #0d1117;
    border: 1px solid #21262d;
    border-radius: 12px;
    padding: 1.2rem 1.5rem;
    margin: 0.8rem 0;
    transition: border-color 0.2s;
}

.claim-card:hover {
    border-color: #444d56;
}

.verdict-verified {
    background: linear-gradient(135deg, #0d2b1d, #0d1b0d);
    border-left: 4px solid #2ea043;
    border-radius: 0 10px 10px 0;
}

.verdict-inaccurate {
    background: linear-gradient(135deg, #2b1d0d, #1f1500);
    border-left: 4px solid #d29922;
    border-radius: 0 10px 10px 0;
}

.verdict-false {
    background: linear-gradient(135deg, #2b0d0d, #1f0000);
    border-left: 4px solid #f85149;
    border-radius: 0 10px 10px 0;
}

.verdict-unverified {
    background: linear-gradient(135deg, #1a1a2e, #16213e);
    border-left: 4px solid #58a6ff;
    border-radius: 0 10px 10px 0;
}

.badge {
    display: inline-block;
    padding: 3px 10px;
    border-radius: 20px;
    font-size: 0.75rem;
    font-weight: 600;
    letter-spacing: 0.5px;
    text-transform: uppercase;
}

.badge-verified   { background: #2ea043; color: white; }
.badge-inaccurate { background: #d29922; color: white; }
.badge-false      { background: #f85149; color: white; }
.badge-unverified { background: #58a6ff; color: white; }

.stat-box {
    background: #161b22;
    border: 1px solid #21262d;
    border-radius: 12px;
    padding: 1.2rem;
    text-align: center;
}

.stat-number {
    font-size: 2rem;
    font-weight: 700;
    margin: 0;
}

.stat-label {
    font-size: 0.8rem;
    color: #8b949e;
    margin: 0;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}

.info-box {
    background: #161b22;
    border: 1px solid #30363d;
    border-radius: 10px;
    padding: 1rem 1.2rem;
    margin: 0.5rem 0;
    font-size: 0.88rem;
    color: #c9d1d9;
}

.source-chip {
    display: inline-block;
    background: #21262d;
    border: 1px solid #30363d;
    border-radius: 20px;
    padding: 2px 10px;
    font-size: 0.75rem;
    color: #58a6ff;
    margin: 2px;
    cursor: pointer;
}

.progress-step {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 12px;
    border-radius: 8px;
    background: #161b22;
    margin: 4px 0;
    font-size: 0.88rem;
    color: #c9d1d9;
}

.step-done { color: #2ea043; }
.step-active { color: #e94560; }
</style>
""", unsafe_allow_html=True)


# ─── API Keys from Secrets ────────────────────────────────────────────────────
def get_secret(key):
    try:
        return st.secrets[key]
    except Exception:
        return None


# ─── PDF Text Extraction ───────────────────────────────────────────────────────
def extract_text_from_pdf(uploaded_file):
    """Extract all text from uploaded PDF using PyMuPDF."""
    pdf_bytes = uploaded_file.read()
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    full_text = ""
    for page in doc:
        full_text += page.get_text() + "\n"
    doc.close()
    return full_text.strip()


# ─── Gemini: Extract Claims ────────────────────────────────────────────────────
def extract_claims_with_gemini(text, api_key):
    """
    Uses Gemini to pull specific verifiable claims (stats, dates, figures) from text.
    Returns a list of claim dicts.
    """
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={api_key}"

    prompt = f"""You are a precise claim extractor for a fact-checking tool.

From the following document text, extract ALL specific verifiable claims — especially:
- Statistics and percentages (e.g., "70% of users prefer X")
- Financial figures (e.g., "revenue of $5 billion")
- Dates and years (e.g., "launched in 2019")
- Named facts about companies, products, or people
- Technical specifications or rankings

Return ONLY a valid JSON array. No markdown, no extra text. Format:
[
  {{
    "claim_id": 1,
    "claim_text": "exact claim as stated in document",
    "category": "statistic|financial|date|technical|ranking|other",
    "entities": ["list", "of", "key", "entities"]
  }}
]

Extract up to 12 claims. If fewer exist, return all of them.

DOCUMENT TEXT:
{text[:6000]}
"""

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 2000}
    }

    resp = post_json_with_retry(url, payload, timeout=30, max_attempts=3, backoff_seconds=2)
    raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
    parsed = parse_gemini_json(raw, default_value=[])
    return parsed if isinstance(parsed, list) else []


# ─── Tavily: Live Web Search ───────────────────────────────────────────────────
def search_web(query, tavily_key, num_results=5):
    """Search the live web using Tavily Search API."""
    url = "https://api.tavily.com/search"
    payload = {
        "api_key": tavily_key,
        "query": query,
        "search_depth": "advanced",
        "max_results": num_results,
        "include_answer": True,
    }
    resp = requests.post(url, json=payload, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    answer = data.get("answer", "")
    sources = [{"title": r.get("title", ""), "url": r.get("url", ""), "content": r.get("content", "")} for r in data.get("results", [])]
    return answer, sources


# ─── Gemini: Verify Claim ──────────────────────────────────────────────────────
def verify_claim_with_gemini(claim, web_answer, sources_text, api_key):
    """
    Cross-references a claim against live web evidence.
    Returns verdict dict.
    """
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={api_key}"

    prompt = f"""You are a rigorous fact-checker. Compare the claim against the web evidence below.

CLAIM: "{claim['claim_text']}"

WEB EVIDENCE SUMMARY: {web_answer}

TOP SOURCES:
{sources_text[:3000]}

Based on the evidence, return ONLY valid JSON (no markdown):
{{
  "verdict": "Verified|Inaccurate|False|Unverified",
  "confidence": 0-100,
  "explanation": "1-2 sentence explanation of your verdict",
  "correct_info": "If Inaccurate or False, state the correct fact. If Verified, state 'Claim matches evidence.' If Unverified, state 'Insufficient evidence found.'",
  "evidence_quality": "Strong|Moderate|Weak"
}}

Verdict guide:
- Verified: claim matches current evidence
- Inaccurate: claim is outdated or partially wrong
- False: claim contradicts evidence
- Unverified: not enough evidence found
"""

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 600}
    }

    resp = post_json_with_retry(url, payload, timeout=30, max_attempts=3, backoff_seconds=2)
    raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
    parsed = parse_gemini_json(
        raw,
        default_value={
            "verdict": "Unverified",
            "confidence": 0,
            "explanation": "Could not parse Gemini response.",
            "correct_info": "Could not verify.",
            "evidence_quality": "Weak",
        },
    )

    if not isinstance(parsed, dict):
        return {
            "verdict": "Unverified",
            "confidence": 0,
            "explanation": "Could not parse Gemini response.",
            "correct_info": "Could not verify.",
            "evidence_quality": "Weak",
        }

    return parsed


# ─── Main Pipeline ─────────────────────────────────────────────────────────────
def run_factcheck_pipeline(pdf_text, gemini_key, tavily_key, progress_placeholder):
    results = []

    with progress_placeholder.container():
        st.markdown("#### ⚙️ Processing Pipeline")

        # Step 1: Extract claims
        step1 = st.empty()
        step1.markdown('<div class="progress-step step-active">🔄 Step 1: Extracting claims from PDF...</div>', unsafe_allow_html=True)
        claims = extract_claims_with_gemini(pdf_text, gemini_key)
        step1.markdown(f'<div class="progress-step step-done">✅ Step 1: Found {len(claims)} verifiable claims</div>', unsafe_allow_html=True)
        time.sleep(0.3)

        st.markdown(f"**Extracted {len(claims)} claims** — verifying each against live web...")
        prog_bar = st.progress(0)

        for i, claim in enumerate(claims):
            step_ph = st.empty()
            step_ph.markdown(f'<div class="progress-step step-active">🔍 Checking claim {i+1}/{len(claims)}: "{claim["claim_text"][:60]}..."</div>', unsafe_allow_html=True)

            try:
                # Build smart search query
                entities = " ".join(claim.get("entities", [])[:3])
                query = f"{claim['claim_text']} {entities}"[:200]

                web_answer, sources = search_web(query, tavily_key)
                sources_text = "\n".join([f"Source: {s['title']}\n{s['content'][:300]}" for s in sources[:4]])

                verdict_data = verify_claim_with_gemini(claim, web_answer, sources_text, gemini_key)

                results.append({
                    "claim": claim,
                    "verdict": verdict_data,
                    "sources": sources[:4],
                    "web_answer": web_answer,
                })

                v = verdict_data.get("verdict", "Unverified")
                icon = {"Verified": "✅", "Inaccurate": "⚠️", "False": "❌", "Unverified": "🔵"}.get(v, "🔵")
                step_ph.markdown(f'<div class="progress-step step-done">{icon} Claim {i+1}: {v}</div>', unsafe_allow_html=True)

            except Exception as e:
                results.append({
                    "claim": claim,
                    "verdict": {"verdict": "Unverified", "confidence": 0, "explanation": f"Error: {str(e)}", "correct_info": "Could not verify.", "evidence_quality": "Weak"},
                    "sources": [],
                    "web_answer": "",
                })
                step_ph.markdown(f'<div class="progress-step">⚠️ Claim {i+1}: Could not verify</div>', unsafe_allow_html=True)

            prog_bar.progress((i + 1) / len(claims))
            time.sleep(0.5)

        st.markdown('<div class="progress-step step-done">🎉 Analysis complete!</div>', unsafe_allow_html=True)

    return results


# ─── Display Results ───────────────────────────────────────────────────────────
def display_results(results):
    # Summary stats
    counts = {"Verified": 0, "Inaccurate": 0, "False": 0, "Unverified": 0}
    for r in results:
        v = r["verdict"].get("verdict", "Unverified")
        counts[v] = counts.get(v, 0) + 1

    st.markdown("---")
    st.markdown("## 📊 Summary Dashboard")

    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.markdown(f'<div class="stat-box"><p class="stat-number" style="color:#c9d1d9">{len(results)}</p><p class="stat-label">Total Claims</p></div>', unsafe_allow_html=True)
    with col2:
        st.markdown(f'<div class="stat-box"><p class="stat-number" style="color:#2ea043">{counts["Verified"]}</p><p class="stat-label">Verified</p></div>', unsafe_allow_html=True)
    with col3:
        st.markdown(f'<div class="stat-box"><p class="stat-number" style="color:#d29922">{counts["Inaccurate"]}</p><p class="stat-label">Inaccurate</p></div>', unsafe_allow_html=True)
    with col4:
        st.markdown(f'<div class="stat-box"><p class="stat-number" style="color:#f85149">{counts["False"]}</p><p class="stat-label">False</p></div>', unsafe_allow_html=True)
    with col5:
        st.markdown(f'<div class="stat-box"><p class="stat-number" style="color:#58a6ff">{counts["Unverified"]}</p><p class="stat-label">Unverified</p></div>', unsafe_allow_html=True)

    # Accuracy score
    total = len(results)
    if total > 0:
        score = round((counts["Verified"] / total) * 100)
        problem = round(((counts["False"] + counts["Inaccurate"]) / total) * 100)
        st.markdown(f"""
        <div style="background:#161b22;border:1px solid #30363d;border-radius:12px;padding:1rem 1.5rem;margin:1rem 0;">
            <b>📈 Document Accuracy Score: {score}%</b> &nbsp;|&nbsp;
            <b style="color:#f85149">🚨 Problematic Claims: {problem}%</b>
        </div>
        """, unsafe_allow_html=True)

    # Detailed results
    st.markdown("---")
    st.markdown("## 🔍 Detailed Claim Analysis")

    verdict_order = ["False", "Inaccurate", "Unverified", "Verified"]
    sorted_results = sorted(results, key=lambda x: verdict_order.index(x["verdict"].get("verdict", "Unverified")) if x["verdict"].get("verdict", "Unverified") in verdict_order else 3)

    for i, r in enumerate(sorted_results):
        claim = r["claim"]
        verdict_data = r["verdict"]
        sources = r["sources"]

        v = verdict_data.get("verdict", "Unverified")
        css_class = {"Verified": "verdict-verified", "Inaccurate": "verdict-inaccurate", "False": "verdict-false", "Unverified": "verdict-unverified"}.get(v, "verdict-unverified")
        badge_class = f"badge-{v.lower()}"
        confidence = verdict_data.get("confidence", 0)
        icon = {"Verified": "✅", "Inaccurate": "⚠️", "False": "❌", "Unverified": "🔵"}.get(v, "🔵")

        with st.expander(f"{icon} Claim {i+1}: {claim['claim_text'][:80]}{'...' if len(claim['claim_text']) > 80 else ''}", expanded=(v in ["False", "Inaccurate"])):
            st.markdown(f"""
            <div class="claim-card {css_class}">
                <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:0.8rem;">
                    <div style="flex:1;">
                        <span style="font-size:0.75rem;color:#8b949e;text-transform:uppercase;letter-spacing:0.5px;">Original Claim</span>
                        <p style="color:#e6edf3;font-size:0.95rem;margin:4px 0 0 0;">"{claim['claim_text']}"</p>
                    </div>
                    <div style="text-align:right;margin-left:1rem;">
                        <span class="badge {badge_class}">{v}</span>
                        <p style="color:#8b949e;font-size:0.75rem;margin:4px 0 0 0;">Confidence: {confidence}%</p>
                    </div>
                </div>
            </div>
            """, unsafe_allow_html=True)

            col_a, col_b = st.columns(2)
            with col_a:
                st.markdown(f"""
                <div class="info-box">
                    <b style="color:#e6edf3;">🧠 Analysis</b><br>
                    {verdict_data.get('explanation', 'N/A')}
                </div>
                """, unsafe_allow_html=True)
            with col_b:
                ci = verdict_data.get('correct_info', '')
                color = "#2ea043" if v == "Verified" else "#d29922" if v == "Inaccurate" else "#f85149" if v == "False" else "#58a6ff"
                st.markdown(f"""
                <div class="info-box" style="border-left: 3px solid {color};">
                    <b style="color:#e6edf3;">📌 Correct Information</b><br>
                    {ci}
                </div>
                """, unsafe_allow_html=True)

            if sources:
                st.markdown("**🔗 Sources Used:**")
                chips_html = " ".join([f'<a href="{s["url"]}" target="_blank" class="source-chip">{s["title"][:40] if s["title"] else s["url"][:40]}</a>' for s in sources[:4]])
                st.markdown(chips_html, unsafe_allow_html=True)

            # Category and evidence quality
            st.markdown(f"""
            <div style="margin-top:0.5rem;display:flex;gap:8px;flex-wrap:wrap;">
                <span style="background:#21262d;border-radius:6px;padding:2px 8px;font-size:0.75rem;color:#8b949e;">
                    Category: {claim.get('category','N/A').title()}
                </span>
                <span style="background:#21262d;border-radius:6px;padding:2px 8px;font-size:0.75rem;color:#8b949e;">
                    Evidence: {verdict_data.get('evidence_quality','N/A')}
                </span>
            </div>
            """, unsafe_allow_html=True)

    # Export
    st.markdown("---")
    export_data = []
    for r in results:
        export_data.append({
            "Claim": r["claim"]["claim_text"],
            "Category": r["claim"].get("category", ""),
            "Verdict": r["verdict"].get("verdict", ""),
            "Confidence (%)": r["verdict"].get("confidence", 0),
            "Explanation": r["verdict"].get("explanation", ""),
            "Correct Info": r["verdict"].get("correct_info", ""),
        })

    import pandas as pd
    df = pd.DataFrame(export_data)
    csv = df.to_csv(index=False)
    st.download_button(
        label="📥 Download Full Report (CSV)",
        data=csv,
        file_name=f"factcheck_report_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
        mime="text/csv",
        use_container_width=True,
    )


# ─── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## ⚙️ Configuration")

    st.markdown("### 🔑 API Keys")
    gemini_key = get_secret("GEMINI_API_KEY") or st.text_input("Gemini API Key", type="password", placeholder="AIza...")
    tavily_key = get_secret("TAVILY_API_KEY") or st.text_input("Tavily API Key", type="password", placeholder="tvly-...")

    st.markdown("---")
    st.markdown("### 📖 How It Works")
    st.markdown("""
    1. **Upload** any PDF document
    2. **AI extracts** all verifiable claims
    3. **Live web search** cross-references each claim
    4. **Verdict** issued for each claim
    5. **Download** full report
    """)

    st.markdown("---")
    st.markdown("### 🏷️ Verdict Guide")
    st.markdown("""
    - ✅ **Verified** — Matches current evidence  
    - ⚠️ **Inaccurate** — Outdated or partially wrong  
    - ❌ **False** — Contradicts evidence  
    - 🔵 **Unverified** — Insufficient evidence  
    """)

    st.markdown("---")
    st.caption("Built for CogCulture Assessment • FactGuard v1.0")


# ─── Main UI ───────────────────────────────────────────────────────────────────
st.markdown("""
<div class="main-header">
    <h1>🔍 FactGuard</h1>
    <p>AI-Powered Fact Checking Agent · Extract → Verify → Report</p>
</div>
""", unsafe_allow_html=True)

col_upload, col_info = st.columns([2, 1])

with col_upload:
    st.markdown("### 📄 Upload Your PDF")
    uploaded_file = st.file_uploader(
        "Drop a PDF document to fact-check",
        type=["pdf"],
        help="The tool will extract specific claims (statistics, dates, figures) and verify them against live web data."
    )

with col_info:
    st.markdown("### 🎯 What Gets Checked?")
    st.markdown("""
    <div class="info-box">
    • Statistics & percentages<br>
    • Financial figures & revenue<br>
    • Dates, years & timelines<br>
    • Company/product facts<br>
    • Technical specifications<br>
    • Market rankings & data
    </div>
    """, unsafe_allow_html=True)

if uploaded_file:
    st.markdown("---")

    if not gemini_key:
        st.error("⚠️ Please enter your Gemini API Key in the sidebar.")
        st.stop()
    if not tavily_key:
        st.error("⚠️ Please enter your Tavily API Key in the sidebar.")
        st.stop()

    col_btn, col_meta = st.columns([1, 2])
    with col_btn:
        start = st.button("🚀 Start Fact-Checking", use_container_width=True, type="primary")
    with col_meta:
        st.markdown(f"""
        <div class="info-box">
            📁 <b>{uploaded_file.name}</b> · {round(uploaded_file.size/1024, 1)} KB
        </div>
        """, unsafe_allow_html=True)

    if start:
        with st.spinner("Reading PDF..."):
            pdf_text = extract_text_from_pdf(uploaded_file)

        if not pdf_text.strip():
            st.error("Could not extract text from this PDF. It may be a scanned/image-only document.")
            st.stop()

        with st.expander("📝 Extracted Text Preview", expanded=False):
            st.text_area("", pdf_text[:2000] + ("..." if len(pdf_text) > 2000 else ""), height=200, disabled=True)

        progress_placeholder = st.empty()
        results = run_factcheck_pipeline(pdf_text, gemini_key, tavily_key, progress_placeholder)
        progress_placeholder.empty()

        if results:
            display_results(results)
        else:
            st.warning("No claims could be extracted from this document.")

else:
    st.markdown("""
    <div style="text-align:center;padding:3rem;color:#8b949e;">
        <div style="font-size:3rem;">📂</div>
        <p>Upload a PDF to begin fact-checking</p>
        <p style="font-size:0.85rem;">Supports marketing reports, news articles, research papers, and more</p>
    </div>
    """, unsafe_allow_html=True)



