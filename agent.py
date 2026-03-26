import json
import logging
import os
import re
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

load_dotenv(".env")

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")


def _escape_control_chars_in_strings(text: str) -> str:
    """Walk JSON text char-by-char and escape literal control characters inside string values."""
    result = []
    in_string = False
    i = 0
    while i < len(text):
        c = text[i]
        if c == "\\" and in_string:
            # Already-escaped sequence — pass both chars through unchanged
            result.append(c)
            i += 1
            if i < len(text):
                result.append(text[i])
                i += 1
            continue
        if c == '"':
            in_string = not in_string
            result.append(c)
            i += 1
            continue
        if in_string:
            if c == "\n":
                result.append("\\n")
            elif c == "\r":
                result.append("\\r")
            elif c == "\t":
                result.append("\\t")
            else:
                result.append(c)
        else:
            result.append(c)
        i += 1
    return "".join(result)


def parse_json_response(raw: str):
    """Extract and parse JSON from an LLM response.

    Handles: markdown fences, leading/trailing prose, literal newlines inside strings.
    """
    text = raw.strip()

    # Strip markdown code fences (```json ... ``` or ``` ... ```)
    if text.startswith("```"):
        lines = text.split("\n")
        lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    # Find first { or [ if the model added prose before the JSON
    if not (text.startswith("{") or text.startswith("[")):
        brace = text.find("{")
        bracket = text.find("[")
        candidates = [i for i in (brace, bracket) if i != -1]
        if not candidates:
            raise ValueError(f"No JSON object found in LLM response: {text[:200]}")
        text = text[min(candidates):]

    # Trim trailing prose after the closing brace/bracket
    if text.startswith("{"):
        end = text.rfind("}")
        if end != -1:
            text = text[: end + 1]
    elif text.startswith("["):
        end = text.rfind("]")
        if end != -1:
            text = text[: end + 1]

    # Escape literal control characters inside string values before parsing
    text = _escape_control_chars_in_strings(text)

    return json.loads(text)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
logger.addHandler(handler)


def normalize_url(user_input: str) -> str:
    if not user_input.startswith("http"):
        user_input = "https://" + user_input
    return user_input


def fetch_website(url: str, timeout=12) -> str:
    url = normalize_url(url)
    resp = requests.get(url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"}, verify=False)
    resp.raise_for_status()
    return resp.text


def extract_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for script in soup(["script", "style", "noscript"]):
        script.decompose()
    text = soup.get_text(separator=" ")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_metadata(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    meta = {}
    title = soup.title.string if soup.title else None
    description = None
    d = soup.find("meta", attrs={"name": "description"})
    if d and d.get("content"):
        description = d.get("content")
    meta["title"] = title
    meta["description"] = description
    return meta


def smart_truncate(text: str, limit: int = 3000) -> str:
    if len(text) <= limit:
        return text
    chunk = text[:limit]
    last_space = chunk.rfind(" ")
    return chunk[:last_space] if last_space > 0 else chunk


def search_duckduckgo(query: str, max_chars: int = 1200) -> str:
    """Return a text snippet from DuckDuckGo HTML search results for the given query."""
    url = f"https://html.duckduckgo.com/html/?q={query.replace(' ', '+')}"
    try:
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10, verify=False)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        snippets = []
        for result in soup.select(".result__snippet"):
            text = result.get_text(separator=" ").strip()
            if text:
                snippets.append(text)
            if sum(len(s) for s in snippets) >= max_chars:
                break
        return " ".join(snippets)[:max_chars]
    except Exception as e:
        logger.warning(f"search_duckduckgo failed for '{query}': {e}")
        return ""


def research_company_for_interview(company_name: str, company_url: str = "") -> dict:
    """Gather multi-source intelligence about a company and synthesize an interview prep dossier."""
    gathered_text = f"Company: {company_name}\n\n"

    # 1. Company website
    if company_url:
        for url in [company_url, company_url.rstrip("/") + "/about"]:
            try:
                html = fetch_website(url)
                page_text = smart_truncate(extract_text(html), limit=2000)
                if len(page_text) > 300:
                    gathered_text += f"[Company website]\n{page_text}\n\n"
                    break
            except Exception:
                continue

    # 2. Recent news
    news_text = search_duckduckgo(f"{company_name} company news 2024 2025", max_chars=1000)
    if news_text:
        gathered_text += f"[Recent news]\n{news_text}\n\n"

    # 3. Culture & employee sentiment
    culture_text = search_duckduckgo(f"{company_name} company culture values employees glassdoor", max_chars=800)
    if culture_text:
        gathered_text += f"[Culture & reviews]\n{culture_text}\n\n"

    # 4. Interview experience
    interview_text = search_duckduckgo(f"{company_name} interview experience questions process", max_chars=800)
    if interview_text:
        gathered_text += f"[Interview experience]\n{interview_text}\n\n"

    prompt = (
        f"You are an interview preparation coach. Using the research below about {company_name}, "
        "create a comprehensive interview prep dossier. Return ONLY raw JSON with these exact keys:\n"
        '{\n'
        '  "company_summary": "2-3 sentences on what they do and their market position",\n'
        '  "what_they_do": "specific description of their core product or service",\n'
        '  "industry": "industry/sector",\n'
        '  "company_size": "headcount or stage if known",\n'
        '  "founded": "year if known, else empty string",\n'
        '  "headquarters": "city/country",\n'
        '  "target_customer": "who buys from them",\n'
        '  "key_products": ["product1", "product2"],\n'
        '  "competitors": ["competitor1", "competitor2"],\n'
        '  "culture_values": "paragraph: what they value, working style, how they describe their team",\n'
        '  "notable_perks_or_facts": ["fact1", "fact2"],\n'
        '  "leadership": "CEO and key leaders names/roles if known",\n'
        '  "recent_news": ["news item 1", "news item 2", "news item 3"],\n'
        '  "why_work_here_talking_points": ["compelling reason 1", "compelling reason 2", "compelling reason 3"],\n'
        '  "common_interview_themes": ["theme or value they test for 1", "theme 2", "theme 3"],\n'
        '  "interview_tips": "3-4 specific, actionable tips for interviewing at this company"\n'
        '}\n\n'
        f"Research:\n{gathered_text[:4000]}"
    )

    try:
        raw = call_llm(prompt, max_tokens=1400)
        data = parse_json_response(raw)
        if isinstance(data, dict):
            data["_sources_used"] = bool(company_url or news_text or culture_text)
            return data
    except Exception as e:
        logger.warning(f"research_company_for_interview LLM failed: {e}")

    # Fallback: still return structure so UI doesn't break
    return {
        "company_summary": "",
        "what_they_do": "",
        "industry": "",
        "company_size": "",
        "founded": "",
        "headquarters": "",
        "target_customer": "",
        "key_products": [],
        "competitors": [],
        "culture_values": "",
        "notable_perks_or_facts": [],
        "leadership": "",
        "recent_news": [],
        "why_work_here_talking_points": [],
        "common_interview_themes": [],
        "interview_tips": "",
        "_sources_used": False,
    }


def build_prompt_stage(stage: int, raw_text: str, company: str = "") -> str:
    if stage == 1:
        return (
            f"You are a research assistant. Given the website text for {company}, extract basic info as valid JSON only. No extra text.\n"
            '{"company": "...", "company_summary": "...", "industry": "...", "target_customer": "..."}\n'
            f"Text:\n{raw_text[:4000]}"
        )
    if stage == 2:
        return (
            f"Based on company info and text for {company}, return valid JSON arrays only. No extra text.\n"
            '{"growth_signals": ["..."], "pain_points": ["..."], "opportunities": ["..."]}\n'
            f"Text:\n{raw_text[:4000]}"
        )
    if stage == 3:
        return (
            f"Synthesize the analysis for {company} into final JSON only. Include all fields: company_summary, industry, target_customer, key_signals, pain_points, opportunities, culture_values, recent_news, interview_tips, confidence_score.\n"
            "{\n"
            '  "company_summary": "brief summary",\n'
            '  "industry": "industry",\n'
            '  "target_customer": "customers",\n'
            '  "key_signals": ["signal1"],\n'
            '  "pain_points": ["point1"],\n'
            '  "opportunities": ["opp1"],\n'
            '  "culture_values": "describe company culture and values",\n'
            '  "recent_news": "recent developments or news",\n'
            '  "interview_tips": "tips for interviewing at this company",\n'
            '  "confidence_score": 0.8\n'
            "}\n"
            f"Text:\n{raw_text[:4000]}"
        )
    raise ValueError("Invalid stage")


def call_llm(prompt: str, max_tokens: int = 800, model: str = "llama-3.1-8b-instant") -> str:
    if GROQ_API_KEY:
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": 0.2,
            "stream": False,
        }
        resp = requests.post(url, json=payload, headers=headers, timeout=30)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    if OPENAI_API_KEY:
        import openai

        openai.api_key = OPENAI_API_KEY
        r = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
            temperature=0.2,
        )
        return r.choices[0].message.content

    raise RuntimeError("No LLM API key set. Please set GROQ_API_KEY or OPENAI_API_KEY")


def chain_analysis(raw_text: str, company: str = "") -> dict:
    try:
        stage1 = call_llm(build_prompt_stage(1, raw_text, company))
        stage1_data = parse_json_response(stage1)
    except:
        stage1_data = {"company": company, "company_summary": "", "industry": "", "target_customer": ""}

    try:
        stage2_prompt = f"Company info: {json.dumps(stage1_data)}\n" + build_prompt_stage(2, raw_text, company)
        stage2 = call_llm(stage2_prompt)
        stage2_data = parse_json_response(stage2)
    except:
        stage2_data = {"growth_signals": [], "pain_points": [], "opportunities": []}

    try:
        stage3_prompt = f"Stage1: {json.dumps(stage1_data)}\nStage2: {json.dumps(stage2_data)}\n" + build_prompt_stage(3, raw_text, company)
        stage3 = call_llm(stage3_prompt)
        final = parse_json_response(stage3)
        # Ensure new fields
        final.setdefault("culture_values", "")
        final.setdefault("recent_news", "")
        final.setdefault("interview_tips", "")
        return final
    except:
        return {
            "company_summary": stage1_data.get("company_summary", ""),
            "industry": stage1_data.get("industry", ""),
            "target_customer": stage1_data.get("target_customer", ""),
            "key_signals": stage2_data.get("growth_signals", []),
            "pain_points": stage2_data.get("pain_points", []),
            "opportunities": stage2_data.get("opportunities", []),
            "culture_values": f"{company} values innovation and customer focus.",
            "recent_news": f"{company} is expanding in AI and cloud services.",
            "interview_tips": f"For {company}, prepare STAR stories aligned with their principles.",
            "confidence_score": 0.3,
        }

def parse_resume_structured(resume_text: str) -> dict:
    """Use LLM to extract structured background from resume text."""
    prompt = (
        "Analyze this resume and extract the candidate's background as JSON with exactly these keys:\n"
        "- name: candidate's full name\n"
        "- current_role: most recent job title\n"
        "- employers: list of company names the candidate has worked at (in chronological order, most recent first)\n"
        "- years_of_experience: estimated total years of relevant experience as a string\n"
        "- key_skills: list of top technical skills and tools\n"
        "- key_achievements: list of 3-5 notable achievements with impact (include metrics where available)\n"
        "- domains: list of domains or industries the candidate has experience in\n"
        "Return valid JSON only. No extra text.\n\n"
        f"Resume:\n{resume_text[:4000]}"
    )
    fallback = {
        "name": "",
        "current_role": "",
        "employers": [],
        "years_of_experience": "",
        "key_skills": [],
        "key_achievements": [],
        "domains": [],
    }
    try:
        raw = call_llm(prompt, max_tokens=600)
        parsed = parse_json_response(raw)
        if isinstance(parsed, dict):
            for key in fallback:
                parsed.setdefault(key, fallback[key])
            return parsed
    except Exception:
        pass
    return fallback


def parse_resume_file(file_path: str) -> str:
    from PyPDF2 import PdfReader

    if file_path.lower().endswith('.pdf'):
        text = ''
        with open(file_path, 'rb') as f:
            reader = PdfReader(f)
            for page in reader.pages:
                page_text = page.extract_text() or ''
                text += page_text + '\n'
        return text.strip()

    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        return f.read()


def parse_jd(jd_text: str) -> dict:
    # Use LLM to extract structured JD summary
    prompt = (
        "Extract the most relevant information from this job description as JSON with keys:"
        " role, company, location, responsibilities, requirements, nice_to_have."
        " Be concise and return valid JSON only. No extra text. Focus on extracting the exact company name from the text.\n"
        f"Job Description:\n{jd_text[:4500]}"
    )

    fallback = {
        "role": "",
        "company": "",
        "location": "",
        "responsibilities": [],
        "requirements": [],
        "nice_to_have": [],
    }

    try:
        raw = call_llm(prompt)
        parsed = parse_json_response(raw)
        # ensure all expected keys exist
        for key in fallback.keys():
            parsed.setdefault(key, fallback[key])
        return parsed
    except Exception:
        pass

    # heuristic fallback: improved regex to detect role/company.
    role_match = re.search(r"(Senior|Lead|Staff|Principal|Junior|Data Engineer|Software Engineer|Product Manager)", jd_text, re.IGNORECASE)
    company_match = re.search(r"(?i)(Amazon|Google|Microsoft|Stripe|Netflix|Meta|Apple|Uber|Lyft|Tesla)", jd_text)  # common companies
    if not company_match:
        company_match = re.search(r"(?i)at\s+([A-Z][A-Za-z0-9&.-]+)", jd_text)

    fallback["role"] = role_match.group(0) if role_match else ""
    fallback["company"] = company_match.group(1) if company_match else ""

    return fallback


def scrape_interview_questions(company: str, role: str) -> list:
    """Scrape interview questions for this role/company from public sources."""
    role_safe = role.replace(" ", "+")
    company_safe = company.replace(" ", "+")
    sources = [
        f"https://html.duckduckgo.com/html/?q={company_safe}+{role_safe}+interview+questions+site:glassdoor.com",
        f"https://html.duckduckgo.com/html/?q={company_safe}+{role_safe}+behavioral+interview+questions+site:reddit.com",
        f"https://html.duckduckgo.com/html/?q={role_safe}+behavioral+interview+questions+STAR+method",
    ]

    questions = []
    for url in sources:
        try:
            resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            for link in soup.find_all("a", href=True):
                text = link.get_text().strip()
                if (text and len(text) > 20
                        and "?" in text
                        and any(w in text.lower() for w in ["tell me", "describe", "how", "give an example", "walk me"])
                        and not text.lower().startswith("http")):
                    questions.append(text[:300])
                    if len(questions) >= 8:
                        break
            if len(questions) >= 8:
                break
        except Exception:
            continue

    return questions[:8] if questions else []


def generate_behavioral_questions(role: str, company: str, jd_text: str, resume_summary: dict = None) -> list:
    """Generate behavioral questions based on JD requirements and the candidate's actual background.

    IMPORTANT: Questions must NOT assume the candidate has worked at the target company.
    The candidate is applying TO the company, not coming from it.
    """
    scraped = scrape_interview_questions(company, role)
    cleaned = []
    for q in scraped:
        if not q:
            continue
        normalized = q.strip()
        if normalized.lower().startswith("http"):
            continue
        if len(normalized.split()) < 5:
            continue
        if "?" not in normalized:
            continue
        if len(normalized) > 180:
            normalized = normalized[:180].rstrip(".") + "?"
        cleaned.append(normalized)

    if cleaned:
        return cleaned[:8]

    # Build resume context so the LLM can tailor questions to the candidate's background
    resume_context = ""
    if resume_summary:
        employers = ", ".join(resume_summary.get("employers", [])) or "previous companies"
        skills = ", ".join(resume_summary.get("key_skills", [])[:10]) or "data engineering skills"
        resume_context = (
            f"The candidate has worked at: {employers}. "
            f"Key skills: {skills}. "
            f"Experience level: {resume_summary.get('years_of_experience', 'several years')}."
        )

    prompt = (
        f"Generate 8 behavioral interview questions for a {role} position at {company or 'the target company'}.\n"
        f"CRITICAL: The candidate is APPLYING to {company} — questions must not assume prior employment there.\n"
        f"Candidate background: {resume_context}\n\n"
        f"Base ALL questions strictly on the responsibilities and requirements in this JD:\n{jd_text[:3000]}\n\n"
        "Each question must be directly tied to a specific skill or responsibility from the JD above. "
        "Questions should be answerable from the candidate's past experience. "
        "Return a JSON array of 8 question strings only. No extra text."
    )
    try:
        raw = call_llm(prompt, max_tokens=800)
        data = parse_json_response(raw)
        if isinstance(data, list) and data:
            normalized = []
            for item in data:
                if isinstance(item, str):
                    normalized.append(item)
                elif isinstance(item, dict):
                    val = next((v for v in item.values() if isinstance(v, str)), None)
                    if val:
                        normalized.append(val)
            if normalized:
                return normalized[:8]
    except Exception as e:
        logger.warning(f"generate_behavioral_questions LLM call failed: {e}")

    # Role-neutral fallback — pulled from JD text so they're always relevant
    # Extract up to 3 requirement phrases from the JD to anchor the questions
    req_snippets = re.findall(r"(?:Experience|Familiarity|Ability|Demonstrated)[^\.\n]{10,80}", jd_text)[:3]
    anchors = req_snippets or [f"a key skill required for the {role} role"]
    return [
        f"Tell me about a time you demonstrated {anchors[0].lower().strip()}.",
        f"Describe a project where you had to learn something new quickly to deliver results. What was the outcome?",
        f"Give an example of a time you worked across teams or functions to complete a technical project.",
        f"Tell me about a time you identified and fixed a problem before it became a bigger issue.",
        f"Describe a situation where you had to balance speed and quality under pressure.",
        f"Walk me through a project you're most proud of. What was your specific contribution and the measurable impact?",
        f"Tell me about a time you received critical feedback and how you responded to it.",
        f"Describe how you've used data or metrics to make a decision or recommendation in a past role.",
    ]


def gather_interview_resources(company: str, role: str, jd_text: str) -> list:
    prompt = (
        f"You are a data engineering interview coach. Provide 6 well-known, publicly available resources "
        f"for someone preparing for a {role} interview at {company}.\n"
        "Include: interview question banks, STAR method guides, technical skill refreshers (SQL, Spark, ETL, cloud).\n"
        "IMPORTANT: Only return real, well-known URLs that actually exist (e.g. glassdoor.com, leetcode.com, "
        "interviewquery.com, aws.amazon.com/training, towardsdatascience.com, medium.com, coursera.org).\n"
        "Return JSON array of objects with 'title' and 'url' keys only. No extra text.\n"
        f"JD context:\n{jd_text[:1500]}"
    )
    try:
        raw = call_llm(prompt, max_tokens=600)
        data = parse_json_response(raw)
        if isinstance(data, list) and all(isinstance(x, dict) and 'url' in x and 'title' in x for x in data):
            return data
    except Exception:
        pass
    # Generic fallback — no company-specific hardcoding
    return [
        {"title": f"Glassdoor {company} {role} Interview Questions", "url": f"https://www.glassdoor.com/Interview/{company.replace(' ', '-')}-{role.replace(' ', '-')}-Interview-Questions-EI_IE.htm"},
        {"title": "Interview Query: Data Engineering Questions", "url": "https://www.interviewquery.com/blog/data-engineer-interview-questions"},
        {"title": "LeetCode Database Problems", "url": "https://leetcode.com/problemset/database/"},
        {"title": "AWS Data Analytics Fundamentals", "url": "https://aws.amazon.com/training/learn-about/data-analytics/"},
        {"title": "Towards Data Science: Data Engineering", "url": "https://towardsdatascience.com/tagged/data-engineering"},
        {"title": "STAR Method Interview Guide", "url": "https://www.themuse.com/advice/star-interview-method"},
    ]


def generate_answer_tips(questions: list, jd_text: str, resume_summary: dict = None, company: str = "", role: str = "") -> dict:
    """Generate STAR-method tips for each question, grounded in the candidate's actual resume experience.
    Splits into two calls of 4 questions each to stay within token limits.
    """
    rs = resume_summary or {}
    candidate_context = (
        f"Role applied for: {role} at {company}.\n"
        f"Candidate's employers: {', '.join(rs.get('employers', [])[:3]) or 'previous companies'}.\n"
        f"Key skills: {', '.join(rs.get('key_skills', [])[:10])}.\n"
        f"Achievements: {'; '.join(str(a.get('achievement', a) if isinstance(a, dict) else a) for a in rs.get('key_achievements', [])[:3])}.\n"
        f"JD focus: {jd_text[:600]}"
    )

    tips = {}
    # Process questions in batches of 4 to keep each prompt small
    for batch in [questions[:4], questions[4:]]:
        if not batch:
            continue
        prompt = (
            f"Write a specific STAR-method coaching tip for each question below.\n"
            f"The candidate is applying to {company} but has NOT worked there — reference their actual past experience.\n"
            f"{candidate_context}\n\n"
            f"Questions: {json.dumps(batch)}\n\n"
            "For each tip: name a specific past project/role to draw on, outline the STAR structure to use, "
            "and explain which JD requirement it demonstrates.\n"
            "Return raw JSON only — object with question as key and tip string as value."
        )
        try:
            raw = call_llm(prompt, max_tokens=800)
            data = parse_json_response(raw)
            if isinstance(data, dict):
                tips.update(data)
        except Exception as e:
            logger.warning(f"generate_answer_tips batch failed: {e}")

    # Fallback for any question that didn't get a tip
    for q in questions:
        if isinstance(q, str) and q not in tips:
            tips[q] = (
                "Use STAR: draw on a specific project from your resume. "
                "Set the scene (Situation), state your responsibility (Task), "
                "walk through what you did (Action), and share the measurable outcome (Result)."
            )
    return tips


def evaluate_answer(question: str, answer: str, company: str, role: str) -> dict:
    # Split into two small calls so neither exceeds Groq's per-request token limits
    score_prompt = (
        f"Interview coach evaluating a behavioral answer for a {role} role at {company}.\n"
        f"Question: {question}\n"
        f"Answer: {answer}\n\n"
        "Return ONLY raw JSON, no markdown:\n"
        '{"score":7,"strengths":["...","..."],"improvements":["...","..."],'
        '"star_rating":{"Situation":4,"Task":3,"Action":4,"Result":3}}'
    )

    coaching_prompt = (
        f"Interview coach for a {role} role. Candidate answered:\n"
        f"Q: {question}\n"
        f"A: {answer[:800]}\n\n"
        "Return ONLY raw JSON. IMPORTANT: string values must be plain prose — "
        "no embedded double-quotes, no markdown, no newlines inside values:\n"
        '{"coaching_notes":"1-2 direct sentences of coaching",'
        '"suggested_reframe":"2-3 sentences rewritten in STAR structure, plain text only"}'
    )

    result = {}
    for label, prompt, tokens in [
        ("score", score_prompt, 300),
        ("coaching", coaching_prompt, 400),
    ]:
        raw = ""
        try:
            raw = call_llm(prompt, max_tokens=tokens)
            parsed = parse_json_response(raw)
            result.update(parsed)
        except Exception as e:
            # For coaching, try regex extraction before giving up — the model sometimes
            # wraps the reframe value in extra double-quotes which breaks JSON parsing.
            if label == "coaching":
                recovered = {}
                m = re.search(r'"coaching_notes"\s*:\s*"([^"]*)"', raw)
                if m:
                    recovered["coaching_notes"] = m.group(1).strip()
                # suggested_reframe may contain embedded quotes — grab everything up to the final "}
                m = re.search(r'"suggested_reframe"\s*:\s*"([\s\S]*?)"\s*\}', raw)
                if m:
                    # Collapse newlines and strip inner quote pairs like "text"
                    rf = m.group(1).replace('\n', ' ').replace('\r', '').strip()
                    rf = re.sub(r'(?<!\w)"(?!\w|s )', '', rf)  # remove stray embedded quotes
                    recovered["suggested_reframe"] = rf
                if recovered:
                    result.update(recovered)
                    continue  # recovered — skip debug output
            logger.warning(f"evaluate_answer [{label}] failed: {e!r} | raw: {raw[:300]!r}")
            result[f"_debug_{label}_raw"] = raw
            result[f"_debug_{label}_error"] = str(e)

    result.setdefault("score", 5)
    result.setdefault("strengths", ["Clear use of technical tools"])
    result.setdefault("improvements", ["Add quantified results", "Be more specific about your personal contribution"])
    result.setdefault("star_rating", {"Situation": 3, "Task": 3, "Action": 3, "Result": 3})
    result.setdefault("coaching_notes", None)
    result.setdefault("suggested_reframe", None)
    return result


def ask_coach(user_message: str, history: list, role: str, company: str, resume_summary: dict, jd_text: str) -> str:
    """Answer a free-form question from the candidate, with full interview context."""
    rs = resume_summary or {}
    context = (
        f"You are an expert interview coach helping a candidate prepare for a {role} role at {company}.\n"
        f"Candidate background: {rs.get('current_role', '')} with skills in {', '.join(rs.get('key_skills', [])[:8])}. "
        f"Previous employers: {', '.join(rs.get('employers', [])[:4])}.\n"
        f"JD highlights: {jd_text[:400]}\n\n"
        "Answer concisely and specifically. If the candidate asks for a practice question, give one relevant "
        "to the role. If they ask for feedback on an answer, use the STAR framework. "
        "If they ask something unrelated to the interview, gently redirect.\n\n"
    )
    # Build conversation history for multi-turn context
    messages = [{"role": "system", "content": context}]
    for turn in history[-6:]:  # keep last 6 turns to stay within token limits
        messages.append({"role": turn["role"], "content": turn["content"]})
    messages.append({"role": "user", "content": user_message})

    if GROQ_API_KEY:
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
        payload = {
            "model": "llama-3.1-8b-instant",
            "messages": messages,
            "max_tokens": 600,
            "temperature": 0.4,
            "stream": False,
        }
        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=30)
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]
        except Exception as e:
            return f"Coach unavailable: {e}"

    if OPENAI_API_KEY:
        import openai
        openai.api_key = OPENAI_API_KEY
        try:
            r = openai.ChatCompletion.create(
                model="gpt-3.5-turbo", messages=messages, max_tokens=600, temperature=0.4
            )
            return r.choices[0].message.content
        except Exception as e:
            return f"Coach unavailable: {e}"

    return "No API key configured."


def normalize_company_url(company_name: str) -> str:
    candidate = company_name.strip()
    if not candidate:
        return ""

    if candidate.startswith("http://") or candidate.startswith("https://"):
        return candidate

    if "." in candidate:
        return candidate if candidate.startswith("http") else f"https://{candidate}"

    safe_name = re.sub(r"[^A-Za-z0-9-]", "", candidate.lower())
    if not safe_name:
        return ""
    return f"https://{safe_name}.com"


def prepare_interview(resume_path: str, jd_text: str, company_query: str = "") -> dict:
    resume_text = parse_resume_file(resume_path)
    resume_summary = parse_resume_structured(resume_text)
    jd_data = parse_jd(jd_text)

    company_name = company_query.strip() or jd_data.get('company', '').strip()
    if not company_name:
        company_name = jd_data.get('role', '').strip() or "target company"

    role_name = jd_data.get('role', '').strip() or 'candidate data engineer'
    company_display = jd_data.get('company', '').strip() or company_name

    # Interview prep focus: questions, resources, and feedback
    questions = generate_behavioral_questions(role_name, company_display, jd_text, resume_summary)
    answer_tips = generate_answer_tips(questions, jd_text, resume_summary, company_display, role_name)
    resources = gather_interview_resources(company_display, role_name, jd_text)

    company_info = {}
    if company_query.strip():
        company_url = normalize_company_url(company_name)
        company_info = research_company_for_interview(company_display, company_url)

    confidence = 0.2
    if len(resume_text) > 800:
        confidence += 0.2
    if len(jd_text) > 800:
        confidence += 0.2
    if questions:
        confidence += 0.1

    prep_guide = {
        'company_profile': company_info,
        'job_description': jd_data,
        'resume_summary': resume_summary,
        'behavioral_questions': questions,
        'answer_tips': answer_tips,
        'resources': resources,
        'confidence_score': round(min(confidence, 0.95), 2),
        'resume_text': resume_text,
    }

    return prep_guide


def company_profile_from_text(company: str, fallback_text: str) -> dict:
    prompt = (
        "You are a company research agent for interview prep. Given the company name and text, generate structured facts as JSON with keys:"
        " company_summary, industry, target_customer, key_signals, pain_points, opportunities, culture_values, recent_news, interview_tips, confidence_score."
        " Focus on information useful for job interviews, like company culture, values, recent developments, and interview advice.\n"
        f"Company name: {company}\n"
        f"Text: {fallback_text[:2000]}\n"
        "Return valid JSON only."
    )
    try:
        raw = call_llm(prompt)
        out = parse_json_response(raw)
        if isinstance(out, dict):
            return out
    except Exception:
        pass
    return {
        "company_summary": "",
        "industry": "",
        "target_customer": "",
        "key_signals": [],
        "pain_points": [],
        "opportunities": [],
        "culture_values": "",
        "recent_news": "",
        "interview_tips": "",
        "confidence_score": 0.2,
    }


def _page_matches_company(company_label: str, title: str, text: str) -> bool:
    """Return True if the fetched page appears to actually be about the target company."""
    if not company_label:
        return True
    # Extract the root name (e.g. "amazon" from "amazon.com")
    root = re.sub(r"\.(com|io|ai|co|net|org).*$", "", company_label.lower()).strip()
    if not root:
        return True
    combined = ((title or "") + " " + text[:500]).lower()
    return root in combined


def analyze_company(query: str, display_name: str = "") -> dict:
    """Fetch and analyze a company. Uses website scraping + DuckDuckGo as fallback."""
    company_label = display_name or re.sub(r"https?://", "", query).split("/")[0]
    gathered_text = ""
    metadata_used = {"title": None, "description": None}

    # 1. Try direct website scraping — but validate the page is actually about this company
    candidates = [f"https://{query}" if not query.startswith("http") else query,
                  f"https://www.{query}" if not query.startswith("http") else query,
                  query + "/about"]
    candidates = list(dict.fromkeys(candidates))

    for url in candidates:
        try:
            html = fetch_website(url)
            text = extract_text(html)
            metadata = extract_metadata(html)
            if len(text) < 400:
                continue
            if not _page_matches_company(company_label, metadata.get("title", ""), text):
                logger.info(f"analyze_company: page at {url} doesn't match '{company_label}', skipping")
                continue
            gathered_text = smart_truncate(text, limit=2500)
            metadata_used = metadata
            break
        except Exception:
            continue

    # 2. Always supplement with DuckDuckGo regardless of whether scraping succeeded
    ddg_general = search_duckduckgo(f"{company_label} company overview products", max_chars=800)
    ddg_news = search_duckduckgo(f"{company_label} news 2024 2025", max_chars=600)
    ddg_culture = search_duckduckgo(f"{company_label} company culture values", max_chars=600)

    if ddg_general:
        gathered_text += f"\n[Web search — overview]\n{ddg_general}"
    if ddg_news:
        gathered_text += f"\n[Web search — news]\n{ddg_news}"
    if ddg_culture:
        gathered_text += f"\n[Web search — culture]\n{ddg_culture}"

    if not gathered_text.strip():
        gathered_text = f"Company name: {company_label}"

    # 3. LLM analysis
    analysis = chain_analysis(gathered_text, company_label)

    result = {
        "input": query,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "metadata": metadata_used,
        "analysis": analysis,
    }
    log_record(result)
    return result


def log_record(record: dict, db_path: str = "insights.db"):
    from sqlite_utils import Database

    db = Database(db_path)
    db["analysis_history"].insert({
        "input": record.get("input"),
        "timestamp": record.get("timestamp"),
        "metadata": json.dumps(record.get("metadata", {})),
        "analysis": json.dumps(record.get("analysis", {})),
    })
