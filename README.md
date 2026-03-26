# PrepAI — AI Interview Coach

A Streamlit app that turns your resume and a job description into a personalised interview prep plan — with company research, STAR-method coaching, answer evaluation, and a free-form AI coach.

## Features

- **Resume parsing** — extracts your name, role, employers, skills, and achievements from a PDF or TXT
- **JD analysis** — pulls role, company, responsibilities, and requirements from any job description
- **Company dossier** — multi-source research (website + DuckDuckGo) synthesised into culture, news, interview themes, and talking points
- **Personalised questions** — 8 behavioural questions grounded in the JD requirements and your actual background
- **STAR-method tips** — per-question coaching that maps your real past projects to what the role needs
- **Answer evaluation** — score /10, STAR breakdown, strengths, areas to improve, and a model rewrite
- **Revision loop** — re-submit an improved answer and see your score delta
- **Ask the Coach** — free-form multi-turn chat with full interview context

## Quick start

```bash
git clone https://github.com/YOUR_USERNAME/PrepAI.git
cd PrepAI
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then fill in your GROQ_API_KEY
streamlit run app.py
```

Open `http://localhost:8501`.

## Environment variables

| Variable | Required | Description |
|---|---|---|
| `GROQ_API_KEY` | Yes | Free at [console.groq.com](https://console.groq.com) — uses `llama-3.1-8b-instant` |
| `OPENAI_API_KEY` | No | Fallback if Groq is unavailable |

## Project structure

```
app.py          — Streamlit UI (5-tab layout)
agent.py        — All LLM calls, web research, parsing logic
.streamlit/
  config.toml   — Theme (blue/white)
requirements.txt
.env.example
```

## Limitations

- Company scraping blocked by sites like Amazon — supplemented automatically with DuckDuckGo search
- Groq free tier has rate limits; very long answers may require retrying
- Resume parsing works best on text-selectable PDFs (not scanned images)
