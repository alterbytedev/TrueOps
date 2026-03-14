import streamlit as st

st.set_page_config(layout="wide", initial_sidebar_state="expanded")

# Page Definitions
home_page = st.Page("streamlit_pages/home.py", title="Home", icon=":material/home:")

basic_page = st.Page("streamlit_pages/example/basic.py", title="Basic Page",icon=":material/add_circle:")

streamlit_components_page = st.Page("streamlit_pages/example/streamlit-components.py", title="Streamlit Components", icon=":material/dashboard:")

chat_ui_page = st.Page("streamlit_pages/example/chat-ui.py", title="Chat UI", icon=":material/chat:")

table_view_example_crud_page = st.Page("streamlit_pages/example/table_view_example_crud.py", title="Table View Example CRUD", icon=":material/database:")

table_pagination_example_crud_page = st.Page("streamlit_pages/example/table_pagination_example_crud.py", title="Table Pagination Example CRUD", icon=":material/database:")

table_data_editor_example_crud_page = st.Page("streamlit_pages/example/table_data_editor_example_crud.py", title="Table Data Editor Example CRUD", icon=":material/edit_note:")

service_desk_analytics_page = st.Page("streamlit_pages/service_desk_analytics.py", title="Service Desk Analytics", icon=":material/analytics:")

# Navigation
pg = st.navigation(
    {
        "Main Menu": [home_page],
        "Service Desk": [service_desk_analytics_page],
        "Example": [basic_page, streamlit_components_page, chat_ui_page, table_view_example_crud_page, table_pagination_example_crud_page, table_data_editor_example_crud_page],
    }
)

st.set_page_config(page_title="App Name", page_icon="static/images/logo.jpeg")
pg.run()
