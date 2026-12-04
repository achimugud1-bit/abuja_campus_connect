"""
Gamification engine for Abuja Campus Connect — XP, levels, badges, leaderboards.

Design notes
------------
* XP is an append-only LEDGER (table `xp_events`), not a counter column.
  - Every point is auditable ("why do I have 145 XP?" -> show the ledger).
  - UNIQUE(user_id, action, ref_key) makes double-awarding impossible,
    e.g. like -> unlike -> like again only pays out once.
  - Points are revoked when the content behind them is deleted, which stops
    "post, delete, repost" farming.
  - Daily caps on small actions (comments, likes received...) stop spam.
* Badges are COMPUTED from real activity on every request, so they can never
  drift out of sync with the database.
"""
from datetime import datetime, timedelta

# action -> (points, human label)
XP_RULES = {
    "daily_login":      (5,  "Daily sign-in"),
    "post_event":       (20, "Published an event"),
    "post_group":       (15, "Started a study group"),
    "post_note":        (15, "Shared a note"),
    "note_attachment":  (5,  "Attached a study file"),
    "post_internship":  (20, "Posted an internship"),
    "comment":          (3,  "Wrote a comment"),
    "like_received":    (2,  "Your post got a like"),
    "rsvp":             (2,  "RSVP'd to an event"),
    "join_group":       (2,  "Joined a study group"),
    "apply_internship": (10, "Applied for an internship"),
    "profile_complete": (25, "Completed your profile"),
    "avatar":           (10, "Added a profile photo"),
}

# Max number of times an action can pay out per calendar day
DAILY_CAPS = {"comment": 10, "like_received": 30, "rsvp": 10, "join_group": 10, "apply_internship": 5}

LEVELS = [
    (0, "Fresher"),
    (100, "Explorer"),
    (250, "Contributor"),
    (500, "Campus Leader"),
    (1000, "Campus Legend"),
]


# ------------------------------------------------------------------
# Ledger
# ------------------------------------------------------------------
def award(conn, user_id, action, ref_key):
    """Give XP once per (user, action, ref_key). Returns points actually awarded (0 if duplicate/capped)."""
    if not user_id or action not in XP_RULES:
        return 0
    points = XP_RULES[action][0]
    now = datetime.now()
    cap = DAILY_CAPS.get(action)
    if cap:
        used = conn.execute(
            "SELECT COUNT(*) c FROM xp_events WHERE user_id=? AND action=? AND created_at>=?",
            (user_id, action, now.strftime("%Y-%m-%d")),
        ).fetchone()["c"]
        if used >= cap:
            return 0
    cur = conn.execute(
        "INSERT OR IGNORE INTO xp_events (user_id, action, ref_key, points, created_at) VALUES (?, ?, ?, ?, ?)",
        (user_id, action, ref_key, points, now.isoformat()),
    )
    return points if cur.rowcount else 0


def revoke_item(conn, item_type, item_id):
    """Remove every XP entry tied to a piece of content (the post itself, likes on it, comments on it...)."""
    key = f"{item_type}:{item_id}"
    conn.execute("DELETE FROM xp_events WHERE ref_key=? OR ref_key LIKE ?", (key, key + ":%"))


def revoke_key(conn, ref_key, user_id=None):
    """Take back XP for one action (unlike, un-RSVP, leave group). Scope by user when the key isn't unique to them."""
    if user_id is None:
        conn.execute("DELETE FROM xp_events WHERE ref_key=?", (ref_key,))
    else:
        conn.execute("DELETE FROM xp_events WHERE ref_key=? AND user_id=?", (ref_key, user_id))


def total_xp(conn, user_id, since=None):
    if since:
        row = conn.execute("SELECT COALESCE(SUM(points),0) s FROM xp_events WHERE user_id=? AND created_at>=?",
                           (user_id, since)).fetchone()
    else:
        row = conn.execute("SELECT COALESCE(SUM(points),0) s FROM xp_events WHERE user_id=?", (user_id,)).fetchone()
    return row["s"]


def level_info(xp):
    idx = 0
    for i, (threshold, _) in enumerate(LEVELS):
        if xp >= threshold:
            idx = i
    floor, name = LEVELS[idx]
    nxt = LEVELS[idx + 1] if idx + 1 < len(LEVELS) else None
    if nxt:
        progress = int((xp - floor) * 100 / (nxt[0] - floor))
        return {"xp": xp, "level": idx + 1, "name": name, "next_name": nxt[1], "next_at": nxt[0],
                "to_next": nxt[0] - xp, "progress": progress}
    return {"xp": xp, "level": idx + 1, "name": name, "next_name": None, "next_at": None, "to_next": 0, "progress": 100}


def xp_history(conn, user_id, limit=8):
    rows = conn.execute("SELECT action, points, created_at FROM xp_events WHERE user_id=? ORDER BY id DESC LIMIT ?",
                        (user_id, limit)).fetchall()
    return [{"label": XP_RULES.get(r["action"], (0, r["action"]))[1], "points": r["points"], "created_at": r["created_at"]}
            for r in rows]


def rules_list():
    return [{"action": k, "points": v[0], "label": v[1], "daily_cap": DAILY_CAPS.get(k)} for k, v in XP_RULES.items()]


# ------------------------------------------------------------------
# Badges (computed live)
# ------------------------------------------------------------------
def _count(conn, sql, args):
    return conn.execute(sql, args).fetchone()[0]


def user_stats(conn, uid):
    u = conn.execute("SELECT bio, course, skills, avatar FROM users WHERE id=?", (uid,)).fetchone()
    likes_received = _count(conn, """
        SELECT COUNT(*) FROM likes l WHERE l.user_id != ? AND (
            (l.item_type='event' AND l.item_id IN (SELECT id FROM events WHERE user_id=?)) OR
            (l.item_type='group' AND l.item_id IN (SELECT id FROM groups WHERE user_id=?)) OR
            (l.item_type='note'  AND l.item_id IN (SELECT id FROM notes  WHERE user_id=?)))
    """, (uid, uid, uid, uid))
    return {
        "events": _count(conn, "SELECT COUNT(*) FROM events WHERE user_id=?", (uid,)),
        "groups": _count(conn, "SELECT COUNT(*) FROM groups WHERE user_id=?", (uid,)),
        "notes": _count(conn, "SELECT COUNT(*) FROM notes WHERE user_id=?", (uid,)),
        "internships": _count(conn, "SELECT COUNT(*) FROM internships WHERE user_id=?", (uid,)),
        "memberships": _count(conn, "SELECT COUNT(*) FROM group_members WHERE user_id=?", (uid,)),
        "rsvps": _count(conn, "SELECT COUNT(*) FROM event_rsvps WHERE user_id=?", (uid,)),
        "comments": _count(conn, "SELECT COUNT(*) FROM comments WHERE user_id=?", (uid,)),
        "applications": _count(conn, "SELECT COUNT(*) FROM applications WHERE user_id=?", (uid,)),
        "likes_received": likes_received,
        "profile_complete": int(bool(u and u["bio"] and u["course"] and u["skills"])),
        "avatar": int(bool(u and u["avatar"])),
        "member_number": _count(conn, "SELECT COUNT(*) FROM users WHERE id<=?", (uid,)),
    }


# key, name, description, icon, (stat -> current value), target
BADGES = [
    ("first_post", "First Post", "Publish your first event, study group or note", "🚀",
     lambda s: min(1, s["events"] + s["groups"] + s["notes"]), 1),
    ("event_host", "Event Host", "Publish 3 campus events", "🎤", lambda s: s["events"], 3),
    ("study_buddy", "Study Buddy", "Be a member of 3 study groups", "🤝", lambda s: s["memberships"], 3),
    ("knowledge_sharer", "Knowledge Sharer", "Share 5 notes with other students", "📚", lambda s: s["notes"], 5),
    ("crowd_favourite", "Crowd Favourite", "Receive 10 likes from other students", "❤️", lambda s: s["likes_received"], 10),
    ("conversation_starter", "Conversation Starter", "Write 10 comments", "💬", lambda s: s["comments"], 10),
    ("career_ready", "Career Ready", "Apply for your first internship", "💼", lambda s: s["applications"], 1),
    ("opportunity_maker", "Opportunity Maker", "Post an internship for other students", "🌱", lambda s: s["internships"], 1),
    ("profile_pro", "Profile Pro", "Complete your bio, course and skills, and add a photo", "✨",
     lambda s: s["profile_complete"] + s["avatar"], 2),
    ("early_adopter", "Early Adopter", "One of the first 100 members", "🏅",
     lambda s: 1 if s["member_number"] <= 100 else 0, 1),
]


def user_badges(conn, uid):
    s = user_stats(conn, uid)
    out = []
    for key, name, desc, icon, metric, target in BADGES:
        current = min(metric(s), target)
        out.append({"key": key, "name": name, "description": desc, "icon": icon,
                    "earned": current >= target, "current": current, "target": target})
    return out


# ------------------------------------------------------------------
# Leaderboards
# ------------------------------------------------------------------
def _since(period):
    if period == "week":
        return (datetime.now() - timedelta(days=7)).isoformat()
    if period == "month":
        return (datetime.now() - timedelta(days=30)).isoformat()
    return "0000"


def leaderboard(conn, period="all", university="", limit=20):
    since = _since(period)
    sql = """
        SELECT u.id, u.name, u.university, u.course, u.avatar, COALESCE(SUM(x.points), 0) AS xp
        FROM users u
        LEFT JOIN xp_events x ON x.user_id = u.id AND x.created_at >= ?
        WHERE u.is_banned = 0 AND u.role != 'admin' {uni}
        GROUP BY u.id ORDER BY xp DESC, u.id ASC LIMIT ?
    """.format(uni="AND u.university = ?" if university else "")
    args = [since] + ([university] if university else []) + [limit]
    rows = conn.execute(sql, args).fetchall()
    out = []
    for rank, r in enumerate(rows, start=1):
        d = dict(r)
        d["rank"] = rank
        d["level"] = level_info(total_xp(conn, r["id"]))  # level always uses all-time XP
        out.append(d)
    return out


def rank_of(conn, user_id, period="all"):
    since = _since(period)
    mine = conn.execute("SELECT COALESCE(SUM(points),0) s FROM xp_events WHERE user_id=? AND created_at>=?",
                        (user_id, since)).fetchone()["s"]
    ahead = conn.execute("""
        SELECT COUNT(*) FROM (
            SELECT u.id, COALESCE(SUM(x.points),0) xp FROM users u
            LEFT JOIN xp_events x ON x.user_id=u.id AND x.created_at>=?
            WHERE u.is_banned=0 AND u.role!='admin' GROUP BY u.id
        ) t WHERE t.xp > ? OR (t.xp = ? AND t.id < ?)
    """, (since, mine, mine, user_id)).fetchone()[0]
    return {"rank": ahead + 1, "xp": mine}


def campus_cup(conn, period="all"):
    """University vs university — total XP earned by each campus."""
    since = _since(period)
    rows = conn.execute("""
        SELECT u.university, COUNT(DISTINCT u.id) AS members, COALESCE(SUM(x.points),0) AS xp
        FROM users u LEFT JOIN xp_events x ON x.user_id=u.id AND x.created_at>=?
        WHERE u.is_banned=0 AND u.role!='admin'
        GROUP BY u.university ORDER BY xp DESC, members DESC
    """, (since,)).fetchall()
    return [dict(r) for r in rows]
