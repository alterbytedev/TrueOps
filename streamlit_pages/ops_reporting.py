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
            df[col] = pd.to_datetime(df[col])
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
    df["created_at"] = pd.to_datetime(df["created_at"])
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
    df["created_at"] = pd.to_datetime(df["created_at"])
    return df


@st.cache_data(ttl=60)
def load_change_requests():
    engine = get_sql_engine()
    q = """
        SELECT id, title, status, created_by, created_at, updated_at,
               approved_by_1, approved_by_2, rejected_by, rejected_at
        FROM change_requests
    """
    with engine.connect() as conn:
        df = pd.read_sql(text(q), conn)
    for col in ["created_at", "updated_at", "rejected_at"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col])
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
    df["created_at"] = pd.to_datetime(df["created_at"])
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
staff_df = load_staff_users()

# SLA for SD
sla_targets = {p: get_sla_target_hours(p) * 3600 for p in ["critical", "high", "medium", "low"]}


def sd_sla_status(row):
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
    resolved_mask = (sd_tickets["resolved_at_any"] >= period_start) & (sd_tickets["resolved_at_any"] <= period_end)
else:
    resolved_mask = pd.Series(dtype=bool)
comments_in_period = (
    sd_comments[(sd_comments["created_at"] >= period_start) & (sd_comments["created_at"] <= period_end)]
    if not sd_comments.empty else pd.DataFrame()
)
activity_in_period = (
    sd_activity[(sd_activity["created_at"] >= period_start) & (sd_activity["created_at"] <= period_end)]
    if not sd_activity.empty else pd.DataFrame()
)
cr_created_in_period = (
    cr_df[(cr_df["created_at"] >= period_start) & (cr_df["created_at"] <= period_end)]
    if not cr_df.empty else pd.DataFrame()
)
cr_activity_period = (
    cr_activity[(cr_activity["created_at"] >= period_start) & (cr_activity["created_at"] <= period_end)]
    if not cr_activity.empty else pd.DataFrame()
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

cm_in_progress_statuses = ["draft", "approved_first_approval", "approved_second_approval"]
cm_open = 0
if not cr_df.empty:
    cm_open = len(cr_df[(cr_df["status"].isin(cm_in_progress_statuses)) & (cr_df["rejected_at"].isna())])

total_open_work = sd_open + cm_open

# Closed / completed this period
sd_resolved_in_period = 0
if not sd_tickets.empty:
    resolved_at = sd_tickets["resolved_at"].fillna(sd_tickets["closed_at"])
    mask = (resolved_at >= period_start) & (resolved_at <= period_end)
    sd_resolved_in_period = mask.sum()

cm_completed_in_period = 0
if not cr_df.empty:
    completed = cr_df[cr_df["status"] == "complete"]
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
ex1.metric("Total open work", total_open_work, help="SD open/active tickets + CM in progress (not rejected)")
ex2.metric("Closed this period", closed_this_period, help="SD resolved/closed + CM completed in selected period")
ex3.metric("Created this period", created_this_period, help="SD tickets + CM requests created in period")
ex4.metric("SD open / CM in progress", f"{sd_open} / {cm_open}", help="Service Desk open, Change Management in progress")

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
    - **Resolved in period** — Tickets resolved or closed within the selected period.

    **Team KPI table (all columns are for the selected period unless noted):**
    - **Open (assigned)** — Number of open/active tickets currently assigned to this person (current snapshot, not period).
    - **Resolved (period)** — Tickets they resolved or closed in the period (as assignee).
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
    breached = len(sd_tickets[sd_tickets["sla_status"] == "Breached"]) if "sla_status" in sd_tickets.columns else 0
    at_risk = len(sd_tickets[sd_tickets["sla_status"] == "At Risk"]) if "sla_status" in sd_tickets.columns else 0
    resolved_at_col = sd_tickets["resolved_at"].fillna(sd_tickets["closed_at"])
    resolved_in_period = ((resolved_at_col >= period_start) & (resolved_at_col <= period_end)).sum()

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Open / active", open_active, help="Tickets with status open, in progress, or pending")
    c2.metric("Unassigned", unassigned, help="Open/active tickets with no assignee")
    c3.metric("SLA breached", breached, help="Tickets that exceeded SLA target for their priority")
    c4.metric("SLA at risk", at_risk, help="Tickets at or above 75% of SLA target")
    c5.metric("Resolved in period", resolved_in_period, help="Tickets resolved or closed in the selected period")

    # Team KPI table (staff only)
    rows = []
    for _, u in staff_df.iterrows():
        uid, username = int(u["id"]), u["username"]
        open_assigned = len(sd_tickets[(sd_tickets["assignee_id"] == uid) & (sd_tickets["status"].isin(["open", "in_progress", "pending"]))])
        resolved = len(sd_tickets[(sd_tickets["assignee_id"] == uid) & resolved_mask])
        comments = len(comments_in_period[comments_in_period["user_id"] == uid]) if not comments_in_period.empty else 0
        actions = len(activity_in_period[activity_in_period["performed_by_id"] == uid]) if not activity_in_period.empty else 0
        assignments_received = len(activity_in_period[(activity_in_period["event_type"] == "assignment") & (activity_in_period["new_assignee_id"] == uid)]) if not activity_in_period.empty else 0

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

        rows.append({
            "Member": username,
            "Open (assigned)": open_assigned,
            "Resolved (period)": resolved,
            "Comments (period)": comments,
            "Actions (period)": actions,
            "Assignments received": assignments_received,
            "Avg res (hrs)": f"{avg_hrs:.1f}" if avg_hrs is not None else "—",
            "SLA %": f"{sla_pct}%" if sla_pct is not None else "—",
        })

    if rows:
        sd_kpi = pd.DataFrame(rows)
        st.caption("Staff = users with operator/editor/approver/admin roles. All “(period)” columns use the selected period in the sidebar.")
        st.dataframe(sd_kpi, use_container_width=True, hide_index=True)
        # CSV export
        buf = io.StringIO()
        sd_kpi.to_csv(buf, index=False)
        st.download_button("Download Service Desk KPIs (CSV)", buf.getvalue(), file_name="sd_kpis.csv", mime="text/csv")
    else:
        st.caption("No staff users found for Service Desk KPIs.")

    # Charts
    st.write("**Resolved in period by assignee**")
    assignee_resolved = sd_tickets[resolved_mask].copy()
    assignee_resolved["assignee_name"] = assignee_resolved["assignee_name"].fillna("Unassigned")
    workload = assignee_resolved.groupby("assignee_name").size().reset_index(name="count").sort_values("count", ascending=False)
    if not workload.empty:
        fig1 = px.bar(workload, y="assignee_name", x="count", orientation="h", labels={"count": "Resolved", "assignee_name": "Assignee"})
        fig1.update_layout(height=350, yaxis={"categoryorder": "total ascending"})
        st.plotly_chart(fig1, use_container_width=True)
    else:
        st.caption("No resolutions in this period.")

    st.write("**Activity in period (comments + actions by user)**")
    if not comments_in_period.empty or not activity_in_period.empty:
        comment_counts = comments_in_period.groupby("user_id").size() if not comments_in_period.empty else pd.Series(dtype=int)
        action_counts = activity_in_period.groupby("performed_by_id").size() if not activity_in_period.empty else pd.Series(dtype=int)
        all_ids = set(comment_counts.index) | set(action_counts.index)
        activity_rows = []
        id_to_name = dict(zip(staff_df["id"], staff_df["username"])) if not staff_df.empty else {}
        for uid in all_ids:
            name = id_to_name.get(uid, f"User {uid}")
            activity_rows.append({
                "User": name,
                "Comments": int(comment_counts.get(uid, 0)),
                "Actions": int(action_counts.get(uid, 0)),
                "Total": int(comment_counts.get(uid, 0)) + int(action_counts.get(uid, 0)),
            })
        act_df = pd.DataFrame(activity_rows).sort_values("Total", ascending=False)
        if not act_df.empty:
            fig2 = px.bar(act_df, x="User", y="Total", color="Total", labels={"Total": "Comments + Actions"})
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
    - **Created** — Change requests they submitted (as creator).
    - **Approved L1** — Approvals they performed at stage 1 (draft → L1 approved).
    - **Approved L2** — Approvals they performed at stage 2 (L1 → L2 approved).
    - **Completed** — Change requests they marked as complete (after L2 approval).
    - **Rejected** — Rejections they performed (at either stage).
    """)
if cr_df.empty:
    st.info("No Change Management data yet.")
else:
    in_progress = len(cr_df[(cr_df["status"].isin(cm_in_progress_statuses)) & (cr_df["rejected_at"].isna())])
    rejected_total = cr_df["rejected_at"].notna().sum()
    completed_total = (cr_df["status"] == "complete").sum()
    rejected_in_period = (cr_df["rejected_at"] >= period_start) & (cr_df["rejected_at"] <= period_end)
    rejected_in_period = rejected_in_period.sum()
    completed = cr_df[cr_df["status"] == "complete"]
    completed_in_period = 0
    if not completed.empty:
        completed_in_period = ((completed["updated_at"] >= period_start) & (completed["updated_at"] <= period_end)).sum()
    created_in_period = ((cr_df["created_at"] >= period_start) & (cr_df["created_at"] <= period_end)).sum()

    cm1, cm2, cm3, cm4, cm5 = st.columns(5)
    cm1.metric("In progress", in_progress, help="Draft + L1/L2 approved, not rejected")
    cm2.metric("Rejected (total)", rejected_total)
    cm3.metric("Rejected (period)", rejected_in_period)
    cm4.metric("Completed (total)", completed_total)
    cm5.metric("Completed (period)", completed_in_period)
    cm_created_col = st.columns(1)[0]
    cm_created_col.metric("Created (period)", created_in_period, help="New change requests created in the selected period")

    # Chart: CRs by status
    st.write("**Change requests by status**")
    cr_display = cr_df.copy()
    cr_display["status_display"] = cr_df["status"].replace({
        "draft": "Draft",
        "approved_first_approval": "L1 Approved",
        "approved_second_approval": "L2 Approved",
        "complete": "Complete",
    })
    cr_display.loc[cr_df["rejected_at"].notna(), "status_display"] = "Rejected"
    status_counts = cr_display["status_display"].value_counts().reset_index()
    status_counts.columns = ["status", "count"]
    if not status_counts.empty:
        fig_cr = px.pie(status_counts, values="count", names="status", hole=0.4)
        fig_cr.update_layout(height=320)
        st.plotly_chart(fig_cr, use_container_width=True)

    # Trend: created / completed per day in period
    st.write("**Created vs completed in period (by day)**")
    cr_period = cr_df[(cr_df["created_at"] >= period_start) & (cr_df["created_at"] <= period_end)].copy()
    cr_period["created_date"] = cr_period["created_at"].dt.date
    created_daily = cr_period.groupby("created_date").size().reset_index(name="created")
    completed_cr = cr_df[cr_df["status"] == "complete"]
    if not completed_cr.empty:
        completed_cr = completed_cr[(completed_cr["updated_at"] >= period_start) & (completed_cr["updated_at"] <= period_end)].copy()
        completed_cr["completed_date"] = completed_cr["updated_at"].dt.date
        completed_daily = completed_cr.groupby("completed_date").size().reset_index(name="completed")
        completed_daily = completed_daily.rename(columns={"completed_date": "date"})
    else:
        completed_daily = pd.DataFrame(columns=["date", "completed"])
    created_daily = created_daily.rename(columns={"created_date": "date"})
    trend_cr = created_daily.merge(completed_daily, on="date", how="outer").fillna(0).sort_values("date")
    trend_cr["date"] = pd.to_datetime(trend_cr["date"])
    if not trend_cr.empty:
        fig_trend = px.line(trend_cr, x="date", y=["created", "completed"], markers=True, labels={"value": "Count", "date": "Date"})
        fig_trend.update_layout(height=320)
        st.plotly_chart(fig_trend, use_container_width=True)
    else:
        st.caption("No created/completed in this period.")

    # Per-person CM table: created, approved L1, L2, completed (from activity)
    st.write("**Per person (period)**")
    st.caption("All counts are for the selected period. Staff = operator/editor/approver/admin roles.")
    cr_per_user = []
    for _, u in staff_df.iterrows():
        uid, username = int(u["id"]), u["username"]
        created = len(cr_created_in_period[cr_created_in_period["created_by"] == uid]) if not cr_created_in_period.empty else 0
        # L1/L2 in period from activity log
        approved_l1 = len(cr_activity_period[(cr_activity_period["event_type"] == "approval1") & (cr_activity_period["performed_by_id"] == uid)]) if not cr_activity_period.empty else 0
        approved_l2 = len(cr_activity_period[(cr_activity_period["event_type"] == "approval2") & (cr_activity_period["performed_by_id"] == uid)]) if not cr_activity_period.empty else 0
        complete_events = cr_activity_period[(cr_activity_period["event_type"] == "complete") & (cr_activity_period["performed_by_id"] == uid)] if not cr_activity_period.empty else pd.DataFrame()
        completed_count = len(complete_events)
        reject_events = cr_activity_period[(cr_activity_period["event_type"] == "rejection") & (cr_activity_period["performed_by_id"] == uid)] if not cr_activity_period.empty else pd.DataFrame()
        rejected_count = len(reject_events)
        cr_per_user.append({
            "Member": username,
            "Created": created,
            "Approved L1": approved_l1,
            "Approved L2": approved_l2,
            "Completed": completed_count,
            "Rejected": rejected_count,
        })
    if cr_per_user:
        cr_user_df = pd.DataFrame(cr_per_user)
        st.dataframe(cr_user_df, use_container_width=True, hide_index=True)
    else:
        st.caption("No staff users for Change Management KPIs.")

st.divider()

# ----- Section 3: Combined team KPI table -----
st.subheader("Combined team view")
st.caption("Service Desk + Change Management per staff member")
with st.expander("How to read this section"):
    st.markdown("""
    **What this shows:** One table per staff member combining Service Desk and Change Management activity for the selected period. Use it to see who does the most work and who may be underutilized.

    **Columns (all for the selected period unless noted):**
    - **Member** — Username.
    - **SD open** — Service Desk tickets currently assigned to them that are open/in progress/pending (current snapshot).
    - **SD resolved** — Service Desk tickets they resolved or closed in the period.
    - **SD comments** — Comments they posted on any Service Desk ticket in the period.
    - **SD actions** — Service Desk actions (assignments + status changes) they performed in the period.
    - **CR created** — Change requests they submitted in the period.
    - **CR approved L1** — L1 approvals they performed in the period.
    - **CR approved L2** — L2 approvals they performed in the period.
    - **CR completed** — Change requests they marked complete in the period.
    - **Total impact** — SD resolved + CR completed in the period (closed/completed work).
    """)
if staff_df.empty:
    st.caption("No staff users.")
else:
    combined_rows = []
    for _, u in staff_df.iterrows():
        uid, username = int(u["id"]), u["username"]
        # SD
        open_assigned = len(sd_tickets[(sd_tickets["assignee_id"] == uid) & (sd_tickets["status"].isin(["open", "in_progress", "pending"]))]) if not sd_tickets.empty else 0
        sd_res = len(sd_tickets[(sd_tickets["assignee_id"] == uid) & resolved_mask]) if not sd_tickets.empty else 0
        comments = len(comments_in_period[comments_in_period["user_id"] == uid]) if not comments_in_period.empty else 0
        actions = len(activity_in_period[activity_in_period["performed_by_id"] == uid]) if not activity_in_period.empty else 0
        # CR
        cr_created = len(cr_created_in_period[cr_created_in_period["created_by"] == uid]) if not cr_created_in_period.empty else 0
        cr_l1 = len(cr_activity_period[(cr_activity_period["event_type"] == "approval1") & (cr_activity_period["performed_by_id"] == uid)]) if not cr_activity_period.empty else 0
        cr_l2 = len(cr_activity_period[(cr_activity_period["event_type"] == "approval2") & (cr_activity_period["performed_by_id"] == uid)]) if not cr_activity_period.empty else 0
        cr_complete_ev = cr_activity_period[(cr_activity_period["event_type"] == "complete") & (cr_activity_period["performed_by_id"] == uid)] if not cr_activity_period.empty else pd.DataFrame()
        cr_completed = len(cr_complete_ev)
        total_impact = sd_res + cr_completed
        combined_rows.append({
            "Member": username,
            "SD open": open_assigned,
            "SD resolved": sd_res,
            "SD comments": comments,
            "SD actions": actions,
            "CR created": cr_created,
            "CR approved L1": cr_l1,
            "CR approved L2": cr_l2,
            "CR completed": cr_completed,
            "Total impact": total_impact,
        })
    combined_df = pd.DataFrame(combined_rows)
    st.dataframe(combined_df, use_container_width=True, hide_index=True)
    buf2 = io.StringIO()
    combined_df.to_csv(buf2, index=False)
    st.download_button("Download combined KPIs (CSV)", buf2.getvalue(), file_name="combined_kpis.csv", mime="text/csv", key="dl_combined")
