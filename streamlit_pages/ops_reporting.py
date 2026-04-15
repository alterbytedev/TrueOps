"""
IT Ops Reporting — Executive dashboard: Service Desk + Change Management.
Period selector (Today / Week / Month / Year), executive summary, SD section, CM section, combined team KPIs.
"""

from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import text

from app_db import get_sql_engine
from app_db.app_settings import get_sla_target_hours
from app_db.user_roles import ROLES_SERVICE_DESK_STAFF

# Period names and date range helpers
PERIOD_OPTIONS = ["Today", "This week", "This month", "This year"]

# Contribution score weights: delivery (do the work) vs engagement vs approvals (review/sign-off)
SCORE_WEIGHT_OUTCOME = 1.0  # SD resolved + CR completed + Docs created (delivery)
SCORE_WEIGHT_SD_ENGAGEMENT = 0.2  # SD comments + SD actions
SCORE_WEIGHT_CR_CREATED = 0.15  # Change requests submitted (authoring)
SCORE_WEIGHT_CR_APPROVALS = (
    0.05  # L1 + L2 approvals (review only; lower so approvers don't outrank doers)
)
VS_AVG_THRESHOLD_PCT = 5  # Within this % of team avg → "At average"

# KPI weights by priority/severity for fair appraisal (higher priority = higher weight)
# Service Desk: low/medium/high/critical
SD_PRIORITY_WEIGHT = {"critical": 4, "high": 3, "medium": 2, "low": 1}
# Change Management: low/medium/high
CR_SEVERITY_WEIGHT = {"high": 3, "medium": 2, "low": 1}

# Service Desk hybrid delivery apportionment (staff only)
# For each ticket completed in period, distribute its priority-weighted points across contributors
# based on period actions/comments, with a closer bonus for the user who set status to resolved/closed.
SD_HYBRID_CLOSER_BONUS = 3.0
SD_HYBRID_ACTION_WEIGHT = 1.0
SD_HYBRID_ACTION_CAP = 10
SD_HYBRID_COMMENT_WEIGHT = 0.5
SD_HYBRID_COMMENT_CAP = 4


def _utc_now():
    return datetime.now(timezone.utc)


def get_period_range(period: str, custom_start=None, custom_end=None):
    """Return (start_utc, end_utc) for the given period. End is end of period (inclusive day)."""
    now = _utc_now()
    if period == "Today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return start, now
    if period == "This week":
        # Last 7 days
        start = (now - timedelta(days=6)).replace(hour=0, minute=0, second=0, microsecond=0)
        return start, now
    if period == "This month":
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return start, now
    if period == "This year":
        start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
        return start, now
    if period == "Custom" and custom_start is not None and custom_end is not None:
        start = datetime.combine(custom_start, datetime.min.time()).replace(tzinfo=timezone.utc)
        end = datetime.combine(custom_end, datetime.max.time()).replace(tzinfo=timezone.utc)
        return start, end
    # Default: this month
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return start, now


def _sd_priority_weight(priority):
    """Weight for one resolved Service Desk ticket by priority (fair KPI)."""
    return SD_PRIORITY_WEIGHT.get((priority or "").lower(), 2)


def _cr_severity_weight(severity):
    """Weight for one Change Management item by severity (fair KPI)."""
    return CR_SEVERITY_WEIGHT.get((severity or "").lower(), 2)


def contribution_score(
    sd_resolved_weighted,
    sd_comments,
    sd_actions,
    cr_created_weighted,
    cr_l1,
    cr_l2,
    cr_completed_weighted,
    docs_created=0,
):
    """Single weighted score for ranking. Delivery uses priority/severity-weighted counts for fair appraisal."""
    delivery = (sd_resolved_weighted + cr_completed_weighted + docs_created) * SCORE_WEIGHT_OUTCOME
    sd_eng = (sd_comments + sd_actions) * SCORE_WEIGHT_SD_ENGAGEMENT
    cr_created_term = cr_created_weighted * SCORE_WEIGHT_CR_CREATED
    cr_approvals_term = (cr_l1 + cr_l2) * SCORE_WEIGHT_CR_APPROVALS
    return delivery + sd_eng + cr_created_term + cr_approvals_term


def format_vs_team_avg(score, team_avg):
    """Return e.g. '+25%', '-10%', 'At avg', or '—' when team_avg is 0."""
    if team_avg is None or team_avg <= 0:
        return "—"
    pct = (score / team_avg - 1) * 100
    if abs(pct) <= VS_AVG_THRESHOLD_PCT:
        return "At avg"
    return f"{pct:+.0f}%"


def rank_display(rank):
    """Display rank with optional medal for top 3."""
    if rank == 1:
        return "🥇 #1"
    if rank == 2:
        return "🥈 #2"
    if rank == 3:
        return "🥉 #3"
    return f"#{rank}"


# ----- Data loading (cached) -----


@st.cache_data(ttl=60)
def load_sd_tickets():
    engine = get_sql_engine()
    q = """
        SELECT t.*, u.username AS assignee_name, r.username AS requester_name
        FROM service_desk_tickets t
        LEFT JOIN "user" u ON t.assignee_id = u.id
        LEFT JOIN "user" r ON t.requester_id = r.id
        ORDER BY t.created_at DESC
    """
    with engine.connect() as conn:
        df = pd.read_sql(text(q), conn)
    for col in ["created_at", "updated_at", "due_at", "resolved_at", "closed_at", "escalated_at"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True)
    return df


@st.cache_data(ttl=60)
def load_sd_comments():
    engine = get_sql_engine()
    q = """
        SELECT ticket_id, user_id, created_at
        FROM service_desk_comments
    """
    with engine.connect() as conn:
        df = pd.read_sql(text(q), conn)
    df["created_at"] = pd.to_datetime(df["created_at"], utc=True)
    return df


@st.cache_data(ttl=60)
def load_sd_activity():
    engine = get_sql_engine()
    q = """
        SELECT id, ticket_id, event_type, performed_by_id, created_at,
               old_assignee_id, new_assignee_id, old_status, new_status
        FROM service_desk_activity_log
    """
    with engine.connect() as conn:
        df = pd.read_sql(text(q), conn)
    df["created_at"] = pd.to_datetime(df["created_at"], utc=True)
    return df


@st.cache_data(ttl=60)
def load_change_requests():
    engine = get_sql_engine()
    q = """
        SELECT id, title, status, severity, created_by, created_at, updated_at,
               approved_by_1, approved_by_2, rejected_by, rejected_at, organization_id
        FROM change_requests
    """
    with engine.connect() as conn:
        df = pd.read_sql(text(q), conn)
    for col in ["created_at", "updated_at", "rejected_at"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True)
    return df


@st.cache_data(ttl=60)
def load_cr_activity():
    engine = get_sql_engine()
    q = """
        SELECT id, change_request_id, event_type, performed_by_id, created_at, old_status, new_status
        FROM change_request_activity
    """
    with engine.connect() as conn:
        df = pd.read_sql(text(q), conn)
    df["created_at"] = pd.to_datetime(df["created_at"], utc=True)
    return df


@st.cache_data(ttl=60)
def load_docs_pages():
    """Documentation pages for docs-created KPI (created_by, created_at in period)."""
    engine = get_sql_engine()
    q = """
        SELECT id, created_by, created_at, updated_at
        FROM documentation_pages
    """
    with engine.connect() as conn:
        df = pd.read_sql(text(q), conn)
    for col in ["created_at", "updated_at"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True)
    return df


@st.cache_data(ttl=60)
def load_staff_users():
    """Active users with service-desk-staff roles."""
    engine = get_sql_engine()
    roles = list(ROLES_SERVICE_DESK_STAFF)
    placeholders = ", ".join([f":r{i}" for i in range(len(roles))])
    q = f"""
        SELECT id, username, role
        FROM "user"
        WHERE is_active = true AND role IN ({placeholders})
        ORDER BY username
    """
    params = {f"r{i}": r for i, r in enumerate(roles)}
    with engine.connect() as conn:
        df = pd.read_sql(text(q), conn, params=params)
    return df


@st.cache_data(ttl=60)
def load_organizations():
    engine = get_sql_engine()
    q = """
        SELECT id, org_id_display, org_type, legal_name, short_name, sla_tier, status
        FROM organizations
    """
    with engine.connect() as conn:
        df = pd.read_sql(text(q), conn)
    return df


# ----- UI -----

st.set_page_config(layout="wide", page_title="IT Ops Reporting")
col_title, col_refresh = st.columns([0.85, 0.15])
with col_title:
    st.title("IT Ops Reporting")
with col_refresh:
    st.write("")
    if st.button("Refresh"):
        st.cache_data.clear()
        st.rerun()

# Period selector
period_options = PERIOD_OPTIONS + ["Custom"]
period = st.sidebar.selectbox("Period", period_options, index=2)
custom_start = custom_end = None
if period == "Custom":
    custom_start = st.sidebar.date_input("From", value=datetime.now().date() - timedelta(days=30))
    custom_end = st.sidebar.date_input("To", value=datetime.now().date())
period_start, period_end = get_period_range(period, custom_start, custom_end)
st.sidebar.caption(f"Range: {period_start.date()} → {period_end.date()}")
st.sidebar.caption("**Period** drives all “in period” / “this period” metrics and tables below.")

# Load base data
sd_tickets = load_sd_tickets()
sd_comments = load_sd_comments()
sd_activity = load_sd_activity()
cr_df = load_change_requests()
cr_activity = load_cr_activity()
docs_df = load_docs_pages()
staff_df = load_staff_users()
org_df = load_organizations()

# SLA for SD: incidents = priority-based hours; service requests = due-date-based (achievement = completed before due_at)
sla_targets = {p: get_sla_target_hours(p) * 3600 for p in ["critical", "high", "medium", "low"]}
SLA_REQUEST_AT_RISK_RATIO = 0.25


def sd_sla_status(row):
    if row.get("type") == "request":
        due = row.get("due_at")
        if pd.isna(due):
            return None  # No SLA
        status = row.get("status", "")
        if status in ("resolved", "closed"):
            completion = row["closed_at"] if pd.notna(row.get("closed_at")) else row["resolved_at"]
            if pd.isna(completion):
                return None
            return "Within SLA" if completion <= due else "Breached"
        # Open request: compare now to due_at
        now = pd.Timestamp.now(tz="UTC")
        if now > due:
            return "Breached"
        created = row.get("created_at")
        if pd.notna(created) and pd.notna(due):
            total_seconds = (due - created).total_seconds()
            remaining = (due - now).total_seconds()
            if total_seconds > 0 and remaining <= SLA_REQUEST_AT_RISK_RATIO * total_seconds:
                return "At Risk"
        return "Within SLA"
    # Incident: priority-based target and elapsed active time
    target = sla_targets.get(row["priority"], 24 * 3600)
    elapsed = row.get("accumulated_active_seconds") or 0
    if elapsed >= target:
        return "Breached"
    if elapsed >= 0.75 * target:
        return "At Risk"
    return "Within SLA"


if not sd_tickets.empty:
    sd_tickets["sla_status"] = sd_tickets.apply(sd_sla_status, axis=1)

# Period-filtered data (used in Section 1 and Section 3)
if not sd_tickets.empty:
    sd_tickets["resolved_at_any"] = sd_tickets["resolved_at"].fillna(sd_tickets["closed_at"])
    resolved_mask = (sd_tickets["resolved_at_any"] >= period_start) & (
        sd_tickets["resolved_at_any"] <= period_end
    )
else:
    resolved_mask = pd.Series(dtype=bool)
comments_in_period = (
    sd_comments[
        (sd_comments["created_at"] >= period_start) & (sd_comments["created_at"] <= period_end)
    ]
    if not sd_comments.empty
    else pd.DataFrame()
)
activity_in_period = (
    sd_activity[
        (sd_activity["created_at"] >= period_start) & (sd_activity["created_at"] <= period_end)
    ]
    if not sd_activity.empty
    else pd.DataFrame()
)
cr_created_in_period = (
    cr_df[(cr_df["created_at"] >= period_start) & (cr_df["created_at"] <= period_end)]
    if not cr_df.empty
    else pd.DataFrame()
)
cr_activity_period = (
    cr_activity[
        (cr_activity["created_at"] >= period_start) & (cr_activity["created_at"] <= period_end)
    ]
    if not cr_activity.empty
    else pd.DataFrame()
)
docs_in_period = (
    docs_df[(docs_df["created_at"] >= period_start) & (docs_df["created_at"] <= period_end)]
    if not docs_df.empty
    else pd.DataFrame()
)

# ----- Service Desk hybrid delivery points (staff only) -----
# For each ticket completed in the selected period, split its priority-weighted points across staff
# based on (period actions + period comments) with a closer bonus for the user who set status to resolved/closed.
sd_points_by_user: dict[int, float] = {}
sd_resolved_tickets_by_user: dict[int, int] = {}
if not staff_df.empty:
    staff_user_ids = {int(x) for x in staff_df["id"].tolist()}
else:
    staff_user_ids = set()

if (
    staff_user_ids
    and not sd_tickets.empty
    and resolved_mask is not None
    and bool(getattr(resolved_mask, "any", lambda: False)())
):
    tickets_completed = sd_tickets[resolved_mask].copy()

    # Pre-group period signals for quick per-ticket lookup
    if not activity_in_period.empty:
        act_period = activity_in_period[activity_in_period["performed_by_id"].notna()].copy()
        act_period["performed_by_id"] = act_period["performed_by_id"].astype(int)
        act_period = act_period[act_period["performed_by_id"].isin(staff_user_ids)]
    else:
        act_period = pd.DataFrame()

    if not comments_in_period.empty:
        com_period = comments_in_period[comments_in_period["user_id"].notna()].copy()
        com_period["user_id"] = com_period["user_id"].astype(int)
        com_period = com_period[com_period["user_id"].isin(staff_user_ids)]
    else:
        com_period = pd.DataFrame()

    # Use full activity log to identify the closer (status change to resolved/closed), not just period events.
    if not sd_activity.empty:
        act_all = sd_activity[sd_activity["performed_by_id"].notna()].copy()
        act_all["performed_by_id"] = act_all["performed_by_id"].astype(int)
        act_all = act_all[act_all["performed_by_id"].isin(staff_user_ids)]
    else:
        act_all = pd.DataFrame()

    for _, t in tickets_completed.iterrows():
        ticket_id = int(t["id"])
        resolved_at_any = t.get("resolved_at_any")
        ticket_points = float(_sd_priority_weight(t.get("priority")))

        # Closer = most recent status_change to resolved/closed (prefer <= resolved_at_any when available)
        closer_id: int | None = None
        if not act_all.empty:
            ev = act_all[act_all["ticket_id"] == ticket_id]
            if not ev.empty:
                ev = ev[
                    (ev["event_type"] == "status_change")
                    & (ev["new_status"].isin(["resolved", "closed"]))
                ]
                if pd.notna(resolved_at_any):
                    ev = ev[ev["created_at"] <= resolved_at_any]
                if not ev.empty:
                    ev = ev.sort_values(["created_at", "id"], ascending=[True, True])
                    closer_id = int(ev.iloc[-1]["performed_by_id"])

        # Period contribution signals (capped)
        action_counts: dict[int, int] = {}
        if not act_period.empty:
            a = act_period[act_period["ticket_id"] == ticket_id]
            if not a.empty:
                vc = a["performed_by_id"].value_counts()
                action_counts = {
                    int(uid): int(min(cnt, SD_HYBRID_ACTION_CAP)) for uid, cnt in vc.items()
                }

        comment_counts: dict[int, int] = {}
        if not com_period.empty:
            c = com_period[com_period["ticket_id"] == ticket_id]
            if not c.empty:
                vc = c["user_id"].value_counts()
                comment_counts = {
                    int(uid): int(min(cnt, SD_HYBRID_COMMENT_CAP)) for uid, cnt in vc.items()
                }

        contributor_ids = set(action_counts.keys()) | set(comment_counts.keys())
        if closer_id is not None:
            contributor_ids.add(closer_id)

        scores: dict[int, float] = {}
        for uid in contributor_ids:
            if uid not in staff_user_ids:
                continue
            s = 0.0
            s += SD_HYBRID_ACTION_WEIGHT * float(action_counts.get(uid, 0))
            s += SD_HYBRID_COMMENT_WEIGHT * float(comment_counts.get(uid, 0))
            if closer_id is not None and uid == closer_id:
                s += SD_HYBRID_CLOSER_BONUS
            if s > 0:
                scores[uid] = s

        total = sum(scores.values())
        if total > 0:
            for uid, s in scores.items():
                sd_points_by_user[uid] = sd_points_by_user.get(uid, 0.0) + (
                    ticket_points * (s / total)
                )
                sd_resolved_tickets_by_user[uid] = sd_resolved_tickets_by_user.get(uid, 0) + 1
        else:
            # Fallback: if there is a staff closer, credit them; else credit staff assignee; else skip.
            if closer_id is not None and closer_id in staff_user_ids:
                sd_points_by_user[closer_id] = sd_points_by_user.get(closer_id, 0.0) + ticket_points
                sd_resolved_tickets_by_user[closer_id] = (
                    sd_resolved_tickets_by_user.get(closer_id, 0) + 1
                )
            else:
                assignee_id = t.get("assignee_id")
                if pd.notna(assignee_id):
                    aid = int(assignee_id)
                    if aid in staff_user_ids:
                        sd_points_by_user[aid] = sd_points_by_user.get(aid, 0.0) + ticket_points
                        sd_resolved_tickets_by_user[aid] = (
                            sd_resolved_tickets_by_user.get(aid, 0) + 1
                        )

# CR id -> severity for weighting completed/created (fair KPI)
cr_severity_map = (
    cr_df.set_index("id")["severity"].to_dict()
    if not cr_df.empty and "severity" in cr_df.columns
    else {}
)

# Build combined per-member metrics once; compute score, rank, vs team avg (for leaderboard + Section 3)
combined_ranked = []
if not staff_df.empty:
    raw_rows = []
    for _, u in staff_df.iterrows():
        uid, username = int(u["id"]), u["username"]
        open_assigned = (
            len(
                sd_tickets[
                    (sd_tickets["assignee_id"] == uid)
                    & (sd_tickets["status"].isin(["open", "in_progress", "pending"]))
                ]
            )
            if not sd_tickets.empty
            else 0
        )
        sd_resolved_weighted = float(sd_points_by_user.get(uid, 0.0))
        sd_res = int(sd_resolved_tickets_by_user.get(uid, 0))
        comments = (
            len(comments_in_period[comments_in_period["user_id"] == uid])
            if not comments_in_period.empty
            else 0
        )
        actions = (
            len(activity_in_period[activity_in_period["performed_by_id"] == uid])
            if not activity_in_period.empty
            else 0
        )
        my_cr_created = (
            cr_created_in_period[cr_created_in_period["created_by"] == uid]
            if not cr_created_in_period.empty
            else pd.DataFrame()
        )
        cr_created = len(my_cr_created)
        cr_created_weighted = (
            my_cr_created["severity"].map(_cr_severity_weight).sum()
            if not my_cr_created.empty and "severity" in my_cr_created.columns
            else (float(cr_created) * _cr_severity_weight("medium"))
        )
        cr_l1 = (
            len(
                cr_activity_period[
                    (cr_activity_period["event_type"] == "approval1")
                    & (cr_activity_period["performed_by_id"] == uid)
                ]
            )
            if not cr_activity_period.empty
            else 0
        )
        cr_l2 = (
            len(
                cr_activity_period[
                    (cr_activity_period["event_type"] == "approval2")
                    & (cr_activity_period["performed_by_id"] == uid)
                ]
            )
            if not cr_activity_period.empty
            else 0
        )
        cr_complete_ev = (
            cr_activity_period[
                (cr_activity_period["event_type"] == "resolved")
                & (cr_activity_period["performed_by_id"] == uid)
            ]
            if not cr_activity_period.empty
            else pd.DataFrame()
        )
        cr_completed = len(cr_complete_ev)
        cr_completed_weighted = (
            sum(
                _cr_severity_weight(cr_severity_map.get(cid, "medium"))
                for cid in cr_complete_ev["change_request_id"]
            )
            if not cr_complete_ev.empty
            else 0.0
        )
        docs_created = (
            len(docs_in_period[docs_in_period["created_by"] == uid])
            if not docs_in_period.empty
            else 0
        )
        total_impact = sd_res + cr_completed + docs_created
        score = contribution_score(
            sd_resolved_weighted,
            comments,
            actions,
            cr_created_weighted,
            cr_l1,
            cr_l2,
            cr_completed_weighted,
            docs_created,
        )
        raw_rows.append(
            {
                "Member": username,
                "SD open": open_assigned,
                "SD closed": sd_res,
                "SD comments": comments,
                "SD actions": actions,
                "CR created": cr_created,
                "CR approved L1": cr_l1,
                "CR approved L2": cr_l2,
                "CR completed": cr_completed,
                "Docs created": docs_created,
                "Total impact": total_impact,
                "_score": score,
                "_sd_resolved_weighted": sd_resolved_weighted,
                "_cr_completed_weighted": cr_completed_weighted,
                "_docs_created": docs_created,
            }
        )
    # Sort by score desc, tie-break: weighted SD resolved, then weighted CR completed, then docs created
    raw_rows.sort(
        key=lambda r: (
            r["_score"],
            r["_sd_resolved_weighted"],
            r["_cr_completed_weighted"],
            r["_docs_created"],
        ),
        reverse=True,
    )
    team_avg = sum(r["_score"] for r in raw_rows) / len(raw_rows) if raw_rows else None
    for rank, r in enumerate(raw_rows, start=1):
        combined_ranked.append(
            {
                "Rank": rank,
                "Rank display": rank_display(rank),
                "Member": r["Member"],
                "Score": round(r["_score"], 1),
                "Vs team avg": format_vs_team_avg(r["_score"], team_avg),
                "SD open": r["SD open"],
                "SD closed": r["SD closed"],
                "SD comments": r["SD comments"],
                "SD actions": r["SD actions"],
                "CR created": r["CR created"],
                "CR approved L1": r["CR approved L1"],
                "CR approved L2": r["CR approved L2"],
                "CR completed": r["CR completed"],
                "Docs created": r["Docs created"],
                "Total impact": r["Total impact"],
            }
        )

# ----- Section 0: Executive summary (combined) -----
st.subheader("Executive summary")
st.caption("Combined Service Desk + Change Management")
with st.expander("How to read this section"):
    st.markdown("""
    **What this shows:** A single view of all operational work across tickets (Service Desk) and change requests (Change Management).
    All “this period” numbers use the **Period** you selected in the sidebar (e.g. This month).

    | Metric | Meaning |
    |--------|--------|
    | **Total open work** | Service Desk: tickets that are open, in progress, or pending. Change Management: requests that are draft or approved at L1/L2 and not rejected. |
    | **Closed this period** | Service Desk: tickets resolved or closed in the selected period. Change Management: change requests marked complete in the period. |
    | **Created this period** | New Service Desk tickets + new change requests created in the period. |
    | **SD open / CM in progress** | Same as above, split: first number = Service Desk open count, second = Change Management in-progress count. |
    """)
# Total open work: SD (open, in_progress, pending) + CM (draft, approved_first_approval, approved_second_approval, excluding rejected)
sd_open = 0
if not sd_tickets.empty:
    sd_open = len(sd_tickets[sd_tickets["status"].isin(["open", "in_progress", "pending"])])

cm_in_progress_statuses = ["open", "approved_first_approval", "approved_second_approval"]
cm_open = 0
if not cr_df.empty:
    cm_open = len(
        cr_df[(cr_df["status"].isin(cm_in_progress_statuses)) & (cr_df["rejected_at"].isna())]
    )

total_open_work = sd_open + cm_open

# Closed / completed this period
sd_resolved_in_period = 0
if not sd_tickets.empty:
    resolved_at = sd_tickets["resolved_at"].fillna(sd_tickets["closed_at"])
    mask = (resolved_at >= period_start) & (resolved_at <= period_end)
    sd_resolved_in_period = mask.sum()

cm_completed_in_period = 0
if not cr_df.empty:
    completed = cr_df[cr_df["status"] == "resolved"]
    if not completed.empty:
        mask = (completed["updated_at"] >= period_start) & (completed["updated_at"] <= period_end)
        cm_completed_in_period = mask.sum()

closed_this_period = sd_resolved_in_period + cm_completed_in_period

# Created this period
sd_created_in_period = 0
if not sd_tickets.empty:
    mask = (sd_tickets["created_at"] >= period_start) & (sd_tickets["created_at"] <= period_end)
    sd_created_in_period = mask.sum()

cm_created_in_period = 0
if not cr_df.empty:
    mask = (cr_df["created_at"] >= period_start) & (cr_df["created_at"] <= period_end)
    cm_created_in_period = mask.sum()

created_this_period = sd_created_in_period + cm_created_in_period

ex1, ex2, ex3, ex4 = st.columns(4)
ex1.metric(
    "Total open work",
    total_open_work,
    help="SD open/active tickets + CM in progress (not rejected)",
)
ex2.metric(
    "Closed this period",
    closed_this_period,
    help="SD resolved/closed + CM completed in selected period",
)
ex3.metric(
    "Created this period", created_this_period, help="SD tickets + CM requests created in period"
)
ex4.metric(
    "SD open / CM in progress",
    f"{sd_open} / {cm_open}",
    help="Service Desk open, Change Management in progress",
)

st.divider()

# ----- Contributor leaderboard (this period) -----
st.subheader("Contributor leaderboard")
st.caption(
    f"Based on period: **{period}** ({period_start.date()} → {period_end.date()}). Ranked by contribution score (resolved/completed work + engagement)."
)
with st.expander("How to read this section"):
    st.markdown("""
    **How the scoring works**

    The **contribution score** uses **priority/severity-weighted** delivery for fair KPI appraisal (higher priority work counts more):

    - **Delivery (weight 1.0):**
      - **Service Desk**: for each ticket **resolved/closed in the selected period**, its priority weight (low=1, medium=2, high=3, critical=4) is **split among staff** who contributed **in the period**:
        - **Closer bonus:** the staff user who performed the status change to `resolved`/`closed` gets a **+3.0** score bonus.
        - **Actions:** +1.0 per action from the activity log (cap **10** per ticket per user).
        - **Comments:** +0.5 per comment (cap **4** per ticket per user).
        - Ticket points are apportioned proportional to each user’s (bonus+actions+comments) score on that ticket.
      - **Change requests** completed × severity weight (low=1, medium=2, high=3)
      - **Documentation pages created** (count × 1)
    - **SD engagement (weight 0.2):** Comments on tickets + actions (assignments, status changes) on Service Desk.
    - **CR created (weight 0.15):** Change requests submitted × severity weight (low=1, medium=2, high=3).
    - **CR approvals (weight 0.05):** L1 + L2 approvals. Kept lower so that reviewers don't outrank doers.

    Formula: *Score = (SD closed weighted + CR completed weighted + Docs created) × 1.0 + (SD comments + SD actions) × 0.2 + CR created weighted × 0.15 + (L1 + L2) × 0.05*

    Rank is by this score (highest = #1). Tie-break: weighted SD resolved, then weighted CR completed, then Docs created.

    **Vs team avg** shows how each member compares to the team average: "+20%" = 20% above average, "-10%" = below average, "At avg" = within 5% of average.
    """)
if not combined_ranked:
    st.caption("No staff users — leaderboard will appear when staff exist.")
else:
    team_avg_score = sum(r["Score"] for r in combined_ranked) / len(combined_ranked)
    st.caption(f"Team average score: **{team_avg_score:.1f}**")
    top_n = combined_ranked[:5]
    # Top 3 as metric-style cards
    if len(top_n) >= 3:
        lb1, lb2, lb3 = st.columns(3)
        for col, r in zip([lb1, lb2, lb3], top_n[:3], strict=False):
            with col:
                st.metric("Rank", r["Rank display"], r["Vs team avg"])
                st.write(f"**{r['Member']}**")
                st.caption(f"Score: {r['Score']}")
    else:
        for r in top_n:
            st.write(
                f"{r['Rank display']} **{r['Member']}** — Score: {r['Score']} ({r['Vs team avg']})"
            )
    # Ranks 4–5 (or 4 only) as small table if present
    if len(top_n) > 3:
        rest = top_n[3:]
        rest_df = pd.DataFrame(
            [
                {
                    "Rank": r["Rank display"],
                    "Member": r["Member"],
                    "Score": r["Score"],
                    "Vs team avg": r["Vs team avg"],
                }
                for r in rest
            ]
        )
        st.dataframe(rest_df, use_container_width=True, hide_index=True)
    st.caption("Full table with all metrics is in **Combined team view** below.")

# ----- Section 3: Combined team KPI table -----
st.subheader("Performance Table")
st.caption("Service Desk + Change Management + Docs per staff member. Sorted by contribution rank.")
with st.expander("How to read this section"):
    st.markdown("""
    **What this shows:** One table per staff member combining Service Desk, Change Management, and Documentation activity for the selected period. **Rank** is by contribution score (same as the leaderboard). **Score** and **Vs team avg** let you compare members.

    **How the scoring works:** Delivery uses **priority/severity weights** for fair KPI: SD resolved × priority (low=1, medium=2, high=3, critical=4), CR completed/created × severity (low=1, medium=2, high=3). Score = (SD weighted + CR completed weighted + Docs created) × 1.0 + (SD comments + SD actions) × 0.2 + CR created weighted × 0.15 + (L1 + L2) × 0.05. Tie-break: weighted SD resolved, then weighted CR completed, then Docs created.

    **Columns (all for the selected period unless noted):**
    - **Rank** — Contribution rank (#1 = top contributor).
    - **Member** — Username.
    - **Score** — Weighted contribution score (see formula above).
    - **Vs team avg** — Comparison to team average (e.g. +20%, At avg).
    - **SD open** — Service Desk tickets currently assigned (current snapshot).
    - **SD closed** / **SD comments** / **SD actions** — Service Desk activity in the period.
    - **CR created** / **CR approved L1** / **CR approved L2** / **CR completed** — Change Management activity in the period.
    - **Docs created** — Documentation pages created in the period.
    - **Total impact** — SD closed + CR completed + Docs created in the period.
    """)
if not combined_ranked:
    st.caption("No staff users.")
else:
    combined_df = pd.DataFrame(combined_ranked)
    display_cols = [
        "Rank display",
        "Member",
        "Score",
        "Vs team avg",
        "SD open",
        "SD closed",
        "SD comments",
        "SD actions",
        "CR created",
        "CR approved L1",
        "CR approved L2",
        "CR completed",
        "Docs created",
        "Total impact",
    ]
    combined_display = combined_df[display_cols].rename(columns={"Rank display": "Rank"})
    st.dataframe(combined_display, use_container_width=True, hide_index=True)
    buf2 = io.StringIO()
    combined_display.to_csv(buf2, index=False)
    st.download_button(
        "Download combined KPIs (CSV)",
        buf2.getvalue(),
        file_name="combined_kpis.csv",
        mime="text/csv",
        key="dl_combined",
    )

st.divider()

# ----- Section 1: Service Desk -----
st.subheader("Service Desk")
with st.expander("How to read this section"):
    st.markdown("""
    **What this shows:** Service Desk (incidents and requests) only. Use this to see ticket volume, SLA health, and per-person workload.

    **Summary metrics:**
    - **Open / active** — Tickets with status Open, In progress, or Pending (not yet resolved/closed).
    - **Unassigned** — Open/active tickets with no assignee.
    - **SLA breached** — Tickets where the active work time exceeded the target for their priority (critical/high/medium/low).
    - **SLA at risk** — Tickets at or above 75% of their SLA target (not yet breached).
    - **Closed ticket in period** — Tickets resolved or closed within the selected period.

    **Team KPI table (all columns are for the selected period unless noted):**
    - **Open (assigned)** — Number of open/active tickets currently assigned to this person (current snapshot, not period).
    - **Closed ticket (period)** — Count of completed tickets in the period where they received **any apportioned delivery credit** (staff only).
      **Ranking** uses **priority-weighted delivery points** apportioned per ticket using the hybrid method (closer bonus + capped actions + capped comments within the selected period).
    - **Comments (period)** — Count of comments they posted on any ticket in the period (engagement).
    - **Actions (period)** — Count of actions they performed: assigning tickets or changing ticket status (from the activity log).
    - **Assignments received** — How many tickets were assigned to them in the period.
    - **Avg res (hrs)** — Average time (hours) from ticket creation to resolution for tickets they resolved in the period.
    - **SLA %** — Among tickets they resolved in the period, the percentage that were closed within SLA (Within SLA = 100%; breached/at risk reduce this).
    """)
if sd_tickets.empty:
    st.info("No Service Desk ticket data yet.")
else:
    # Operational summary
    open_active = len(sd_tickets[sd_tickets["status"].isin(["open", "in_progress", "pending"])])
    unassigned = len(sd_tickets[sd_tickets["assignee_id"].isna()])
    # SLA metrics: count all tickets (any status) with SLA breach/at-risk
    breached = (
        len(sd_tickets[sd_tickets["sla_status"] == "Breached"])
        if "sla_status" in sd_tickets.columns
        else 0
    )
    at_risk = (
        len(sd_tickets[sd_tickets["sla_status"] == "At Risk"])
        if "sla_status" in sd_tickets.columns
        else 0
    )
    resolved_at_col = sd_tickets["resolved_at"].fillna(sd_tickets["closed_at"])
    resolved_in_period = ((resolved_at_col >= period_start) & (resolved_at_col <= period_end)).sum()

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric(
        "Open / active", open_active, help="Tickets with status open, in progress, or pending"
    )
    c2.metric("Unassigned", unassigned, help="Open/active tickets with no assignee")
    c3.metric("SLA breached", breached, help="Tickets that exceeded SLA target for their priority")
    c4.metric("SLA at risk", at_risk, help="Tickets at or above 75% of SLA target")
    c5.metric(
        "Closed ticket in period",
        resolved_in_period,
        help="Tickets resolved or closed in the selected period",
    )

    # Team KPI table (staff only)
    rows = []
    for _, u in staff_df.iterrows():
        uid, username = int(u["id"]), u["username"]
        open_assigned = len(
            sd_tickets[
                (sd_tickets["assignee_id"] == uid)
                & (sd_tickets["status"].isin(["open", "in_progress", "pending"]))
            ]
        )
        resolved = len(sd_tickets[(sd_tickets["assignee_id"] == uid) & resolved_mask])
        comments = (
            len(comments_in_period[comments_in_period["user_id"] == uid])
            if not comments_in_period.empty
            else 0
        )
        actions = (
            len(activity_in_period[activity_in_period["performed_by_id"] == uid])
            if not activity_in_period.empty
            else 0
        )
        assignments_received = (
            len(
                activity_in_period[
                    (activity_in_period["event_type"] == "assignment")
                    & (activity_in_period["new_assignee_id"] == uid)
                ]
            )
            if not activity_in_period.empty
            else 0
        )

        # Avg resolution time (tickets they resolved in period)
        my_resolved = sd_tickets[(sd_tickets["assignee_id"] == uid) & resolved_mask]
        if not my_resolved.empty and my_resolved["resolved_at_any"].notna().any():
            secs = (my_resolved["resolved_at_any"] - my_resolved["created_at"]).dt.total_seconds()
            avg_hrs = secs.mean() / 3600
        else:
            avg_hrs = None
        # SLA % (resolved in period that were within SLA)
        if not my_resolved.empty and "sla_status" in my_resolved.columns:
            within = (my_resolved["sla_status"] == "Within SLA").sum()
            sla_pct = round(100 * within / len(my_resolved), 1) if len(my_resolved) else None
        else:
            sla_pct = None

        resolved_weighted = (
            my_resolved["priority"].map(_sd_priority_weight).sum() if not my_resolved.empty else 0.0
        )
        sd_score = resolved_weighted + SCORE_WEIGHT_SD_ENGAGEMENT * (comments + actions)
        rows.append(
            {
                "Member": username,
                "Open (assigned)": open_assigned,
                "Closed ticket (period)": resolved,
                "Comments (period)": comments,
                "Actions (period)": actions,
                "Assignments received": assignments_received,
                "Avg res (hrs)": f"{avg_hrs:.1f}" if avg_hrs is not None else "—",
                "SLA %": f"{sla_pct}%" if sla_pct is not None else "—",
                "_sd_score": sd_score,
            }
        )

    if rows:
        rows.sort(key=lambda r: r["_sd_score"], reverse=True)
        team_avg_sd = sum(r["_sd_score"] for r in rows) / len(rows)
        sd_kpi_rows = []
        for rank, r in enumerate(rows, start=1):
            sd_kpi_rows.append(
                {
                    "Rank": rank_display(rank),
                    "Member": r["Member"],
                    "Open (assigned)": r["Open (assigned)"],
                    "Closed ticket (period)": r["Closed ticket (period)"],
                    "Comments (period)": r["Comments (period)"],
                    "Actions (period)": r["Actions (period)"],
                    "Assignments received": r["Assignments received"],
                    "Avg res (hrs)": r["Avg res (hrs)"],
                    "SLA %": r["SLA %"],
                    "Vs avg": format_vs_team_avg(r["_sd_score"], team_avg_sd),
                }
            )
        sd_kpi = pd.DataFrame(sd_kpi_rows)
        st.caption(
            "Staff = users with operator/editor/approver/admin roles. All “(period)” columns use the selected period in the sidebar. Sorted by contribution (Resolved + engagement)."
        )
        st.dataframe(sd_kpi, use_container_width=True, hide_index=True)
        # CSV export
        buf = io.StringIO()
        sd_kpi.to_csv(buf, index=False)
        st.download_button(
            "Download Service Desk KPIs (CSV)",
            buf.getvalue(),
            file_name="sd_kpis.csv",
            mime="text/csv",
        )
    else:
        st.caption("No staff users found for Service Desk KPIs.")

    # Charts
    st.write("**Closed ticket in period by assignee**")
    assignee_resolved = sd_tickets[resolved_mask].copy()
    assignee_resolved["assignee_name"] = assignee_resolved["assignee_name"].fillna("Unassigned")
    workload = (
        assignee_resolved.groupby("assignee_name")
        .size()
        .reset_index(name="count")
        .sort_values("count", ascending=False)
    )
    if not workload.empty:
        fig1 = px.bar(
            workload,
            y="assignee_name",
            x="count",
            orientation="h",
            labels={"count": "Closed ticket", "assignee_name": "Assignee"},
        )
        fig1.update_layout(height=350, yaxis={"categoryorder": "total ascending"})
        st.plotly_chart(fig1, use_container_width=True)
    else:
        st.caption("No resolutions in this period.")

    st.write("**Activity in period (comments + actions by user)**")
    if not comments_in_period.empty or not activity_in_period.empty:
        comment_counts = (
            comments_in_period.groupby("user_id").size()
            if not comments_in_period.empty
            else pd.Series(dtype=int)
        )
        action_counts = (
            activity_in_period.groupby("performed_by_id").size()
            if not activity_in_period.empty
            else pd.Series(dtype=int)
        )
        all_ids = set(comment_counts.index) | set(action_counts.index)
        activity_rows = []
        id_to_name = (
            dict(zip(staff_df["id"], staff_df["username"], strict=False))
            if not staff_df.empty
            else {}
        )
        for uid in all_ids:
            name = id_to_name.get(uid, f"User {uid}")
            activity_rows.append(
                {
                    "User": name,
                    "Comments": int(comment_counts.get(uid, 0)),
                    "Actions": int(action_counts.get(uid, 0)),
                    "Total": int(comment_counts.get(uid, 0)) + int(action_counts.get(uid, 0)),
                }
            )
        act_df = pd.DataFrame(activity_rows).sort_values("Total", ascending=False)
        if not act_df.empty:
            fig2 = px.bar(
                act_df, x="User", y="Total", color="Total", labels={"Total": "Comments + Actions"}
            )
            fig2.update_layout(height=350)
            st.plotly_chart(fig2, use_container_width=True)
    else:
        st.caption("No comments or actions in this period.")

st.divider()

# ----- Section 2: Change Management -----
st.subheader("Change Management")
with st.expander("How to read this section"):
    st.markdown("""
    **What this shows:** Change requests (CRs) through their lifecycle: draft → L1 approval → L2 approval → complete, or rejected.

    **Summary metrics:**
    - **In progress** — CRs in Draft, L1 Approved, or L2 Approved and not rejected.
    - **Rejected (total)** — All CRs that have been rejected (rejected_at set), ever.
    - **Rejected (period)** — CRs rejected within the selected period.
    - **Completed (total)** — All CRs with status Complete, ever.
    - **Completed (period)** — CRs marked complete within the selected period.
    - **Created (period)** — New change requests created in the selected period.

    **Per person table (all counts in the selected period):**
    - **Created** — Change requests they submitted (as creator). **Ranking** uses severity-weighted count (low=1, medium=2, high=3) for fair appraisal.
    - **Approved L1** — Approvals they performed at stage 1 (draft → L1 approved).
    - **Approved L2** — Approvals they performed at stage 2 (L1 → L2 approved).
    - **Completed** — Change requests they marked as complete (after L2 approval). **Ranking** uses severity-weighted count (low=1, medium=2, high=3).
    - **Rejected** — Rejections they performed (at either stage).
    """)
if cr_df.empty:
    st.info("No Change Management data yet.")
else:
    in_progress = len(
        cr_df[(cr_df["status"].isin(cm_in_progress_statuses)) & (cr_df["rejected_at"].isna())]
    )
    rejected_total = cr_df["rejected_at"].notna().sum()
    completed_total = (cr_df["status"] == "resolved").sum()
    rejected_in_period = (cr_df["rejected_at"] >= period_start) & (
        cr_df["rejected_at"] <= period_end
    )
    rejected_in_period = rejected_in_period.sum()
    completed = cr_df[cr_df["status"] == "resolved"]
    completed_in_period = 0
    if not completed.empty:
        completed_in_period = (
            (completed["updated_at"] >= period_start) & (completed["updated_at"] <= period_end)
        ).sum()
    created_in_period = (
        (cr_df["created_at"] >= period_start) & (cr_df["created_at"] <= period_end)
    ).sum()

    cm1, cm2, cm3, cm4, cm5 = st.columns(5)
    cm1.metric("In progress", in_progress, help="Draft + L1/L2 approved, not rejected")
    cm2.metric("Rejected (total)", rejected_total)
    cm3.metric("Rejected (period)", rejected_in_period)
    cm4.metric("Completed (total)", completed_total)
    cm5.metric("Completed (period)", completed_in_period)
    cm_created_col = st.columns(1)[0]
    cm_created_col.metric(
        "Created (period)",
        created_in_period,
        help="New change requests created in the selected period",
    )

    # Charts (side-by-side)
    col_status, col_severity, col_creator = st.columns(3)

    with col_status:
        st.write("**Change requests by status**")
        cr_display = cr_df.copy()
        cr_display["status_display"] = cr_df["status"].replace(
            {
                "open": "Open",
                "approved_first_approval": "L1 Approved",
                "approved_second_approval": "L2 Approved",
                "resolved": "Resolved",
                "closed": "Closed",
            }
        )
        cr_display.loc[cr_df["rejected_at"].notna(), "status_display"] = "Rejected"
        status_counts = cr_display["status_display"].value_counts().reset_index()
        status_counts.columns = ["status", "count"]
        if not status_counts.empty:
            fig_cr = px.pie(status_counts, values="count", names="status", hole=0.4)
            fig_cr.update_layout(height=320)
            st.plotly_chart(fig_cr, use_container_width=True)
        else:
            st.caption("No status data.")

    with col_severity:
        st.write("**Change Request by severity**")
        if "severity" in cr_df.columns and not cr_df.empty:
            severity_counts = cr_df["severity"].fillna("Unknown").value_counts().reset_index()
            severity_counts.columns = ["severity", "count"]
            if not severity_counts.empty:
                fig_sev = px.pie(severity_counts, values="count", names="severity", hole=0.4)
                fig_sev.update_layout(height=320)
                st.plotly_chart(fig_sev, use_container_width=True)
            else:
                st.caption("No severity data.")
        else:
            st.caption("No severity column/data.")

    with col_creator:
        st.write("**Change request count by creator**")
        st.caption("Created in selected period.")
        if not cr_created_in_period.empty and "created_by" in cr_created_in_period.columns:
            id_to_name = (
                dict(zip(staff_df["id"], staff_df["username"], strict=False))
                if not staff_df.empty
                else {}
            )
            creator_counts = (
                cr_created_in_period["created_by"].dropna().astype(int).value_counts().reset_index()
            )
            creator_counts.columns = ["created_by", "count"]
            creator_counts["creator"] = creator_counts["created_by"].map(
                lambda uid: id_to_name.get(uid, f"User {uid}")
            )
            creator_counts = creator_counts.sort_values("count", ascending=False)

            top_k = 10
            if len(creator_counts) > top_k:
                top_df = creator_counts.head(top_k).copy()
                others_count = int(creator_counts.iloc[top_k:]["count"].sum())
                top_df = pd.concat(
                    [
                        top_df,
                        pd.DataFrame(
                            [{"created_by": -1, "count": others_count, "creator": "Others"}]
                        ),
                    ],
                    ignore_index=True,
                )
            else:
                top_df = creator_counts

            if not top_df.empty:
                fig_creator = px.bar(
                    top_df,
                    x="count",
                    y="creator",
                    orientation="h",
                    labels={"count": "Count", "creator": "Creator"},
                )
                fig_creator.update_layout(height=320)
                st.plotly_chart(fig_creator, use_container_width=True)
            else:
                st.caption("No creator data.")
        else:
            st.caption("No change requests created in this period.")

    # Trend: created / resolved / close per day in period
    st.write("**Created vs resolved vs close in period (by day)**")
    cr_period = cr_df[
        (cr_df["created_at"] >= period_start) & (cr_df["created_at"] <= period_end)
    ].copy()
    cr_period["created_date"] = cr_period["created_at"].dt.date
    created_daily = cr_period.groupby("created_date").size().reset_index(name="created")
    created_daily = created_daily.rename(columns={"created_date": "date"})

    resolved_cr = cr_df[cr_df["status"] == "resolved"]
    if not resolved_cr.empty:
        resolved_cr = resolved_cr[
            (resolved_cr["updated_at"] >= period_start) & (resolved_cr["updated_at"] <= period_end)
        ].copy()
        resolved_cr["resolved_date"] = resolved_cr["updated_at"].dt.date
        resolved_daily = resolved_cr.groupby("resolved_date").size().reset_index(name="resolved")
        resolved_daily = resolved_daily.rename(columns={"resolved_date": "date"})
    else:
        resolved_daily = pd.DataFrame(columns=["date", "resolved"])

    closed_cr = cr_df[cr_df["status"] == "closed"]
    if not closed_cr.empty:
        closed_cr = closed_cr[
            (closed_cr["updated_at"] >= period_start) & (closed_cr["updated_at"] <= period_end)
        ].copy()
        closed_cr["closed_date"] = closed_cr["updated_at"].dt.date
        closed_daily = closed_cr.groupby("closed_date").size().reset_index(name="close")
        closed_daily = closed_daily.rename(columns={"closed_date": "date"})
    else:
        closed_daily = pd.DataFrame(columns=["date", "close"])

    trend_cr = (
        created_daily.merge(resolved_daily, on="date", how="outer")
        .merge(closed_daily, on="date", how="outer")
        .fillna(0)
        .sort_values("date")
    )
    trend_cr["date"] = pd.to_datetime(trend_cr["date"])
    if not trend_cr.empty:
        fig_trend = px.line(
            trend_cr,
            x="date",
            y=["created", "resolved", "close"],
            markers=True,
            labels={"value": "Count", "date": "Date"},
        )
        fig_trend.update_layout(height=320)
        st.plotly_chart(fig_trend, use_container_width=True)
    else:
        st.caption("No created/resolved/close in this period.")

    # Per-person CM table: created, approved L1, L2, completed (from activity)
    st.write("**Per person (period)**")
    st.caption(
        "All counts are for the selected period. Staff = operator/editor/approver/admin roles."
    )
    cr_per_user = []
    for _, u in staff_df.iterrows():
        uid, username = int(u["id"]), u["username"]
        created = (
            len(cr_created_in_period[cr_created_in_period["created_by"] == uid])
            if not cr_created_in_period.empty
            else 0
        )
        # L1/L2 in period from activity log
        approved_l1 = (
            len(
                cr_activity_period[
                    (cr_activity_period["event_type"] == "approval1")
                    & (cr_activity_period["performed_by_id"] == uid)
                ]
            )
            if not cr_activity_period.empty
            else 0
        )
        approved_l2 = (
            len(
                cr_activity_period[
                    (cr_activity_period["event_type"] == "approval2")
                    & (cr_activity_period["performed_by_id"] == uid)
                ]
            )
            if not cr_activity_period.empty
            else 0
        )
        complete_events = (
            cr_activity_period[
                (cr_activity_period["event_type"] == "resolved")
                & (cr_activity_period["performed_by_id"] == uid)
            ]
            if not cr_activity_period.empty
            else pd.DataFrame()
        )
        completed_count = len(complete_events)
        completed_weighted = (
            sum(
                _cr_severity_weight(cr_severity_map.get(cid, "medium"))
                for cid in complete_events["change_request_id"]
            )
            if not complete_events.empty
            else 0.0
        )
        my_created_cr = (
            cr_created_in_period[cr_created_in_period["created_by"] == uid]
            if not cr_created_in_period.empty
            else pd.DataFrame()
        )
        created_weighted = (
            my_created_cr["severity"].map(_cr_severity_weight).sum()
            if not my_created_cr.empty and "severity" in my_created_cr.columns
            else (float(created) * _cr_severity_weight("medium"))
        )
        reject_events = (
            cr_activity_period[
                (cr_activity_period["event_type"] == "rejection")
                & (cr_activity_period["performed_by_id"] == uid)
            ]
            if not cr_activity_period.empty
            else pd.DataFrame()
        )
        rejected_count = len(reject_events)
        cm_score = created_weighted + completed_weighted + 0.5 * (approved_l1 + approved_l2)
        cr_per_user.append(
            {
                "Member": username,
                "Created": created,
                "Approved L1": approved_l1,
                "Approved L2": approved_l2,
                "Completed": completed_count,
                "Rejected": rejected_count,
                "_cm_score": cm_score,
            }
        )
    if cr_per_user:
        cr_per_user.sort(key=lambda r: r["_cm_score"], reverse=True)
        team_avg_cm = sum(r["_cm_score"] for r in cr_per_user) / len(cr_per_user)
        cr_kpi_rows = []
        for rank, r in enumerate(cr_per_user, start=1):
            cr_kpi_rows.append(
                {
                    "Rank": rank_display(rank),
                    "Member": r["Member"],
                    "Created": r["Created"],
                    "Approved L1": r["Approved L1"],
                    "Approved L2": r["Approved L2"],
                    "Completed": r["Completed"],
                    "Rejected": r["Rejected"],
                    "Vs avg": format_vs_team_avg(r["_cm_score"], team_avg_cm),
                }
            )
        cr_user_df = pd.DataFrame(cr_kpi_rows)
        st.dataframe(cr_user_df, use_container_width=True, hide_index=True)
    else:
        st.caption("No staff users for Change Management KPIs.")

st.divider()



# ----- Section 4: Organizations -----
st.subheader("Organizations")
with st.expander("How to read this section"):
    st.markdown("""
    **What this shows:** A breakdown of Service Desk tickets and Change Requests by Organization.

    **Metrics per Organization (in period):**
    - **Open tickets**: Active tickets (open, in progress, pending).
    - **Closed tickets**: Tickets resolved or closed in the selected period.
    - **Open changes**: Change requests in progress.
    - **Completed changes**: Change requests marked complete in the selected period.
    """)

if org_df.empty:
    st.info("No Organizations data yet.")
else:
    active_orgs = len(org_df[org_df["status"] == "active"])
    st.metric("Active organizations", active_orgs)

    org_stats = []
    for _, org in org_df.iterrows():
        oid = org["id"]

        # SD tickets
        if not sd_tickets.empty and "organization_id" in sd_tickets.columns:
            org_sd = sd_tickets[sd_tickets["organization_id"] == oid]
            sd_open_org = len(org_sd[org_sd["status"].isin(["open", "in_progress", "pending"])])
            sd_resolved_org = len(org_sd[resolved_mask]) if not resolved_mask.empty else 0
        else:
            sd_open_org = 0
            sd_resolved_org = 0

        # CR tickets
        if not cr_df.empty and "organization_id" in cr_df.columns:
            org_cr = cr_df[cr_df["organization_id"] == oid]
            cm_open_org = len(
                org_cr[
                    (org_cr["status"].isin(cm_in_progress_statuses))
                    & (org_cr["rejected_at"].isna())
                ]
            )

            cm_completed_org = 0
            cr_completed = org_cr[org_cr["status"] == "resolved"]
            if not cr_completed.empty:
                comp_mask = (cr_completed["updated_at"] >= period_start) & (
                    cr_completed["updated_at"] <= period_end
                )
                cm_completed_org = comp_mask.sum()
        else:
            cm_open_org = 0
            cm_completed_org = 0

        total_activity = sd_open_org + sd_resolved_org + cm_open_org + cm_completed_org

        org_stats.append(
            {
                "Organization": org["legal_name"],
                "Display ID": org["org_id_display"],
                "Type": str(org["org_type"]).title() if pd.notna(org["org_type"]) else "—",
                "SLA Tier": org["sla_tier"],
                "Status": str(org["status"]).title() if pd.notna(org["status"]) else "—",
                "Open Tickets": sd_open_org,
                "Closed Tickets (period)": sd_resolved_org,
                "Open Changes": cm_open_org,
                "Completed Changes (period)": cm_completed_org,
                "_total_activity": total_activity,
            }
        )

    org_stats_df = pd.DataFrame(org_stats)
    org_stats_df = org_stats_df.sort_values(
        by=["Status", "_total_activity", "Organization"], ascending=[True, False, True]
    ).drop(columns=["_total_activity"])

    st.dataframe(org_stats_df, use_container_width=True, hide_index=True)

    buf3 = io.StringIO()
    org_stats_df.to_csv(buf3, index=False)
    st.download_button(
        "Download Organization KPIs (CSV)",
        buf3.getvalue(),
        file_name="organization_kpis.csv",
        mime="text/csv",
        key="dl_organizations",
    )
