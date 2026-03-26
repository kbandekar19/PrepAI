import streamlit as st
from agent import prepare_interview, evaluate_answer, ask_coach, research_company_for_interview

st.set_page_config(
    page_title="PrepAI — Interview Coach",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Global CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

* { font-family: 'Inter', sans-serif; }

#MainMenu {visibility: hidden;}
footer    {visibility: hidden;}
header    {visibility: hidden;}

/* ── Gradient heading ── */
h1, h2 {
    background: linear-gradient(90deg, #06B6D4, #7C3AED);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
}

/* ── Cards ── */
.info-card {
    background: #161B2E;
    border: 1px solid #1E3A5F;
    border-radius: 12px;
    padding: 18px 20px;
    margin-bottom: 12px;
}
.achievement-chip {
    display: inline-block;
    background: #1A1F40;
    border: 1px solid #7C3AED55;
    border-radius: 20px;
    padding: 4px 12px;
    margin: 3px;
    font-size: 0.82rem;
    color: #A78BFA;
}
.skill-chip {
    display: inline-block;
    background: #0E2A2E;
    border: 1px solid #06B6D455;
    border-radius: 20px;
    padding: 3px 10px;
    margin: 2px;
    font-size: 0.78rem;
    color: #06B6D4;
}

/* ── Question status badges ── */
.badge-new  { background:#1E293B; color:#94A3B8; padding:2px 9px;
              border-radius:10px; font-size:0.72rem; font-weight:600; }
.badge-done { background:#2D1F0E; color:#FB923C; padding:2px 9px;
              border-radius:10px; font-size:0.72rem; font-weight:600; }
.badge-good { background:#0E2A1A; color:#34D399; padding:2px 9px;
              border-radius:10px; font-size:0.72rem; font-weight:600; }

/* ── Tip box ── */
.tip-box {
    background: #0E1E35;
    border-left: 4px solid #06B6D4;
    border-radius: 0 8px 8px 0;
    padding: 10px 14px;
    margin: 6px 0 12px 0;
    font-size: 0.88rem;
    color: #7DD3FC;
    line-height: 1.5;
}

/* ── Section divider label ── */
.section-label {
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #475569;
    margin: 18px 0 6px 0;
}

/* ── Stats bar ── */
.stats-bar {
    display: flex;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 16px;
}
.stat-pill {
    background: #161B2E;
    border: 1px solid #1E3A5F;
    border-radius: 24px;
    padding: 6px 16px;
    font-size: 0.84rem;
    color: #CBD5E1;
    font-weight: 500;
}
.stat-pill span { font-weight: 700; color: #06B6D4; }

/* ── Sidebar progress ── */
.progress-item {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 5px 0;
    font-size: 0.88rem;
    color: #94A3B8;
}
.progress-item.done { color: #34D399; font-weight: 600; }
</style>
""", unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
#  SIDEBAR
# ══════════════════════════════════════════════════════════════════════════════
with st.sidebar:
    st.markdown("## 🎯 PrepAI")
    st.caption("AI-powered interview preparation")
    st.divider()
    step = st.radio("Mode", ["Interview Prep", "Company Research"], label_visibility="collapsed")
    st.divider()

    if step == "Interview Prep":
        st.markdown("**Checklist**")

        # initialise session state
        for key, default in [
            ("interview_plan", None),
            ("interview_jd", ""),
            ("eval_results", {}),
            ("revision_answers", {}),
            ("coach_history", []),
            ("resume_ready", False),
            ("jd_ready", False),
            ("active_section", 0),
        ]:
            if key not in st.session_state:
                st.session_state[key] = default

        plan = st.session_state.interview_plan
        questions = plan.get("behavioral_questions", []) if plan else []
        evaluated = len(st.session_state.eval_results)
        total_q = len(questions)

        items = [
            ("resume_ready",  "Resume uploaded"),
            ("jd_ready",      "JD pasted"),
            (bool(plan),      "Plan generated"),
        ]
        for flag, label in items:
            done = flag if isinstance(flag, bool) else bool(st.session_state.get(flag))
            icon = "✅" if done else "⬜"
            css  = "done" if done else ""
            st.markdown(
                f'<div class="progress-item {css}">{icon} {label}</div>',
                unsafe_allow_html=True,
            )
        # Questions practiced
        if total_q:
            pct = int(evaluated / total_q * 100)
            icon = "✅" if evaluated == total_q else ("🟡" if evaluated else "⬜")
            css  = "done" if evaluated == total_q else ("" if not evaluated else "done")
            st.markdown(
                f'<div class="progress-item {css}">{icon} Practiced {evaluated}/{total_q}</div>',
                unsafe_allow_html=True,
            )

        if plan and evaluated > 0:
            avg = sum(r.get("score", 5) for r in st.session_state.eval_results.values()) / evaluated
            st.divider()
            st.metric("Avg answer score", f"{avg:.1f} / 10")
            conf = plan.get("confidence_score", 0)
            st.progress(conf, text=f"Readiness: {int(conf * 100)}%")


# ══════════════════════════════════════════════════════════════════════════════
#  COMPANY RESEARCH MODE
# ══════════════════════════════════════════════════════════════════════════════
if step == "Company Research":
    st.title("Company Research")
    st.caption("Enter a domain or company name to get a full research brief.")

    company_input = st.text_input("Company domain or name", placeholder="e.g. stripe.com")
    if st.button("Analyse", type="primary"):
        if not company_input.strip():
            st.error("Please enter a company domain or name.")
        else:
            with st.spinner("Researching…"):
                a = research_company_for_interview(company_input.strip(), company_url=company_input.strip())

            # ── Quick facts bar ──
            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("Industry",   a.get("industry", "—") or "—")
            c2.metric("Founded",    a.get("founded",  "—") or "—")
            c3.metric("HQ",         a.get("headquarters", "—") or "—")
            c4.metric("Size",       a.get("company_size", "—") or "—")
            c5.metric("Leadership", a.get("leadership", "—") or "—")
            st.divider()

            tab_about, tab_products, tab_culture, tab_interview, tab_raw = st.tabs(
                ["About", "Products & Competitors", "Culture & News", "Interview Guide", "Raw Data"]
            )

            with tab_about:
                st.markdown(f"### {company_input.strip()}")
                st.write(a.get("company_summary") or a.get("what_they_do") or "No summary available.")
                col_a, col_b = st.columns(2)
                with col_a:
                    st.markdown('<p class="section-label">What They Do</p>', unsafe_allow_html=True)
                    st.write(a.get("what_they_do", "—") or "—")
                    st.markdown('<p class="section-label">Target Customer</p>', unsafe_allow_html=True)
                    st.write(a.get("target_customer", "—") or "—")
                with col_b:
                    st.markdown('<p class="section-label">Notable Facts</p>', unsafe_allow_html=True)
                    for fact in a.get("notable_perks_or_facts", []):
                        st.write(f"• {fact}")

            with tab_products:
                col_p, col_c = st.columns(2)
                with col_p:
                    st.markdown("#### Key Products / Services")
                    for p in a.get("key_products", []):
                        st.success(f"✓ {p}")
                with col_c:
                    st.markdown("#### Competitors")
                    for c in a.get("competitors", []):
                        st.info(f"↔ {c}")

            with tab_culture:
                st.markdown("#### Culture & Values")
                st.write(a.get("culture_values", "—") or "—")
                st.markdown("#### Recent News")
                news = a.get("recent_news", [])
                if isinstance(news, list):
                    for n in news:
                        st.write(f"• {n}")
                else:
                    st.write(news or "—")
                st.markdown("#### Why Work Here")
                for pt in a.get("why_work_here_talking_points", []):
                    st.write(f"→ {pt}")

            with tab_interview:
                st.markdown("#### Common Interview Themes")
                for theme in a.get("common_interview_themes", []):
                    st.markdown(
                        f'<div class="tip-box">🎯 {theme}</div>',
                        unsafe_allow_html=True,
                    )
                st.markdown("#### Interview Tips")
                st.info(a.get("interview_tips", "—") or "—")

            with tab_raw:
                st.json(a)


# ══════════════════════════════════════════════════════════════════════════════
#  INTERVIEW PREP MODE
# ══════════════════════════════════════════════════════════════════════════════
else:
    st.title("Interview Prep")

    # ── Input section ─────────────────────────────────────────────────────────
    with st.container():
        col_left, col_right = st.columns([3, 2])
        with col_left:
            resume_file = st.file_uploader(
                "Upload Resume (PDF or TXT)", type=["pdf", "txt"], label_visibility="visible"
            )
            if resume_file:
                st.session_state.resume_ready = True
            jd_text = st.text_area("Paste Job Description", height=180, placeholder="Paste the full job description here…")
            if jd_text.strip():
                st.session_state.jd_ready = True
        with col_right:
            company_url = st.text_input("Company domain (optional)", placeholder="e.g. amazon.com")
            st.caption("Providing a domain unlocks the full company dossier.")
            st.markdown("<br>", unsafe_allow_html=True)
            generate_clicked = st.button("Generate Interview Plan", type="primary", use_container_width=True)

    if generate_clicked:
        if not resume_file:
            st.error("Please upload your resume.")
        elif len(jd_text.strip()) < 100:
            st.error("Please paste the full job description (at least a few lines).")
        else:
            with st.spinner("Analysing your resume, researching the company, and building your personalised plan…"):
                local_path = "tmp_resume.pdf" if resume_file.type == "application/pdf" else "tmp_resume.txt"
                with open(local_path, "wb") as f:
                    f.write(resume_file.getvalue())
                st.session_state.interview_plan   = prepare_interview(local_path, jd_text, company_url)
                st.session_state.interview_jd     = jd_text
                st.session_state.interview_company_url = company_url
                st.session_state.eval_results     = {}
                st.session_state.revision_answers = {}
                st.session_state.coach_history    = []
            st.success("Plan ready! Scroll down or use the tabs below.")

    plan = st.session_state.interview_plan
    if not plan:
        st.info("Upload your resume and paste a job description, then click **Generate Interview Plan** to get started.")
        st.stop()

    # ── Plan loaded — extract shared vars ────────────────────────────────────
    jd_text_saved = st.session_state.interview_jd
    jd_data   = plan.get("job_description", {})
    rs        = plan.get("resume_summary", {})
    ci        = plan.get("company_profile", {})
    questions = plan.get("behavioral_questions", [])
    tips      = plan.get("answer_tips", {})
    resources = plan.get("resources", [])
    role      = jd_data.get("role", "this role")
    company   = jd_data.get("company", company_url or "the company")

    # ── Stats bar ─────────────────────────────────────────────────────────────
    evaluated_count = len(st.session_state.eval_results)
    avg_score_str = "—"
    if evaluated_count:
        avg_score_str = f"{sum(r.get('score',5) for r in st.session_state.eval_results.values()) / evaluated_count:.1f}"

    st.markdown(f"""
    <div class="stats-bar">
      <div class="stat-pill">Role: <span>{role}</span></div>
      <div class="stat-pill">Company: <span>{company}</span></div>
      <div class="stat-pill">Questions: <span>{len(questions)}</span></div>
      <div class="stat-pill">Practiced: <span>{evaluated_count}/{len(questions)}</span></div>
      <div class="stat-pill">Avg Score: <span>{avg_score_str}/10</span></div>
    </div>
    """, unsafe_allow_html=True)

    # ── Navigation (session-state driven — survives reruns, no JS needed) ──────
    if "active_section" not in st.session_state:
        st.session_state.active_section = 0

    _NAV = ["📋 Overview", "🏢 Company", "❓ Questions & Tips", "🎤 Practice", "💬 Coach"]
    _nav_cols = st.columns(len(_NAV))
    for _i, (_col, _label) in enumerate(zip(_nav_cols, _NAV)):
        if _col.button(
            _label,
            key=f"nav_{_i}",
            use_container_width=True,
            type="primary" if st.session_state.active_section == _i else "secondary",
        ):
            st.session_state.active_section = _i
    st.divider()
    section = st.session_state.active_section

    # ══════════════════════════════════════════════════════════════════════════
    #  TAB 1 — OVERVIEW  (JD + Your Background)
    # ══════════════════════════════════════════════════════════════════════════
    if section == 0:
        col_jd, col_bg = st.columns(2)

        # ── JD card ──
        with col_jd:
            st.markdown("### Job Description")
            st.markdown(f'<div class="info-card">', unsafe_allow_html=True)
            st.markdown(f"**Role:** {jd_data.get('role', '—')}")
            st.markdown(f"**Company:** {jd_data.get('company', '—')}")
            st.markdown(f"**Location:** {jd_data.get('location', '—')}")

            def _to_list(val):
                """Normalize a JD field that may be a list, a string, or None."""
                if isinstance(val, list):
                    return [v for v in val if isinstance(v, str) and v.strip()
                            and v.lower() not in ("not specified", "n/a", "none")]
                if isinstance(val, str) and val.strip() and val.lower() not in ("not specified", "n/a", "none"):
                    return [val]
                return []

            resps = _to_list(jd_data.get("responsibilities"))
            if resps:
                st.markdown('<p class="section-label">Key Responsibilities</p>', unsafe_allow_html=True)
                for r in resps[:5]:
                    st.write(f"• {r}")

            reqs = _to_list(jd_data.get("requirements"))
            if reqs:
                st.markdown('<p class="section-label">Requirements</p>', unsafe_allow_html=True)
                for r in reqs[:5]:
                    st.write(f"• {r}")

            nice = _to_list(jd_data.get("nice_to_have"))
            if nice:
                st.markdown('<p class="section-label">Nice to Have</p>', unsafe_allow_html=True)
                for r in nice[:3]:
                    st.write(f"• {r}")
            st.markdown('</div>', unsafe_allow_html=True)

        # ── Background card ──
        with col_bg:
            st.markdown("### Your Background")
            has_data = any(rs.get(k) for k in ["name", "current_role", "employers", "key_skills"])
            if has_data:
                st.markdown('<div class="info-card">', unsafe_allow_html=True)
                if rs.get("name"):
                    st.markdown(f"**{rs['name']}**")
                if rs.get("current_role"):
                    st.caption(rs["current_role"])
                if rs.get("employers"):
                    st.markdown('<p class="section-label">Experience</p>', unsafe_allow_html=True)
                    st.write(f"{rs.get('years_of_experience', '')}  •  {', '.join(rs['employers'])}")

                if rs.get("key_skills"):
                    st.markdown('<p class="section-label">Skills</p>', unsafe_allow_html=True)
                    chips = "".join(f'<span class="skill-chip">{s}</span>' for s in rs["key_skills"])
                    st.markdown(chips, unsafe_allow_html=True)

                if rs.get("key_achievements"):
                    st.markdown('<p class="section-label">Key Achievements</p>', unsafe_allow_html=True)
                    for ach in rs["key_achievements"]:
                        if isinstance(ach, dict):
                            text = ach.get("achievement") or ach.get("description") or str(ach)
                        else:
                            text = str(ach)
                        text = text.replace("$", r"\$")
                        st.markdown(f'<span class="achievement-chip">🏆 {text}</span>', unsafe_allow_html=True)
                st.markdown('</div>', unsafe_allow_html=True)
            else:
                st.warning("Could not parse resume — check that your PDF text is readable.")

    # ══════════════════════════════════════════════════════════════════════════
    #  TAB 2 — COMPANY
    # ══════════════════════════════════════════════════════════════════════════
    elif section == 1:
        _has_company_data = bool(ci and any(v for v in ci.values() if v))
        if _has_company_data:
            # Quick facts
            f1, f2, f3, f4 = st.columns(4)
            f1.metric("Industry",  ci.get("industry") or "—")
            f2.metric("Founded",   ci.get("founded")  or "—")
            f3.metric("HQ",        ci.get("headquarters") or "—")
            f4.metric("Size",      ci.get("company_size") or "—")
            st.divider()

            ct1, ct2, ct3, ct4 = st.tabs(["About", "Culture", "News", "Interview Guide"])

            with ct1:
                if ci.get("company_summary"):
                    st.write(ci["company_summary"])
                a1, a2 = st.columns(2)
                with a1:
                    if ci.get("what_they_do"):
                        st.markdown('<p class="section-label">What They Do</p>', unsafe_allow_html=True)
                        st.write(ci["what_they_do"])
                    if ci.get("target_customer"):
                        st.markdown('<p class="section-label">Target Customer</p>', unsafe_allow_html=True)
                        st.write(ci["target_customer"])
                    if ci.get("leadership"):
                        st.markdown('<p class="section-label">Leadership</p>', unsafe_allow_html=True)
                        st.write(ci["leadership"])
                with a2:
                    if ci.get("key_products"):
                        st.markdown('<p class="section-label">Key Products / Services</p>', unsafe_allow_html=True)
                        for p in ci["key_products"]:
                            st.write(f"• {p}")
                    if ci.get("competitors"):
                        st.markdown('<p class="section-label">Competitors</p>', unsafe_allow_html=True)
                        st.write("  •  ".join(ci["competitors"]))

            with ct2:
                if ci.get("culture_values"):
                    st.write(ci["culture_values"])
                if ci.get("notable_perks_or_facts"):
                    st.markdown('<p class="section-label">Notable Facts & Perks</p>', unsafe_allow_html=True)
                    for f in ci["notable_perks_or_facts"]:
                        st.write(f"• {f}")

            with ct3:
                news = ci.get("recent_news", [])
                if news:
                    for item in (news if isinstance(news, list) else [news]):
                        st.info(f"📰 {item}")
                else:
                    st.write("No recent news found. Add a company domain above for live research.")

            with ct4:
                if ci.get("why_work_here_talking_points"):
                    st.markdown("#### Why You Want to Work Here")
                    st.caption("Use these as talking points when asked 'Why this company?'")
                    for pt in ci["why_work_here_talking_points"]:
                        st.success(f"✓ {pt}")

                if ci.get("common_interview_themes"):
                    st.markdown("#### What They Test For")
                    for theme in ci["common_interview_themes"]:
                        st.info(f"→ {theme}")

                if ci.get("interview_tips"):
                    st.markdown("#### Actionable Tips")
                    tips_val = ci["interview_tips"]
                    if isinstance(tips_val, list):
                        for t in tips_val:
                            st.write(f"• {t}")
                    else:
                        st.write(tips_val)
        else:
            _saved_url = st.session_state.get("interview_company_url", "")
            if _saved_url:
                st.warning("Company research returned no data — the site may have blocked scraping. Try a different domain or company name.")
            else:
                st.info("Add a company domain in the input section above and regenerate the plan to unlock the full company dossier.")

    # ══════════════════════════════════════════════════════════════════════════
    #  TAB 3 — QUESTIONS & TIPS
    # ══════════════════════════════════════════════════════════════════════════
    elif section == 2:
        st.markdown("### Your Personalised Questions")
        st.caption("Questions are tailored to the JD and your background. Study the tips before practicing.")

        for i, q in enumerate(questions, 1):
            # Status badge
            if i in st.session_state.eval_results:
                score = st.session_state.eval_results[i].get("score", 5)
                if score >= 7:
                    badge = '<span class="badge-good">✓ Strong</span>'
                else:
                    badge = '<span class="badge-done">◷ Practiced</span>'
            else:
                badge = '<span class="badge-new">Not started</span>'

            st.markdown(
                f'<p style="margin:0 0 4px 0"><b>Q{i}.</b> {q} {badge}</p>',
                unsafe_allow_html=True,
            )

            tip = tips.get(q, "Use the STAR method from your actual past experience.")
            if isinstance(tip, dict):
                star    = tip.get("STAR") or tip.get("star") or tip.get("tip") or ""
                project = tip.get("project") or tip.get("experience") or ""
                tip_text = (f"<b>Draw on:</b> {project}<br>{star}") if project else star
                tip_text = tip_text or str(tip)
            else:
                tip_text = str(tip)

            st.markdown(f'<div class="tip-box">{tip_text}</div>', unsafe_allow_html=True)

        st.markdown("---")
        st.markdown("### Interview Resources")
        if resources:
            cols = st.columns(3)
            for idx, r in enumerate(resources):
                if isinstance(r, dict) and r.get("title") and r.get("url"):
                    with cols[idx % 3]:
                        st.markdown(f"🔗 [{r['title']}]({r['url']})")
        else:
            st.write("No resources found.")

    # ══════════════════════════════════════════════════════════════════════════
    #  TAB 4 — PRACTICE
    # ══════════════════════════════════════════════════════════════════════════
    elif section == 3:
        st.markdown("### Practice & Evaluate")
        st.caption("Answer each question and get instant STAR-method feedback, a score, and a rewritten model answer.")

        for i, q in enumerate(questions, 1):
            # Expander label with inline status
            ev = st.session_state.eval_results.get(i)
            if ev:
                score = ev.get("score", 5)
                prefix = f"✅ Q{i}" if score >= 7 else f"🟡 Q{i}"
            else:
                prefix = f"⬜ Q{i}"

            with st.expander(f"{prefix}: {q[:90]}{'…' if len(q) > 90 else ''}"):
                st.markdown(f"**{q}**")

                tip = tips.get(q, "Use the STAR method from your actual past experience.")
                if isinstance(tip, dict):
                    star    = tip.get("STAR") or tip.get("star") or tip.get("tip") or ""
                    project = tip.get("project") or tip.get("experience") or ""
                    tip_text = (f"<b>Draw on:</b> {project}<br>{star}") if project else star
                    tip_text = tip_text or str(tip)
                else:
                    tip_text = str(tip)
                st.markdown(f'<div class="tip-box">{tip_text}</div>', unsafe_allow_html=True)

                answer = st.text_area(
                    "Your answer:",
                    key=f"answer_{i}",
                    height=130,
                    placeholder="Use STAR: set the scene, state your task, walk through your actions, share the measurable result…",
                )
                if st.button("Evaluate Answer", key=f"eval_{i}", type="primary"):
                    if answer.strip():
                        with st.spinner("Evaluating…"):
                            feedback = evaluate_answer(q, answer, company, role)
                        st.session_state.eval_results[i] = feedback
                        st.session_state.revision_answers.pop(i, None)
                    else:
                        st.error("Please write an answer before evaluating.")

                # ── Feedback display ──────────────────────────────────────
                if i in st.session_state.eval_results:
                    fb = st.session_state.eval_results[i]

                    for label in ("score", "coaching"):
                        if f"_debug_{label}_error" in fb:
                            with st.expander(f"Debug [{label}]"):
                                st.code(fb.get(f"_debug_{label}_raw") or "(empty)")
                                st.write("Error:", fb[f"_debug_{label}_error"])

                    score  = fb.get("score", 5)
                    color  = "green" if score >= 7 else "orange" if score >= 5 else "red"
                    st.markdown(f"#### Score: :{color}[{score} / 10]")

                    s_col, i_col = st.columns(2)
                    with s_col:
                        st.markdown("**Strengths**")
                        strengths = fb.get("strengths", [])
                        for s in (strengths if isinstance(strengths, list) else [strengths]):
                            st.write(f"✓ {s}")
                    with i_col:
                        st.markdown("**Areas to Improve**")
                        improvements = fb.get("improvements", [])
                        for imp in (improvements if isinstance(improvements, list) else [improvements]):
                            st.write(f"→ {imp}")

                    star_rating = fb.get("star_rating", {})
                    if star_rating:
                        st.markdown("**STAR Breakdown**")
                        sc = st.columns(4)
                        for j, (aspect, val) in enumerate(star_rating.items()):
                            sc[j % 4].metric(aspect, f"{val}/5")

                    if fb.get("coaching_notes"):
                        st.info(f"**Coach:** {fb['coaching_notes']}")

                    if fb.get("suggested_reframe"):
                        st.markdown("**How to frame this better:**")
                        st.success(fb["suggested_reframe"])

                    # ── Revision loop ─────────────────────────────────────
                    st.markdown("---")
                    st.markdown("**Revise your answer:**")
                    revised = st.text_area(
                        "Revised answer:",
                        key=f"revision_{i}",
                        height=130,
                        placeholder="Apply the feedback above and rewrite your answer…",
                    )
                    if st.button("Re-evaluate", key=f"reeval_{i}"):
                        if revised.strip():
                            with st.spinner("Re-evaluating…"):
                                rev_fb = evaluate_answer(q, revised, company, role)
                            st.session_state.revision_answers[i] = rev_fb
                        else:
                            st.error("Please write a revised answer.")

                    if i in st.session_state.revision_answers:
                        rev_fb    = st.session_state.revision_answers[i]
                        orig_score = fb.get("score", 5)
                        new_score  = rev_fb.get("score", 5)
                        delta      = new_score - orig_score
                        delta_str  = f"+{delta}" if delta > 0 else str(delta)
                        color2     = "green" if new_score >= 7 else "orange" if new_score >= 5 else "red"

                        st.markdown(f"#### Revised Score: :{color2}[{new_score}/10] ({delta_str})")

                        r_col, ri_col = st.columns(2)
                        with r_col:
                            st.markdown("**Strengths**")
                            for s in (rev_fb.get("strengths", []) if isinstance(rev_fb.get("strengths"), list) else [rev_fb.get("strengths", "")]):
                                st.write(f"✓ {s}")
                        with ri_col:
                            st.markdown("**Still to Improve**")
                            for imp in (rev_fb.get("improvements", []) if isinstance(rev_fb.get("improvements"), list) else [rev_fb.get("improvements", "")]):
                                st.write(f"→ {imp}")

                        if rev_fb.get("coaching_notes"):
                            st.info(f"**Coach:** {rev_fb['coaching_notes']}")
                        if rev_fb.get("suggested_reframe"):
                            st.markdown("**Further refinement:**")
                            st.success(rev_fb["suggested_reframe"])

    # ══════════════════════════════════════════════════════════════════════════
    #  TAB 5 — COACH
    # ══════════════════════════════════════════════════════════════════════════
    elif section == 4:
        st.markdown("### Ask the Coach")
        st.caption(
            "Ask anything — request a practice question, get feedback on a draft answer, "
            "ask how to handle a tricky topic, or request tips on any skill in the JD."
        )

        for turn in st.session_state.coach_history:
            with st.chat_message(turn["role"]):
                st.write(turn["content"])

        user_input = st.chat_input("Ask your interview coach…")
        if user_input:
            st.session_state.coach_history.append({"role": "user", "content": user_input})
            with st.chat_message("user"):
                st.write(user_input)
            with st.chat_message("assistant"):
                with st.spinner("Thinking…"):
                    reply = ask_coach(
                        user_input,
                        st.session_state.coach_history[:-1],
                        role,
                        company,
                        rs,
                        jd_text_saved,
                    )
                st.write(reply)
            st.session_state.coach_history.append({"role": "assistant", "content": reply})
