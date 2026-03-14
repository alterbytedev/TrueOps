import streamlit as st
import pandas as pd
import altair as alt
import plotly.express as px
from sqlalchemy import text
from datetime import datetime, timedelta
import numpy as np

from app_db import get_sql_engine
from app_db.app_settings import get_sla_target_hours

# ==========================================
# Data Loading Functions
# ==========================================

@st.cache_data(ttl=60)
def load_ticket_data():
    engine = get_sql_engine()
    query = """
        SELECT 
            t.*,
            u.username as assignee_name,
            r.username as requester_name
        FROM service_desk_tickets t
        LEFT JOIN "user" u ON t.assignee_id = u.id
        LEFT JOIN "user" r ON t.requester_id = r.id
        ORDER BY t.created_at DESC
    """
    with engine.connect() as conn:
        df = pd.read_sql(text(query), conn)
    
    # Pre-process dates
    date_cols = ['created_at', 'updated_at', 'due_at', 'resolved_at', 'closed_at', 'escalated_at']
    for col in date_cols:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col])
            
    return df

@st.cache_data(ttl=60)
def load_engagement_data():
    engine = get_sql_engine()
    # Comments per ticket
    query_comments = """
        SELECT ticket_id, count(*) as comment_count
        FROM service_desk_comments
        GROUP BY ticket_id
    """
    # Pending logs
    query_pending = """
        SELECT ticket_id, sum(paused_duration_seconds) as total_paused_seconds
        FROM service_desk_pending_log
        WHERE paused_duration_seconds IS NOT NULL
        GROUP BY ticket_id
    """
    with engine.connect() as conn:
        df_comments = pd.read_sql(text(query_comments), conn)
        df_pending = pd.read_sql(text(query_pending), conn)
    
    return df_comments, df_pending

# ==========================================
# UI Layout
# ==========================================

col_title, col_refresh = st.columns([0.8, 0.2])
with col_title:
    st.title("Service Desk Analytics")
with col_refresh:
    st.write("") # vertical spacing
    if st.button("🔄 Refresh"):
        st.cache_data.clear()
        st.rerun()

df = load_ticket_data()

if df.empty:
    st.info("No ticket data available yet. Create some tickets to see analytics.")
    st.stop()

# display_number is a model property, not a DB column; compute it for analytics/display
df["display_number"] = "SD-" + df["id"].astype(int).astype(str).str.zfill(4)

# Load SLA targets for calculations
sla_targets = {p: get_sla_target_hours(p) * 3600 for p in ['critical', 'high', 'medium', 'low']}

# Calculate SLA Status
def calculate_sla_status(row):
    target = sla_targets.get(row['priority'], 24 * 3600)
    elapsed = row['accumulated_active_seconds'] or 0
    if elapsed >= target:
        return 'Breached'
    elif elapsed >= 0.75 * target:
        return 'At Risk'
    else:
        return 'Within SLA'

df['sla_status'] = df.apply(calculate_sla_status, axis=1)

# --- KPI Row ---
st.subheader("Key Performance Indicators")
col1, col2, col3, col4, col5 = st.columns(5)

total_tickets = len(df)
open_tickets = len(df[df['status'].isin(['open', 'in_progress', 'pending'])])
resolved_tickets = len(df[df['status'].isin(['resolved', 'closed'])])
breached_sla = len(df[df['sla_status'] == 'Breached'])

# Avg resolution time for resolved tickets (in hours)
resolved_df = df[df['resolved_at'].notnull()].copy()
if not resolved_df.empty:
    resolved_df['res_time_hrs'] = (resolved_df['resolved_at'] - resolved_df['created_at']).dt.total_seconds() / 3600
    avg_res_time = resolved_df['res_time_hrs'].mean()
else:
    avg_res_time = 0

col1.metric("Total Tickets", total_tickets)
col2.metric("Open / Active", open_tickets)
col3.metric("Resolved", resolved_tickets)
col4.metric("SLA Breached", breached_sla, delta=-breached_sla, delta_color="inverse")
col5.metric("Avg Res Time", f"{avg_res_time:.1f}h")

# --- Section 1: Distributions ---
st.divider()
st.subheader("Ticket Distributions")
c1, c2, c3 = st.columns(3)

with c1:
    st.write("**Status Distribution**")
    status_counts = df['status'].value_counts().reset_index()
    fig_status = px.pie(status_counts, values='count', names='status', hole=0.4,
                         color_discrete_sequence=px.colors.qualitative.Safe)
    fig_status.update_layout(margin=dict(t=0, b=0, l=0, r=0), height=300)
    st.plotly_chart(fig_status, use_container_width=True)

with c2:
    st.write("**Priority Distribution**")
    priority_order = ['critical', 'high', 'medium', 'low']
    priority_counts = df['priority'].value_counts().reindex(priority_order).fillna(0).reset_index()
    fig_priority = px.bar(priority_counts, x='priority', y='count', 
                           color='priority',
                           color_discrete_map={'critical': '#d62728', 'high': '#ff7f0e', 'medium': '#1f77b4', 'low': '#2ca02c'})
    fig_priority.update_layout(margin=dict(t=0, b=0, l=0, r=0), height=300, showlegend=False)
    st.plotly_chart(fig_priority, use_container_width=True)

with c3:
    st.write("**Type Distribution**")
    # Map type values to display labels
    df_type = df.copy()
    df_type['type_label'] = df_type['type'].map({
        'incident': 'Incident',
        'request': 'Service Request',
        'ticket': 'Incident' # Legacy mapping
    }).fillna('Incident')
    
    type_counts = df_type['type_label'].value_counts().reset_index()
    fig_type = px.pie(type_counts, values='count', names='type_label', 
                        color_discrete_sequence=px.colors.qualitative.Pastel)
    fig_type.update_layout(margin=dict(t=0, b=0, l=0, r=0), height=300)
    st.plotly_chart(fig_type, use_container_width=True)

# --- Section 2: Time Trends ---
st.divider()
st.subheader("Creation Trends")
# Aggregate by day
df['created_date'] = df['created_at'].dt.date
trend_df = df.groupby('created_date').size().reset_index(name='ticket_count')
trend_df['created_date'] = pd.to_datetime(trend_df['created_date'])

# Fill missing dates with 0
if not trend_df.empty:
    all_dates = pd.date_range(start=trend_df['created_date'].min(), end=datetime.now().date())
    trend_df = trend_df.set_index('created_date').reindex(all_dates, fill_value=0).reset_index()
    trend_df.columns = ['Date', 'Tickets']

fig_trend = px.line(trend_df, x='Date', y='Tickets', markers=True, 
                    title="Tickets Created Per Day")
fig_trend.update_layout(height=400)
st.plotly_chart(fig_trend, use_container_width=True)

# --- Section 3 & 4: SLA & Workload ---
st.divider()
st.subheader("SLA Performance & Team Workload")
w1, w2 = st.columns(2)

with w1:
    st.write("**SLA Compliance Status**")
    sla_counts = df['sla_status'].value_counts().reset_index()
    fig_sla = px.bar(sla_counts, x='sla_status', y='count', color='sla_status',
                      color_discrete_map={'Breached': '#d62728', 'At Risk': '#ff7f0e', 'Within SLA': '#2ca02c'})
    fig_sla.update_layout(height=400, showlegend=False)
    st.plotly_chart(fig_sla, use_container_width=True)

with w2:
    st.write("**Tickets Per Assignee**")
    assignee_df = df.copy()
    assignee_df['assignee_name'] = assignee_df['assignee_name'].fillna('Unassigned')
    workload = assignee_df.groupby('assignee_name').size().reset_index(name='count').sort_values('count', ascending=False)
    fig_workload = px.bar(workload, y='assignee_name', x='count', orientation='h',
                           color_discrete_sequence=['#9467bd'])
    fig_workload.update_layout(height=400, yaxis={'categoryorder':'total ascending'})
    st.plotly_chart(fig_workload, use_container_width=True)

# --- Section 5 & 6: Categories & Engagement ---
st.divider()
st.subheader("Categories & Engagement")
e1, e2 = st.columns(2)

with e1:
    st.write("**Top Categories**")
    # Categories are comma separated strings, often single values
    all_cats = []
    for cat_str in df['category'].dropna():
        cats = [c.strip() for c in str(cat_str).split(',') if c.strip()]
        all_cats.extend(cats)
    
    if all_cats:
        cat_df = pd.Series(all_cats).value_counts().head(10).reset_index()
        cat_df.columns = ['Category', 'Count']
        fig_cat = px.bar(cat_df, x='Count', y='Category', orientation='h',
                          color_discrete_sequence=['#17becf'])
        fig_cat.update_layout(height=400, yaxis={'categoryorder':'total ascending'})
        st.plotly_chart(fig_cat, use_container_width=True)
    else:
        st.info("No categories defined.")

with e2:
    st.write("**Ticket Engagement (Comments)**")
    df_comments, df_pending = load_engagement_data()

    engagement_df = df[['id', 'display_number']].copy()
    engagement_df = engagement_df.merge(df_comments, left_on='id', right_on='ticket_id', how='left').fillna(0)
    
    if not engagement_df[engagement_df['comment_count'] > 0].empty:
        fig_comments = px.histogram(engagement_df, x='comment_count', nbins=10,
                                     title="Distribution of Comments per Ticket",
                                     labels={'comment_count': 'Number of Comments'},
                                     color_discrete_sequence=['#bcbd22'])
        fig_comments.update_layout(height=400)
        st.plotly_chart(fig_comments, use_container_width=True)
    else:
        st.info("No comments found for engagement analysis.")

# --- Footer / Raw Data ---
with st.expander("View Raw Data"):
    st.dataframe(df, use_container_width=True)
