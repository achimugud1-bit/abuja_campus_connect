# Abuja Campus Connect — Feature Roadmap

**Vision:** From a clean student website → Nigeria's #1 campus community platform for Abuja universities.

**Current state (DONE):** Secure login/register, SQLite database (4 tables), Events / Study Groups / Notes CRUD, search, live stats, TN Build-style split-screen design, demo seed data.

**Stack:** HTML + CSS + JavaScript + Python (Flask + SQLite). All features below stay in this stack unless noted.

---

## Phase 1 — Polish & Real-Life Ready ✅ DONE
*Goal: Make it feel like a product real students could use tomorrow.*

| # | Feature | What It Does | Why It Matters | Effort |
|---|---------|--------------|----------------|--------|
| 1.1 | **User Profiles** | Public profile page: bio, university, course, year, skills, GitHub/LinkedIn links (like the TN Build form) | Recruiters & classmates can find you; huge portfolio value | Medium |
| 1.2 | **Edit Profile + Avatar Upload** | Change name/bio, upload profile photo (Pillow resize) | Real-life essential; shows file handling skill | Medium |
| 1.3 | **Join / Leave Groups + RSVP to Events** | Membership tables — "I'm attending", member counts | Turns browsing into a real community | Easy |
| 1.4 | **Likes + Comments** | Like events/notes, comment threads | Engagement; proves relational DB skills | Medium |
| 1.5 | **Categories & Filters** | Filter by university, category (Tech, Career, Social...), date; sort newest/oldest | Usable at scale; real product behaviour | Easy |
| 1.6 | **Password Change + Account Settings** | Change password, delete account, session info | Trust & security for real users | Easy |

**Phase 1 deliverable:** A complete, trustworthy student platform.

---

## Phase 2 — Community & Engagement ✅ DONE
*Goal: Make students come back every day.*

| # | Feature | What It Does | Why It Matters | Effort |
|---|---------|--------------|----------------|--------|
| 2.1 | **Notifications** | Bell icon: new comments, group joins, event reminders | Retention; real SaaS feature | Medium |
| 2.2 | **Direct Messaging** | 1-to-1 chat between students (polling, no WebSockets needed) | Campus messaging without WhatsApp chaos | Hard |
| 2.3 | **File Attachments for Notes** | Upload PDFs/slides to notes (secure storage, size limits) | Real study resource sharing | Medium |
| 2.4 | **Event Cover Images** | Upload image per event, shown in cards | Visual polish; file handling | Easy |
| 2.5 | **Bookmarks / Saved Items** | Save events & notes for later | Personal library; easy win | Easy |
| 2.6 | **Share Buttons** | Share to WhatsApp, X, copy link, add to Google Calendar (.ics) | Growth + real-life utility | Easy |
| 2.7 | **Trending & Recommendations** | "Trending this week" by likes; "Suggested for you" by university | Smart product feel | Medium |

**Phase 2 deliverable:** A living community, not just a CRUD app.

---

## Phase 3 — Advanced / Portfolio Wow ✅ CORE DONE (3.1–3.4)
*Goal: Features that make recruiters say "wow" — intermediate → advanced.*

| # | Feature | What It Does | Why It Matters | Effort |
|---|---------|--------------|----------------|--------|
| 3.1 ✅ | **Internship Board** (original Abuja-focused design) | Post internships, apply with portfolio link, track applications | Directly inspired by your screenshot; unique differentiator | Hard |
| 3.2 ✅ | **Gamification: XP, Badges, Leaderboard** | Earn XP for posting/helping; badges (First Post, Helper, Top Contributor) | Learn2Earn-style; addictive + memorable | Medium |
| 3.3 ✅ | **Admin Dashboard** | Manage users, moderate content, platform analytics with hand-built SVG charts | Shows full-stack + data skills | Hard |
| 3.4 ✅ | **AI Study Assistant** | Python chatbot that summarises notes, suggests study groups, answers campus FAQs | AI is the #1 portfolio buzzword in 2026 | Hard |
| 3.5 | **Google Sign-In (OAuth)** | "Continue with Google" alongside email login | Real product standard; OAuth skill | Medium |
| 3.6 | **Email Notifications** | Welcome email, event reminders (Flask-Mail + SMTP) | Real-life production feature | Medium |
| 3.7 | **Dark Mode + Hausa Language Toggle** | Theme switch; English/Hausa for key UI strings | Accessibility + local relevance (Kano/Abuja) | Medium |

**Phase 3 deliverable:** A platform with AI, payments-ready architecture, and admin power.

**What shipped in Phase 3:**
- **Internship Board** (`/internships`): split list and detail view, a live **skill-match score** for every role, SIWES, internship, part-time and graduate trainee types, apply with a cover note, portfolio link and CV, a **My applications** tracker (Applied → Reviewing → Interview → Offer), and a **Posted by me** applicant pipeline where changing a stage notifies the student.
- **XP & Badges** (`/leaderboard`): an append-only XP ledger with daily caps. XP is revoked when the student unlikes, un-RSVPs, leaves a group, withdraws or deletes content. There are 5 levels, 10 live badges, weekly, monthly and all-time leaderboards, and the **Campus Cup** (university vs university).
- **Admin Dashboard** (`/admin`): KPIs, a 14-day activity chart, content mix, the internship pipeline, a reports queue (dismiss or remove), user management (suspend, restore, roles), content moderation and featuring, and an audit log.
- **Campus Brain** (`/assistant`): an AI study assistant with no API key needed. It uses TF-IDF retrieval over platform content, note summaries, flashcards, exam study plans, internship matching and FAQs (SIWES, NYSC, CGPA). It can optionally use any OpenAI-compatible LLM and is rate-limited.
- **Report button** on every post, with moderation notifications sent to authors.

Still open from Phase 3: 3.5 Google Sign-In, 3.6 Email notifications, 3.7 Dark mode and the Hausa language toggle.

---

## Phase 4 — Launch & Scale ✅ DONE
*Goal: Deploy it for real students.*

| # | Feature | Status | What was built |
|---|---------|--------|----------------|
| 4.1 | **Production Deployment** | ✅ Ready to deploy | `render.yaml` (Gunicorn + persistent disk), `Procfile`, `Dockerfile`, `.env.example`. Also: ProxyFix/HTTPS cookies, `DATA_DIR`, an auto-persisted secret key, SQLite WAL with a multi-worker startup lock, asset cache-busting, and login rate limiting. *Decision:* stayed on SQLite on a persistent disk instead of PostgreSQL. It is plenty for a campus-sized app and keeps it free to run locally (see "Later" for Postgres). |
| 4.2 | **Payments (Paystack)** | ✅ Done | Paid event tickets, seat limits with 30-minute holds, server-side verification, a signed webhook, idempotent fulfilment, QR tickets, door check-in and an organiser sales dashboard. Test mode works without keys. |
| 4.3 | **PWA / Mobile Install** | ✅ Done | Manifest, icons, shortcuts, install button, service worker, offline page, network-only tickets, cache wiped on sign-out, and an app-icon unread badge. |
| 4.4 | **Automated Tests + CI** | ✅ Done | 61 pytest tests and GitHub Actions on Python 3.11–3.13 with a Gunicorn boot smoke test. |
| 4.5 | **Analytics & SEO** | ✅ Done | Cookieless analytics plus an admin Traffic tab, `robots.txt`, `sitemap.xml`, Open Graph/Twitter cards with a share image, and JSON-LD (WebSite, Organization, Event). |

**Phase 4 deliverable:** a real product, ready for a public link. The only step left is yours: push to GitHub and click deploy on Render.

### Later (nice-to-have, not built yet)
- **Web Push notifications** (VAPID + `pywebpush`) so phones buzz when the app is closed. Today: the in-app bell, plus a badge on the installed app icon.
- **Flutterwave** as a second gateway, and **sponsored posts**. The ticket model already supports more providers.
- **PostgreSQL** (Render Postgres / Neon) once traffic outgrows a single SQLite file.
- Still open from Phase 3: Google Sign-In, email notifications, dark mode, Hausa language.

---

## Priority Matrix (Build In This Order)

**Highest impact, lowest effort first:**
1. Profiles + Edit Profile (1.1, 1.2) — biggest portfolio jump
2. Join/RSVP + Likes/Comments (1.3, 1.4) — makes it feel alive
3. Categories/Filters + Bookmarks (1.5, 2.5) — quick wins
4. Notifications (2.1) — retention
5. Internship Board (3.1) — your unique TN Build-inspired feature
6. Admin Dashboard (3.3) — advanced proof
7. AI Assistant (3.4) — wow factor
8. Deploy (4.1) — shareable link

## Suggested Timeline

- **Today:** Phase 1 (Profiles, RSVP, Likes, Filters)
- **Tomorrow:** Phase 2 (Notifications, Bookmarks, Share, Images)
- **This week:** Phase 3 ✅ (Internship Board, XP & Leaderboard, Admin, AI Assistant)
- **Next week:** Phase 4 ✅ (Payments & tickets, PWA, tests + CI, analytics + SEO, deploy files)

## New Python Packages Needed (All Free)
`Pillow` (images), `Flask-Mail` (email), `Authlib` (Google OAuth), `python-dotenv` (secrets), `pytest` (tests)

---

*All four phases are built. Next up: deploy it, then pick anything from "Later".*
