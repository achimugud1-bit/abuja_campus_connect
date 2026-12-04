"""
Campus Brain — the built-in AI Study Assistant engine for Abuja Campus Connect.

Pure Python, no external services or API keys:
  * TF-IDF retrieval over notes, study groups, events and internships,
    so answers are GROUNDED in real platform content and cite their sources
  * Extractive summarisation (sentence scoring by keyword weight + position)
  * Flashcard generation (cloze deletion on the most important terms)
  * Exam study plans with spaced-repetition review days
  * Skill-match internship recommendations
  * Campus FAQ answers (SIWES, CVs, interviews, how the platform works)

If an LLM key is configured, app.py uses this module for retrieval (RAG) and lets
the LLM write the final wording — and silently falls back to this engine on any error.
"""
import math
import re
from collections import Counter

STOPWORDS = set("""
a about above after again against all am an and any are as at be because been before being below between both but by
can could did do does doing down during each few for from further had has have having he her here hers herself him
himself his how i if in into is it its itself just me more most my myself no nor not now of off on once only or other
our ours ourselves out over own same she should so some such than that the their theirs them themselves then there
these they this those through to too under until up very was we were what when where which while who whom why will
with would you your yours yourself yourselves also get got use used using may might must shall like want need please
help tell show give make find look looking search any some good best new latest recent there here i'm im let lets
""".split())

INTENT_WORDS = set("""
summarise summarize summary tldr key points flashcard flashcards quiz test practice question questions study plan
exam exams timetable revision prepare schedule internship internships job jobs placement placements group groups
event events note notes material materials resource resources slide slides partner partners buddy
""".split())


# ------------------------------------------------------------------
# Text utilities
# ------------------------------------------------------------------
def _stem(w):
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith("s") and not w.endswith(("ss", "is", "us")):
        return w[:-1]
    return w


def tokenize(text, drop_intent=False):
    words = re.findall(r"[a-z0-9][a-z0-9+#]*", (text or "").lower())
    out = []
    for w in words:
        if len(w) < 2 or w in STOPWORDS:
            continue
        if drop_intent and w in INTENT_WORDS:
            continue
        out.append(_stem(w))
    return out


def split_sentences(text):
    parts = re.split(r"(?<=[.!?])\s+|\n+", (text or "").strip())
    return [p.strip(" -•\t") for p in parts if len(p.split()) >= 3]


def keywords(text, k=6):
    toks = [t for t in tokenize(text) if not t.isdigit()]
    if not toks:
        return []
    freq = Counter(toks)
    ranked = sorted(freq.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))
    return [w for w, _ in ranked[:k]]


def _sentence_scores(text):
    sents = split_sentences(text)
    freq = Counter(tokenize(text))
    if not sents or not freq:
        return sents, []
    maxf = max(freq.values())
    scores = []
    for i, s in enumerate(sents):
        toks = tokenize(s)
        score = (sum(freq[t] / maxf for t in toks) / math.sqrt(len(toks))) if toks else 0
        if i == 0:
            score *= 1.25  # lead sentences usually carry the main idea
        scores.append((score, i))
    return sents, scores


def summarize(text, n=3):
    sents, scores = _sentence_scores(text)
    if len(sents) <= n:
        chosen = sents
    else:
        top = sorted(scores, reverse=True)[:n]
        chosen = [sents[i] for _, i in sorted(top, key=lambda x: x[1])]
    return {"sentences": chosen, "keywords": keywords(text, 6), "sentence_count": len(sents)}


def flashcards(text, n=5):
    sents, scores = _sentence_scores(text)
    terms = keywords(text, 15)
    cards, used_terms, used_sents = [], set(), set()
    for _, i in sorted(scores, reverse=True):
        s = sents[i]
        if len(s.split()) < 5 or i in used_sents:
            continue
        for term in terms:
            if term in used_terms:
                continue
            m = re.search(r"\b(" + re.escape(term) + r"[a-z]*)\b", s, re.I)
            if not m:
                continue
            cards.append({"question": s[:m.start()] + "_____" + s[m.end():], "answer": m.group(1)})
            used_terms.add(term)
            used_sents.add(i)
            break
        if len(cards) >= n:
            break
    return cards


# ------------------------------------------------------------------
# Retrieval (TF-IDF + cosine similarity)
# ------------------------------------------------------------------
def rank(query, docs, k=4, min_score=0.05):
    q = tokenize(query, drop_intent=True)
    if not q or not docs:
        return []
    doc_toks = [tokenize(d["text"]) for d in docs]
    n = len(docs)
    df = Counter()
    for toks in doc_toks:
        df.update(set(toks))
    idf = {t: math.log((n + 1) / (df[t] + 1)) + 1 for t in df}
    qv = Counter(q)
    qn = math.sqrt(sum((c * idf.get(t, 1.0)) ** 2 for t, c in qv.items()))
    results = []
    for d, toks in zip(docs, doc_toks):
        if not toks:
            continue
        tf = Counter(toks)
        dot = sum(qv[t] * idf[t] * tf[t] * idf[t] for t in qv if t in tf)
        if not dot:
            continue
        dn = math.sqrt(sum((c * idf[t]) ** 2 for t, c in tf.items()))
        results.append((dot / (dn * qn), d))
    results.sort(key=lambda x: -x[0])
    return [dict(d, score=round(s, 3)) for s, d in results[:k] if s >= min_score]


# ------------------------------------------------------------------
# Skills matching (shared with the internship board)
# ------------------------------------------------------------------
def _skill_list(text):
    return [s.strip() for s in re.split(r"[,;/\n]", text or "") if s.strip()]


def skill_match(user_skills, required_skills):
    required = _skill_list(required_skills)
    if not required:
        return {"percent": 0, "matched": [], "missing": [], "total": 0}
    user_text = " " + " ".join(_skill_list(user_skills)).lower() + " "
    user_tokens = set(tokenize(user_skills))
    matched, missing = [], []
    for skill in required:
        s = skill.lower()
        toks = set(tokenize(skill))
        if (" " + s + " ") in user_text or (toks and toks <= user_tokens):
            matched.append(skill)
        else:
            missing.append(skill)
    return {"percent": round(100 * len(matched) / len(required)), "matched": matched,
            "missing": missing, "total": len(required)}


# ------------------------------------------------------------------
# Study plans
# ------------------------------------------------------------------
def study_plan(subject, days):
    days = max(1, min(int(days), 30))
    if days == 1:
        return [{"day": 1, "phase": "Cram smart", "tasks": [
            f"Morning: skim your {subject} notes and write a one-page summary of the main topics.",
            "Afternoon: do one timed past paper. Mark it honestly.",
            "Evening: drill flashcards on what you got wrong. Sleep at least 7 hours — memory consolidates during sleep.",
        ]}]
    learn_end = max(1, round(days * 0.45))
    practice_end = max(learn_end + 1, round(days * 0.8))
    plan = []
    for d in range(1, days + 1):
        if d == days:
            phase, tasks = "Exam eve", [
                "Light review only: flashcards and your one-page summaries. No new topics.",
                "Prepare exam materials (ID card, pens, calculator) and check the venue and time.",
                "Sleep early.",
            ]
        elif d <= learn_end:
            phase, tasks = "Learn", [
                f"Cover topic block {d} of {learn_end} in {subject}. Study in 25-minute Pomodoros with 5-minute breaks.",
                "End the day by writing a short summary from memory, then check it against your notes.",
            ]
            reviews = [x for x in (d - 1, d - 3) if x >= 1]
            if reviews:
                tasks.append("Spaced review: quickly revisit block " + " and ".join(str(x) for x in reviews) + ".")
        elif d <= practice_end:
            phase, tasks = "Practice", [
                f"Do timed past questions on {subject}.",
                "Log every mistake in an error list, and re-study those topics the same day.",
            ]
        else:
            phase, tasks = "Revise", [
                "Work through your error list until every item is solved without notes.",
                "Take one full mock exam under real exam conditions.",
            ]
        plan.append({"day": d, "phase": phase, "tasks": tasks})
    return plan


def _parse_days(msg):
    m = re.search(r"(\d+)\s*(day|days|week|weeks|wk|wks)\b", msg, re.I)
    if m:
        n = int(m.group(1))
        return n * 7 if m.group(2).lower().startswith("w") else n
    if re.search(r"\btomorrow\b", msg, re.I):
        return 1
    if re.search(r"\bnext week\b", msg, re.I):
        return 7
    return 7


def _parse_subject(msg):
    code = re.search(r"\b([A-Z]{3})\s?(\d{3})\b", msg)
    if code:
        return f"{code.group(1)} {code.group(2)}"
    m = re.search(r"\b(?:for|on|in)\s+(?:my\s+|the\s+|an?\s+)?([A-Za-z][A-Za-z0-9 &+#-]{1,40}?)(?:\s+(?:exam|test|paper|course)s?\b|\s+in\s+\d|\s+next\b|\s*[.?!,]|$)", msg)
    if m and not re.match(r"^\d", m.group(1)):
        subject = m.group(1).strip()
        if subject.lower() not in ("exam", "my exam", "an exam", "the exam", "days", "weeks"):
            return subject
    return "your course"


# ------------------------------------------------------------------
# FAQ
# ------------------------------------------------------------------
FAQ = [
    (r"\bwhat('?s| is| does)\b.*\bsiwes\b|\bsiwes\b.*\bmean", (
        "**SIWES** is the *Students Industrial Work Experience Scheme*, run by the Industrial Training Fund (ITF). "
        "It places students from many courses — engineering, sciences, technology, environmental and management sciences — "
        "in real workplaces so they get hands-on experience before graduating.\n\n"
        "- Placements usually last a few months (often around 6 months for university students).\n"
        "- You keep an ITF logbook and get assessed at the end.\n"
        "- Your department's SIWES coordinator confirms the exact duration and the forms you need.\n\n"
        "Tip: filter the **Internships** board by type **SIWES** to see Abuja placements.")),
    (r"\b(cv|resume|résumé)\b", (
        "**CV tips for Nigerian students:**\n"
        "- Keep it to 1–2 pages, with a clean layout and one font.\n"
        "- Start with a 2–3 line profile: course, level, and what you're looking for.\n"
        "- Put projects before hobbies. For each project, say what you built, which tools you used and what the result was.\n"
        "- List skills recruiters search for, such as Python, Excel or Figma, and match them to the job description.\n"
        "- Add links to your GitHub, portfolio and LinkedIn. A Campus Connect profile works too.\n"
        "- Proofread, and export as PDF named like *Amina-Yusuf-CV.pdf*.")),
    (r"\binterview", (
        "**Interview preparation:**\n"
        "- Research the company: what they do, recent news, and their product.\n"
        "- Prepare 3 short stories using **STAR** (Situation, Task, Action, Result).\n"
        "- Practise *\"Tell me about yourself\"* in 60 seconds: your course, your strongest project, and why this role.\n"
        "- For tech roles, revise fundamentals and be ready to explain your own code.\n"
        "- Prepare 2 questions to ask them, such as *\"What would success look like in the first month?\"*\n"
        "- Arrive 15 minutes early. For online interviews, test your data, camera and lighting first.")),
    (r"\bhow\b.*\b(rsvp|attend)\b", (
        "To RSVP: open **Dashboard → Events**, then tap **RSVP** on the event card. The organiser gets notified, and you "
        "can tap **Share → Add to calendar** to save it to your phone. Tap again to cancel.")),
    (r"\bhow\b.*\b(post|publish|create)\b.*\bevent", (
        "Go to **Dashboard → Publish an event**. Add a title, pick a date and time, set the location and category, and "
        "optionally upload a cover image. You earn **+20 XP** for every event you publish.")),
    (r"\bhow\b.*\b(post|publish|create|add)\b.*\binternship", (
        "Open **Internships → Post an internship**. Add the company, role, location, work mode, stipend, deadline and "
        "required skills. Students apply inside the platform, and you manage applicants from **Posted by me**.")),
    (r"\bhow\b.*\bapply\b", (
        "Open **Internships**, choose a role and check your **skill match**, then tap **Apply**. Write a short cover note, "
        "add your portfolio link and attach your CV (PDF or Word). Track progress under **My applications**: "
        "Applied → Reviewing → Interview → Offer.")),
    (r"\bhow\b.*\b(message|chat|dm|contact)\b", (
        "Open anyone's profile and tap **Send message**, or go to **Messages** and search for a student by name, "
        "university or course.")),
    (r"\b(pomodoro|focus|concentrat|procrastinat|distract|motivat)", (
        "**Focus techniques that work:**\n"
        "- **Pomodoro:** 25 minutes of focused work, then a 5-minute break. Take a longer break after 4 rounds.\n"
        "- **Active recall:** close the book and write what you remember. It works better than re-reading.\n"
        "- **Spaced repetition:** review topics after 1, 3 and 7 days.\n"
        "- Put your phone in another room, or turn on Do Not Disturb.\n"
        "- Study with others: join a **study group** on Campus Connect.")),
]

DEFAULT_CHIPS = [
    {"label": "Summarise a note", "message": "Summarise a note"},
    {"label": "Make flashcards", "message": "Make flashcards from a note"},
    {"label": "Plan my exam in 7 days", "message": "Make a study plan for my exam in 7 days"},
    {"label": "Internships for my skills", "message": "Which internships match my skills?"},
    {"label": "Find a Python study group", "message": "Find a study group for Python"},
    {"label": "How do I earn XP?", "message": "How do I earn XP?"},
]

INTENTS = [
    ("greeting", r"^\s*(hi|hello|hey|salam|salaam|sannu|good (morning|afternoon|evening))\b"),
    ("help", r"\b(what can you do|help me|commands|how does this work|who are you)\b|^\s*help\s*$"),
    ("summarize", r"\b(summari[sz]e|summary|tl;?dr|key points)\b"),
    ("flashcards", r"\b(flash ?cards?|quiz me|quiz|test me|practice questions?)\b"),
    ("plan", r"\b(study plan|revision plan|timetable|exam|prepare for|reading plan)\b"),
    ("xp", r"\b(xp|my level|level up|badges?|points|leaderboard|my rank)\b"),
    ("internships", r"\b(internships?|siwes|it placement|jobs?|graduate trainee|placements?|vacanc(y|ies))\b"),
    ("groups", r"\b(study groups?|groups?|study partners?|study buddy|classmates)\b"),
    ("events", r"\b(events?|hackathons?|seminars?|career fair|meetups?|workshops?|conference)\b"),
    ("notes", r"\b(notes?|past questions?|materials?|resources?|slides|handouts?)\b"),
]


def detect_intent(message):
    for pattern, _answer in FAQ:
        if re.search(pattern, message, re.I):
            return "faq"
    for name, pattern in INTENTS:
        if re.search(pattern, message, re.I):
            return name
    return "search"


def _card(doc, badge=None):
    c = {"type": doc["type"], "id": doc["id"], "title": doc["title"], "subtitle": doc.get("subtitle", ""), "link": doc["link"]}
    if badge:
        c["badge"] = badge
    return c


# ------------------------------------------------------------------
# Main entry point
# ------------------------------------------------------------------
def respond(message, ctx, mode=None, note_id=None):
    """
    ctx = {
      "user": {...}, "level": {...}, "rules": [...],
      "notes": [doc], "groups": [doc], "events": [doc], "internships": [doc]
    }
    doc = {"type","id","title","subtitle","text","link", ...extra}
    """
    message = (message or "").strip()
    intent = mode or detect_intent(message)
    user = ctx.get("user") or {}
    first = (user.get("name") or "there").split()[0]
    out = {"intent": intent, "reply": "", "cards": [], "flashcards": [], "plan": [], "chips": []}

    def pick_note():
        notes = ctx.get("notes", [])
        if note_id:
            return next((n for n in notes if n["id"] == int(note_id)), None)
        hits = rank(message, notes, k=1, min_score=0.12)
        return hits[0] if hits else None

    def note_chips(verb, m):
        return [{"label": f"{verb}: {n['title'][:38]}", "message": f"{verb} “{n['title']}”", "mode": m, "note_id": n["id"]}
                for n in ctx.get("notes", [])[:5]]

    # ---------------- greeting / help ----------------
    if intent in ("greeting", "help"):
        out["reply"] = (
            f"Sannu {first}! 👋 I'm **Campus Brain**, your study assistant on Abuja Campus Connect.\n\n"
            "Here's what I can do:\n"
            "- **Summarise** any note on the Notes wall\n"
            "- Turn notes into **flashcards** so you can test yourself\n"
            "- Build a **study plan** for your exam, with spaced-repetition review days\n"
            "- Recommend **internships** that match your skills\n"
            "- Find **study groups**, **events** and **notes** on the platform\n"
            "- Answer questions about **SIWES, CVs and interviews**\n\n"
            "Try one of the suggestions below.")
        out["chips"] = DEFAULT_CHIPS
        return out

    # ---------------- FAQ ----------------
    if intent == "faq":
        for pattern, answer in FAQ:
            if re.search(pattern, message, re.I):
                out["reply"] = answer
                break
        if re.search(r"siwes|internship|apply", message, re.I):
            out["chips"] = [{"label": "Internships for my skills", "message": "Which internships match my skills?"}]
        return out

    # ---------------- summarise / flashcards ----------------
    if intent in ("summarize", "flashcards"):
        pasted = message.split(":", 1)[1].strip() if ":" in message else ""
        note = None if len(pasted) >= 160 else pick_note()
        verb = "Summarise" if intent == "summarize" else "Flashcards"
        if not note and len(pasted) < 160:
            out["reply"] = ("Which note should I use? Pick one below, or paste your own text after a colon, e.g. "
                            "*Summarise: (paste your lecture notes)*.")
            out["chips"] = note_chips(verb, intent) or [{"label": "Open the Notes wall", "message": "Show me the latest notes"}]
            return out
        text = pasted if not note else note["text_body"]
        title = "your text" if not note else f"“{note['title']}”"
        if note:
            out["cards"] = [_card(note, "Source")]
        if intent == "summarize":
            s = summarize(text, 3)
            if s["sentence_count"] <= 2:
                out["reply"] = f"{title} is already short, so here it is in brief:\n- " + "\n- ".join(s["sentences"] or [text])
            else:
                out["reply"] = f"**Summary of {title}:**\n- " + "\n- ".join(s["sentences"])
            if s["keywords"]:
                out["reply"] += "\n\n**Key terms:** " + ", ".join(s["keywords"])
            if note:
                out["chips"] = [{"label": "Make flashcards from this", "message": f"Flashcards “{note['title']}”",
                                 "mode": "flashcards", "note_id": note["id"]}]
        else:
            cards = flashcards(text, 5)
            if len(cards) < 2:
                out["reply"] = (f"{title} is too short to make good flashcards. Try a longer note, or paste more text after a colon.")
            else:
                out["flashcards"] = cards
                out["reply"] = f"Here are **{len(cards)} flashcards** from {title}. Answer each one in your head, then tap **Reveal** to check."
        return out

    # ---------------- study plan ----------------
    if intent == "plan":
        days = _parse_days(message)
        subject = _parse_subject(message)
        out["plan"] = study_plan(subject, days)
        capped = min(max(days, 1), 30)
        out["reply"] = (f"Here's a **{capped}-day study plan** for **{subject}**. It moves from learning to timed practice "
                        "to revision, and repeats topics on a schedule (spaced repetition) so they stick.")
        if days > 30:
            out["reply"] += " (I capped it at 30 days. Plan the first month, then ask me again.)"
        related = rank(subject, ctx.get("notes", []) + ctx.get("groups", []), k=3, min_score=0.18) if subject != "your course" else []
        if related:
            out["cards"] = [_card(d, "Related") for d in related]
            out["reply"] += "\n\nI also found these on Campus Connect that can help:"
        out["chips"] = [{"label": "Make flashcards", "message": "Make flashcards from a note"},
                        {"label": "Find a study group", "message": f"Find a study group for {subject}"}]
        return out

    # ---------------- XP ----------------
    if intent == "xp":
        lv = ctx.get("level") or {}
        top = sorted(ctx.get("rules", []), key=lambda r: -r["points"])[:6]
        out["reply"] = (f"You're **Level {lv.get('level', 1)} · {lv.get('name', 'Fresher')}** with **{lv.get('xp', 0)} XP**.")
        if lv.get("next_name"):
            out["reply"] += f" You need **{lv['to_next']} more XP** to reach **{lv['next_name']}**."
        out["reply"] += "\n\n**The fastest ways to earn XP:**\n" + "\n".join(f"- {r['label']}: **+{r['points']} XP**" for r in top)
        out["reply"] += "\n\nSmall actions like comments have daily limits, so quality beats spam. Badges unlock automatically."
        out["cards"] = [{"type": "page", "id": 0, "title": "Leaderboard & Campus Cup", "subtitle": "See where you rank across Abuja", "link": "/leaderboard"}]
        return out

    # ---------------- internships ----------------
    if intent == "internships":
        items = [i for i in ctx.get("internships", []) if i.get("is_open")]
        skills = user.get("skills") or ""
        query_terms = tokenize(message, drop_intent=True)
        if query_terms:
            hits = rank(message, items, k=6, min_score=0.05)
            if hits:
                items = hits
        scored = []
        for i in items:
            m = skill_match(skills, i.get("skills", ""))
            scored.append((m["percent"], i, m))
        scored.sort(key=lambda x: (-x[0], x[1].get("days_left", 999)))
        top = scored[:4]
        if not top:
            out["reply"] = "There are no open internships right now. Check back soon, or post one if your company is hiring."
            return out
        if not skills:
            out["reply"] = ("You haven't added skills to your profile yet, so I can't calculate a match. "
                            "Add them in **Settings → Skills** (e.g. *Python, Excel, Figma*). Here are the latest open roles:")
        else:
            best = top[0]
            out["reply"] = f"Based on your skills (*{skills}*), here are your best matches."
            if best[2]["missing"]:
                out["reply"] += (f" For **{best[1]['title']}**, learning **{', '.join(best[2]['missing'][:3])}** "
                                 "would raise your match.")
        out["cards"] = [_card(i, f"{p}% match" if skills else i.get("mode", "")) for p, i, _ in top]
        return out

    # ---------------- platform search (groups / events / notes / anything) ----------------
    pools = {"groups": ctx.get("groups", []), "events": ctx.get("events", []), "notes": ctx.get("notes", [])}
    labels = {"groups": "study groups", "events": "events", "notes": "notes"}
    if intent in pools:
        hits = rank(message, pools[intent], k=4)
        if hits:
            noun = labels[intent] if len(hits) != 1 else {"groups": "study group", "events": "event", "notes": "note"}[intent]
            out["reply"] = f"I found **{len(hits)} {noun}** that match:"
            out["cards"] = [_card(h) for h in hits]
        else:
            latest = pools[intent][:3]
            if tokenize(message, drop_intent=True):
                out["reply"] = f"I couldn't find {labels[intent]} matching that exactly."
            else:
                out["reply"] = f"Here are the latest {labels[intent]}."
            if latest:
                if tokenize(message, drop_intent=True):
                    out["reply"] += " Here are the latest ones instead:"
                out["cards"] = [_card(d) for d in latest]
            if intent == "groups":
                out["reply"] += "\n\nCan't find the right group? Start one from the **Dashboard**, and you'll earn **+15 XP**."
        return out

    everything = ctx.get("notes", []) + ctx.get("groups", []) + ctx.get("events", []) + ctx.get("internships", [])
    hits = rank(message, everything, k=4, min_score=0.08)
    if hits:
        out["reply"] = "Here's what I found on Campus Connect:"
        out["cards"] = [_card(h) for h in hits]
    else:
        out["reply"] = ("I'm not sure how to help with that yet. I'm best at studying, notes, exam plans, study groups, "
                        "events and internships. Try one of these:")
        out["chips"] = DEFAULT_CHIPS
    return out
