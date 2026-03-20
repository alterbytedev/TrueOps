import streamlit as st

st.set_page_config(layout="wide", initial_sidebar_state="expanded")

# Page Definitions
home_page = st.Page("streamlit_pages/home.py", title="Home", icon=":material/home:")

service_desk_analytics_page = st.Page(
    "streamlit_pages/service_desk_analytics.py",
    title="Service Desk Analytics",
    icon=":material/analytics:",
)
ops_reporting_page = st.Page(
    "streamlit_pages/ops_reporting.py", title="IT Ops Reporting", icon=":material/assessment:"
)

# Navigation
pg = st.navigation(
    {
        "Reporting": [ops_reporting_page],
        "Service Desk": [service_desk_analytics_page],
    }
)

st.set_page_config(page_title="App Name", page_icon="static/images/logo.jpeg")
pg.run()
