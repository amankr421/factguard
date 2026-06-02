# 🔍 FactGuard – AI Fact-Checking Agent

> Automatically extract, verify, and report on factual claims in any PDF document using live web data.

---

## 🚀 Live Demo

**[→ Open FactGuard App](https://your-app.streamlit.app)** ← *(replace after deployment)*

---

## 📌 What It Does

FactGuard is a three-stage fact-checking pipeline:

| Stage | What Happens |
|-------|-------------|
| **Extract** | Gemini AI reads your PDF and identifies specific verifiable claims — statistics, financial figures, dates, and technical facts |
| **Verify** | Each claim is searched on the live web via Tavily Search API |
| **Report** | Every claim gets a verdict: ✅ Verified / ⚠️ Inaccurate / ❌ False / 🔵 Unverified |

---

## 🧱 Tech Stack

- **Frontend**: Streamlit
- **AI Model**: Google Gemini 1.5 Flash (claim extraction + verification)
- **Web Search**: Tavily Search API (live web data)
- **PDF Parsing**: PyMuPDF (fitz)
- **Deployment**: Streamlit Cloud

---

## 🔑 Get Free API Keys (5 minutes)

### 1. Gemini API Key (Free)
1. Go to [https://aistudio.google.com/app/apikey](https://aistudio.google.com/app/apikey)
2. Sign in with Google
3. Click **"Create API Key"**
4. Copy the key (starts with `AIza...`)

### 2. Tavily API Key (Free — 1000 searches/month)
1. Go to [https://app.tavily.com/sign-up](https://app.tavily.com/sign-up)
2. Sign up with email
3. Find your API key on the dashboard (starts with `tvly-...`)

---

## 🛠️ Run Locally

```bash
# 1. Clone the repo
git clone https://github.com/yourusername/factguard.git
cd factguard

# 2. Install dependencies
pip install -r requirements.txt

# 3. Add your API keys
# Edit .streamlit/secrets.toml:
# GEMINI_API_KEY = "AIza..."
# TAVILY_API_KEY = "tvly-..."

# 4. Run
streamlit run app.py
```

---

## ☁️ Deploy on Streamlit Cloud (Free)

1. Push this repo to GitHub
2. Go to [share.streamlit.io](https://share.streamlit.io)
3. Click **"New app"** → select your repo → `app.py`
4. Go to **Settings → Secrets** and add:
   ```
   GEMINI_API_KEY = "AIza..."
   TAVILY_API_KEY = "tvly-..."
   ```
5. Click **Deploy** — your app goes live in ~2 minutes!

---

## 📁 Project Structure

```
factguard/
├── app.py               # Main Streamlit application
├── requirements.txt     # Python dependencies
├── .streamlit/
│   └── secrets.toml     # API keys (DO NOT commit real keys)
└── README.md
```

---

## 🧪 How We Test (Trap Document)

The app is designed to catch:
- **Outdated statistics** (e.g., "ChatGPT has 10M users" — now outdated)
- **False financial figures** (e.g., wrong revenue numbers)
- **Incorrect dates** (e.g., wrong year for a product launch)
- **Fabricated facts** (hallucinated stats with no real-world basis)

Each claim gets a confidence score (0–100%) and links to the sources used.

---

## 💡 Architecture

```
PDF Upload
    ↓
PyMuPDF → Extract Raw Text
    ↓
Gemini 1.5 Flash → Identify Claims (JSON)
    ↓
For each claim:
    Tavily Search → Live Web Evidence
    ↓
    Gemini 1.5 Flash → Cross-reference → Verdict
    ↓
Results Dashboard + CSV Export
```

---

## ⚠️ Limitations

- Works best with text-based PDFs (not scanned images)
- Tavily free tier: 1000 searches/month
- Gemini free tier: 15 requests/minute
- Very recent events (last 24–48 hours) may have limited web coverage

---

## 📄 License

MIT License — free to use and modify.

---

*Built as part of the CogCulture Product Management Internship Assessment.*
