# Abuja Campus Connect

A modern campus community platform for students across Abuja, Nigeria — built with
**HTML, CSS, JavaScript and Python (Flask + SQLite)**.

> **Ticketing and application checks.** The app now has paid event tickets with Paystack and QR check-in. It installs on phones as an app (PWA) and provides an offline fallback screen. It ships with 68 automated tests, GitHub Actions CI, privacy-first analytics, SEO with social previews, and one-click deploy files for Render, Docker and Railway.
>
> Also included: Phase 3 (Internship Board, XP & Leaderboard, Admin Dashboard, Campus Brain AI assistant), Phase 2 (notifications, DMs, attachments, covers, saved items, share links, trending) and Phase 1 (profiles, RSVP and join, likes and comments, filters, settings).

## Features

- **Split-screen auth** with separate sign-in and registration pages
- **Secure accounts** — hashed passwords, server sessions, security headers
- **User profiles** (`/profile/<id>`) — bio, course, year, skills, GitHub/LinkedIn, avatar upload, activity stats
- **Account settings** — edit profile, upload profile photo, change password
- **Events** — publish with category, RSVP / unattend, view attendee count
- **Study groups** — create, join / leave, member counts
- **Notes wall** — share summaries and resources, categorised
- **Likes** — like events, groups and notes
- **Comments** — threaded discussions on every item
- **Search & filters** — live search + category filter across all feeds
- **Dashboard** — dark sidebar, stat cards, publish forms, tabbed feeds

### Phase 2
- **Notifications** — bell with unread badge; alerts when someone likes, comments, RSVPs or joins your group (never for your own actions); mark one/all read
- **Direct messaging** (`/messages`) — 1-to-1 chat, student search, unread counts, Sent/Seen receipts, live updates via polling (no WebSockets needed), mobile-friendly
- **File attachments** — attach PDF/Word/PowerPoint/Excel/TXT/images/ZIP (max 5 MB) to notes; files are stored outside `static/` and served through a download route
- **Event cover images** — optional cover photo on events
- **Real date picker** — events use date + time inputs; stored as ISO and shown as "Monday, 28 December 2026 · 15:30"
- **Saved items** — bookmark events, groups and notes; "Saved" tab on the dashboard
- **Share** — WhatsApp, X, LinkedIn, copy link, and **Add to calendar (.ics)** for events
- **Public share pages** (`/share/<event|group|note>/<id>`) with Open Graph tags for link previews
- **Trending & Suggested for you** — scored by likes, comments, RSVPs/members with a freshness boost; suggestions prefer your university
- **Mobile navigation** — sidebar becomes a compact top nav on phones

### Phase 3
- **Internship Board** (`/internships`)
  - Browse Abuja roles (SIWES, internship, part-time, graduate trainee) with filters for work mode and type.
  - Sort by **best match**: every role shows a skill-match ring built from *your* profile skills, with the skills you have and the skills to grow.
  - Apply with a cover note, portfolio link and an optional **CV upload** (PDF or Word). CVs are private: only the applicant, the poster and admins can download them.
  - **My applications**: a stage tracker (Applied → Reviewing → Interview → Offer / Not selected). You can withdraw while the application is still early.
  - **Posted by me**: pipeline counts, applicant cards with match % and level, and a stage dropdown. Every stage change **notifies the student**.
  - Share links (`/internships?id=3`), deadlines with countdowns, open/close, and featured roles.
- **XP, Levels & Badges** (`/leaderboard`)
  - XP for useful actions: posting, commenting, RSVPs, applying, completing your profile, and receiving likes.
  - Daily caps stop spam. XP is **revoked** if you unlike, un-RSVP, leave, withdraw, or if the content is deleted.
  - 5 levels: Fresher → Explorer → Contributor → Campus Leader → Campus Legend. A live XP bar sits in the sidebar.
  - 10 badges, computed live, with progress bars.
  - Leaderboard for this week, the month or all time, filterable by university, with a podium.
  - **Campus Cup**: total XP per university.
- **Campus Brain, the AI Study Assistant** (`/assistant`)
  - **No API key needed.** A built-in engine retrieves answers (TF-IDF) from the notes, groups, events and internships on the platform.
  - Summarises notes, makes **flashcards** (tap to reveal), and builds day-by-day **exam study plans** with checkboxes.
  - Matches internships to your skills, finds study groups, and answers FAQs (SIWES, NYSC, CGPA, platform help).
  - Chat history, suggestion chips and result cards that link to real content.
  - Optional LLM: set `AI_API_KEY` (plus `AI_BASE_URL` and `AI_MODEL`) for any OpenAI-compatible API to rewrite answers more fluently. It falls back to the built-in engine automatically.
  - Rate limit: 20 questions per 5 minutes.
- **Admin Dashboard** (`/admin`, admins only)
  - KPIs, a 14-day activity and sign-ups chart (pure SVG, no chart library), content mix, students by university, the internship pipeline and top contributors.
  - **Reports queue**: students report posts with a reason. Admins dismiss or remove them, and the author is notified.
  - **Users**: search, suspend or restore (a suspended user is signed out immediately), and make or remove admins (admins can't change their own account).
  - **Content**: search and remove any post (files, likes, comments and XP are cleaned up), and feature internships.
  - **Audit log** of every admin action.
- Friendly 403/404 pages, plus JSON errors for `/api/*`.

### Phase 4 — Launch & Scale
- **Paid event tickets** with Paystack, Nigeria's card, bank-transfer and USSD rails.
  - Organisers set a **ticket price (₦)** and **seat limit** when publishing an event.
  - Cards show a price badge, "Get ticket", "View ticket", "Sold out", or "Sales" for the organiser.
  - **Test mode out of the box.** With no Paystack key, a built-in checkout simulates payment, so the whole flow works in a demo. Add `PAYSTACK_SECRET_KEY` and the same button opens real Paystack checkout.
  - **Safe payments:**
    - Every payment is **verified server-side** with Paystack, and the amount and currency must match.
    - The webhook checks the **HMAC-SHA512 signature**.
    - Fulfilment is **idempotent and race-safe**, so a webhook and a redirect arriving together never create two tickets.
    - A pending checkout **holds the seat for 30 minutes**, so popular events can't oversell.
    - Paid events can't be deleted, and free RSVPs are blocked on ticketed events.
  - **QR tickets** (`/tickets/<code>`):
    - A boarding-pass style ticket you can print or save as PDF, with add-to-calendar.
    - Only the holder, the organiser or an admin can open it.
  - **Door check-in:**
    - The organiser scans the QR with any phone camera and taps **Check in**.
    - A second scan is refused ("Already checked in at 16:24") and the ticket is stamped USED.
  - **Sales dashboard** (`/tickets` → Sales): revenue, tickets sold, attendance %, and the attendee list with check-in status. Organisers get a 🎟 notification for every sale.
- **Installable app (PWA)**
  - Manifest, maskable icons, app shortcuts and an "Install the app" button.
  - A service worker gives instant repeat loads and a branded **offline page**.
  - **Tickets require connectivity** to protect private data.
  - The private offline cache is **wiped on sign-out** (shared phones), and unread counts show on the home-screen icon (Badging API).
- **Automated tests + CI**
  - **68 pytest tests**: pages, auth, rate limiting, the full ticket flow, mocked Paystack (live verify, amount-mismatch rejection, webhook signatures), privacy, XSS escaping, admin access and analytics.
  - GitHub Actions runs them on Python 3.11, 3.12 and 3.13, then boots the app under **Gunicorn** and smoke-tests it.
- **Production hardening**
  - Gunicorn-ready, with proxy-aware HTTPS (ProxyFix) and `Secure` cookies.
  - The secret key is auto-generated and persisted.
  - All data lives under one `DATA_DIR` (a persistent disk).
  - SQLite runs in WAL mode with busy timeouts, a **startup lock** (so multiple workers never double-seed or disagree on the secret key), and leaked-connection cleanup.
  - Asset cache-busting (`?v=`) means users never run stale JavaScript after a deploy.
  - **Login brute-force protection:** 8 failed attempts per IP or per account in 15 minutes returns HTTP 429.
- **Analytics & SEO**
  - **Cookieless analytics** with no third-party scripts and no IPs stored; each visitor is a daily-rotating anonymous hash. Bots, prefetches and API calls are ignored.
  - Admin → **Traffic** shows views and visitors for the last 14 days, top pages, referrers and devices.
  - `robots.txt` blocks private areas.
  - `sitemap.xml` lists public pages and every shareable event, group and note.
  - Social previews: Open Graph and Twitter cards with a branded 1200×630 share image.
  - **JSON-LD structured data:** WebSite and Organization on the home page, and **Event** on shared event pages, with price in NGN, so events can appear as Google rich results.

## Run locally

```bash
cd abuja-campus-connect
pip install -r requirements.txt     # flask, qrcode, gunicorn
python app.py
# open http://127.0.0.1:5001
```

## Demo account (seeded on first run)

| Role | Email | Password |
|------|-------|----------|
| Student (demo content + internship poster) | `team@abujacampusconnect.ng` | `demo1234` |
| Admin | `admin@abujacampusconnect.ng` | `admin1234` |

### Environment variables (all optional)

| Variable | Purpose |
|----------|---------|
| `SECRET_KEY` | Session signing key. If unset, a random key is generated once and saved to `DATA_DIR/.secret_key`. |
| `DATA_DIR` | Folder for the database, uploads, attachments and secret key. On Render point it at the persistent disk (`/var/data`). Default: the project folder. |
| `DB_PATH` | Override the database file (default `DATA_DIR/campus.db`). |
| `PORT` | Port for `python app.py` (default `5001`). Hosts set this automatically. |
| `PAYSTACK_SECRET_KEY` | Turns on **real payments**. Leave it unset for test mode. `sk_test_…` uses Paystack's sandbox; `sk_live_…` takes real money. |
| `PAYSTACK_PUBLIC_KEY` | Your Paystack public key (kept for future inline checkout). |
| `CROSS_SITE_COOKIES` | Set to `1` to force iframe-safe cookies (`SameSite=None; Secure; Partitioned`). Auto-detected on HTTPS. |
| `ADMIN_PASSWORD` | Password for the seeded admin account. |
| `ADMIN_EMAILS` | Comma-separated emails that are promoted to admin on start-up. |
| `AI_API_KEY` | Enables LLM-polished answers in Campus Brain. |
| `AI_BASE_URL` | OpenAI-compatible base URL (default `https://api.openai.com/v1`). |
| `AI_MODEL` | Model name (default `gpt-4o-mini`). |

## API reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/register` | Create account |
| POST | `/api/login` | Sign in |
| POST | `/api/logout` | Sign out |
| GET | `/api/me` | Current user |
| GET | `/api/stats` | Platform counts |
| GET | `/api/users/<id>` | Public profile |
| POST | `/api/profile` | Update own profile |
| POST | `/api/avatar` | Upload profile photo |
| POST | `/api/password/change` | Change password |
| GET/POST | `/api/events` | List / create events |
| POST/DELETE | `/api/events/<id>/rsvp` | RSVP toggle |
| DELETE | `/api/events/<id>` | Delete own event |
| GET/POST | `/api/groups` | List / create groups |
| POST/DELETE | `/api/groups/<id>/join` | Join toggle |
| DELETE | `/api/groups/<id>` | Delete own group |
| GET/POST | `/api/notes` | List / create notes |
| DELETE | `/api/notes/<id>` | Delete own note |
| POST | `/api/likes` | Like / unlike toggle |
| GET/POST | `/api/comments` | List / post comments |
| DELETE | `/api/comments/<id>` | Delete own comment |
| GET | `/api/notifications` | Latest notifications + unread count |
| POST | `/api/notifications/read` | Mark one (`{id}`) or all read |
| GET | `/api/badges` | Unread notifications + messages (polling) |
| GET | `/api/people?q=` | Find students to message |
| GET | `/api/conversations` | Conversation list |
| GET/POST | `/api/messages/<user_id>` | Thread (`?after=<id>` for new only) / send |
| POST | `/api/events/<id>/cover` | Upload event cover (multipart `cover`) |
| GET | `/api/events/<id>/calendar.ics` | Calendar file |
| POST | `/api/notes/<id>/attachment` | Attach file (multipart `file`) |
| GET | `/api/notes/<id>/download` | Download attachment |
| GET/POST | `/api/bookmarks` | List saved / toggle save |
| GET | `/api/trending` | Trending + suggestions |
| GET | `/share/<type>/<id>` | Public share page |
| GET/POST | `/api/internships` | List (`?q=&mode=&type=&sort=newest\|deadline\|match`) / post a role |
| GET/PATCH/DELETE | `/api/internships/<id>` | View / open-close / delete |
| POST/DELETE | `/api/internships/<id>/apply` | Apply (multipart: `cover_letter`, `portfolio`, `cv`) / withdraw |
| GET | `/api/applications/mine` | My applications |
| GET | `/api/internships/mine` | My postings + stage counts |
| GET | `/api/internships/<id>/applicants` | Applicants (poster/admin) |
| POST | `/api/applications/<id>/status` | Move stage (notifies applicant) |
| GET | `/api/applications/<id>/cv` | Download CV (applicant/poster/admin) |
| GET | `/api/gamification/me` | Level, XP history, badges, ranks, rules |
| GET | `/api/leaderboard` | `?period=week\|month\|all&university=` + Campus Cup |
| POST | `/api/assistant` | Ask Campus Brain (`{message, mode?, note_id?}`) |
| GET/DELETE | `/api/assistant/history` | Chat history / clear |
| POST | `/api/reports` | Report a post |
| GET | `/api/admin/overview` | KPIs + charts data |
| GET/POST | `/api/admin/users[/<id>]` | Search / ban, unban, make_admin, remove_admin |
| GET/DELETE | `/api/admin/content[/<type>/<id>]` | Moderate content |
| POST | `/api/admin/internships/<id>/feature` | Feature toggle |
| GET/POST | `/api/admin/reports[/<id>]` | Reports queue / dismiss, remove |
| GET | `/api/admin/log` | Audit log |
| GET | `/health` | Health check |
| POST | `/api/events/<id>/checkout` | Start ticket checkout → `{url}` (Paystack or the test checkout) |
| POST | `/api/payments/demo/<ref>` | Test mode only: `{action: "pay" \| "cancel"}` |
| GET | `/payments/callback` | Paystack redirect target; verifies, then sends you to the ticket |
| POST | `/api/payments/webhook` | Paystack webhook (`X-Paystack-Signature` HMAC-SHA512) |
| GET | `/api/tickets/mine` | My paid tickets |
| GET | `/api/tickets/sales` | Organiser: sales, revenue and attendees per ticketed event |
| POST | `/api/tickets/<code>/checkin` | Organiser: check a ticket in (409 if already used) |
| GET | `/tickets/<code>/qr.svg` | QR code image (holder / organiser / admin only) |
| GET | `/api/admin/traffic` | Admin: cookieless analytics |
| GET | `/manifest.webmanifest`, `/sw.js`, `/offline` | PWA |
| GET | `/robots.txt`, `/sitemap.xml` | SEO |

Append `?category=<Category>&q=<search>` to `/api/events`, `/api/groups`, `/api/notes` to filter.

## Project structure

```
abuja-campus-connect/
├── app.py                 # Flask backend + SQLite schema + all routes
├── gamification.py        # XP ledger, levels, badges, leaderboards, Campus Cup
├── ai_engine.py           # Campus Brain: TF-IDF retrieval, summaries, flashcards, study plans
├── requirements.txt       # flask, qrcode, gunicorn
├── requirements-dev.txt   # + pytest
├── tests/                 # 68 pytest tests (conftest uses a throw-away DATA_DIR)
├── .github/workflows/ci.yml  # GitHub Actions: tests on 3.11–3.13 + Gunicorn smoke test
├── render.yaml            # Render Blueprint (web service + 1 GB persistent disk)
├── Procfile               # Railway / Heroku-style start command
├── Dockerfile             # any container host (Fly.io, Koyeb, a VPS)
├── .env.example           # every setting, documented
├── templates/
│   ├── index.html         # landing
│   ├── login.html         # split-screen sign in
│   ├── register.html      # split-screen sign up
│   ├── dashboard.html     # dark sidebar dashboard
│   ├── profile.html       # public profile
│   ├── settings.html      # profile + password settings
│   ├── messages.html      # direct messaging
│   ├── share.html         # public share page
│   ├── internships.html   # internship board
│   ├── leaderboard.html   # XP, badges, Campus Cup
│   ├── assistant.html     # Campus Brain chat
│   ├── admin.html         # admin dashboard
│   ├── error.html         # 403 / 404
│   ├── checkout.html      # test-mode checkout
│   ├── tickets.html       # my tickets + organiser sales
│   ├── ticket.html        # QR ticket / door check-in
│   ├── offline.html       # PWA offline page
│   ├── _pwa_head.html     # manifest, icons, theme colour, service worker
│   ├── _sidebar.html      # shared sidebar partial
│   └── _bell.html         # notification bell partial
├── static/
│   ├── css/style.css       # full design system
│   └── js/                 # common, main, auth, dashboard, messages, profile, settings,
│                          # internships, leaderboard, assistant, admin, tickets, pwa, sw
├── static/icons/           # app icons (192/512/maskable), favicon, og-image.png
├── static/uploads/         # avatars + covers/
└── attachments/            # note files (private, served via download route)
```

## Next phases (see ROADMAP.md)

Phase 2: ✅ Done.
Phase 3: ✅ Internship board, gamification, admin dashboard and AI assistant are done. Next: OAuth, email, dark mode and Hausa.
Phase 4: ✅ Payments and tickets, PWA, tests and CI, analytics and SEO, and deploy-ready. Your next step is to push to GitHub and deploy (see below).

## Try Phase 2 with two accounts

1. Sign in as the demo account in one browser window.
2. Open a private/incognito window and register a second student.
3. As the second student: like, comment on, or RSVP to a demo event, then message "Campus Team" from their profile.
4. Back in the first window, the bell and the Messages badge update within about 15 seconds.

## Try Phase 3

1. **As a student:** register, then add skills in Settings (e.g. `Python, SQL, Excel`). Open **Internships**, sort by *Best match*, and apply. Watch the XP toast and the sidebar bar move.
2. **As the poster:** sign in as `team@abujacampusconnect.ng` and go to **Internships → Posted by me → View applicants**. Download the CV and move the student to *Interview*. The student gets a notification.
3. **Campus Brain:** ask "Which internships match my skills?", pick a note and press **Flashcards**, or build a 7-day plan for "CSC 201".
4. **Leaderboard:** compare this week against all time and check the Campus Cup.
5. **Moderation:** as a student, press **Report** on a post. Then sign in as `admin@abujacampusconnect.ng`, open **Admin → Reports** and remove or dismiss it, and try suspending a user in **Users**.

## Try Phase 4

1. **Buy a ticket.**
   - Register a new student and find **Abuja Tech Career Fair 2026** (₦2,000, 150 seats).
   - Tap **Get ticket**, then **Pay ₦2,000** on the test checkout. You land on your QR ticket.
2. **Check in at the door.**
   - Sign in as `team@abujacampusconnect.ng` (the organiser). The bell shows the sale.
   - Open **Tickets → Sales**, then **Open** the attendee's ticket and press **Check in**.
   - Try again: it's refused, and the ticket shows USED.
3. **Sell your own.** In **Publish an event**, set a price (e.g. `1500`) and seats (e.g. `80`). The hint shows your maximum revenue.
4. **Install it.**
   - In Chrome or Edge, use **Install the app** in the sidebar, or the install icon in the address bar.
   - On iPhone: Share → Add to Home Screen.
   - Open a ticket, switch to airplane mode, and open it again.
5. **Analytics:** sign in as admin and go to **Admin → Traffic**.
6. **Run the tests:**
   ```bash
   pip install -r requirements-dev.txt
   python -m pytest        # 68 passed
   ```

## Deploy (Render, about 10 minutes)

1. Push this folder to a **GitHub** repo. `.gitignore` already keeps the database, uploads and secret key out of it.
2. In Render, choose **New + → Blueprint** and pick the repo. `render.yaml` creates:
   - a Python web service running Gunicorn in the Frankfurt region (closest to Nigeria);
   - a **1 GB persistent disk** at `/var/data`, with `DATA_DIR=/var/data`, so accounts and uploads survive deploys;
   - a generated `SECRET_KEY` and a `/health` check.
3. Fill in the prompted values: `ADMIN_PASSWORD` (required), plus optional `PAYSTACK_SECRET_KEY` and `AI_API_KEY`.
4. **Custom domain:** in Settings → Custom Domains, add `campusconnect.ng` (or a free `*.onrender.com` URL works). Add the CNAME at your registrar. Render issues the HTTPS certificate automatically.
5. Push to `main`. GitHub Actions runs the tests, and Render redeploys.

> Note: persistent disks need Render's **Starter** plan. On the free plan the app runs, but the database resets on every deploy.
> **Other hosts:**
> - **Railway** uses the `Procfile`. Add a Volume mounted at `/data` and set `DATA_DIR=/data`.
> - **Fly.io, Koyeb or a VPS:** use the `Dockerfile`.
> - **PythonAnywhere** (free, files persist): point the WSGI file at `app:app`.

### Going live with Paystack
1. Create an account at **dashboard.paystack.com** and go to **Settings → API Keys & Webhooks**.
2. Set `PAYSTACK_SECRET_KEY`. Start with `sk_test_…`, and pay with Paystack's test card `4084 0840 8408 4081`, any future expiry, CVV `408`, PIN `0000`, OTP `123456`.
3. Set the **Webhook URL** to `https://YOUR-DOMAIN/api/payments/webhook`. The callback URL is sent automatically.
4. Once your business is verified, swap in `sk_live_…`. The test-mode banner and the simulated checkout switch off automatically.


## Sessions, uploads and deployment

Use an HTTPS reverse proxy. Render, Railway and Vercel enable one trusted forwarded
HTTPS/IP hop. For other hosts, enable `TRUST_PROXY=1` only when the app is reachable
exclusively through one trusted proxy. HTTPS sessions default to Secure, HttpOnly
and SameSite=Lax. Set `CROSS_SITE_COOKIES=1` only for HTTPS previews that require
partitioned iframe cookies. The API checks browser request origin on writes.
Password changes invalidate existing sessions. This upgrade also requires users
with older cookies to sign in again.

Avatar and cover images are checked and re-encoded before publication. Note and
CV uploads receive format checks and keep download-only responses. Format checks
do not detect malware. Use authorized files and keep the data directory private.

## Backup and restoration drill

Set `DATA_DIR` to a durable mount, use the default database location within it
and keep any externally supplied secret in the host's secret manager. Stop
application workers before copying so the SQLite database and attachments
represent the same point in time. Use an existing private parent directory for
the destination. Restore into a fresh directory:

```sh
python backup.py /var/data /private-backups/campus-snapshot
python backup.py /private-backups/campus-snapshot /var/restore-check/campus
```

Start an isolated application with `DATA_DIR` set to the restored directory.
Check health, log in with a test account, and retrieve a test attachment.
Switch real traffic only after confirming the snapshot and rollback path.
Use `--database` for a custom database filename inside the source. Snapshots may
contain personal data and a local signing secret. Restrict access and retention.
The automated drill uses synthetic accounts and attachment data.

## Payments

With no Paystack key configured, the app uses the demo gateway. Test mode does
not move money. The suite mocks Paystack initiation and verification, checks
webhook HMAC signatures, rejects inconsistent payment data and exercises replay
behavior. Configure Paystack separately and use its sandbox to verify the real
network contract before using production credentials.

A malformed checkout response from the payment provider returns a retryable
error and releases the pending reservation. This behaviour is covered with a
mock. Verify delayed callbacks and reconcile payments before a live release.

## Interface review

Use isolated data for screenshots and tests. Start the local application with
`DATA_DIR` pointing to a new directory. Leave the payment and assistant provider
keys unset to use demo tickets and the built-in study assistant. The dashboard
announces feed loading and failure. Changing its search or category retries the
feed. Administrator pages keep their existing role checks.

### Hosting account workflows

Use a long-running Flask host with one persistent data volume shared by all
workers. Set `DATA_DIR` to that volume and supply the same `SECRET_KEY` to
every worker and across restarts. Keep the existing database and signing key
when migrating so existing accounts and sessions remain valid.

Vercel function instances cannot share this application's SQLite database,
uploads or locally generated session key through their local filesystems.
A public landing page responding on Vercel does not establish that accounts
will survive a cold start or instance change. Use the public alias directly
when testing, instead of a deployment URL protected by Vercel sign-in.
