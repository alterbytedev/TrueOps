import math
import pandas as pd
import streamlit as st
from sqlalchemy import text
from app_db import get_sql_engine

PAGE_SIZE = 20

@st.cache_data(ttl=60)
def get_total_rows(search: str | None):
    with get_sql_engine().connect() as conn:
        if search:
            result = conn.execute(
                text("""
                    SELECT COUNT(*)
                    FROM example_crud_items
                    WHERE name ILIKE :search
                       OR description ILIKE :search
                """),
                {"search": f"%{search}%"},
            )
        else:
            result = conn.execute(
                text("SELECT COUNT(*) FROM example_crud_items")
            )

        return result.scalar()


@st.cache_data(ttl=60)
def load_table_1(page: int, search: str | None):
    offset = (page - 1) * PAGE_SIZE

    with get_sql_engine().connect() as conn:
        if search:
            result = conn.execute(
                text("""
                    SELECT id, name, description, created_at, updated_at
                    FROM example_crud_items
                    WHERE name ILIKE :search
                       OR description ILIKE :search
                    ORDER BY id
                    LIMIT :limit OFFSET :offset
                """),
                {
                    "search": f"%{search}%",
                    "limit": PAGE_SIZE,
                    "offset": offset,
                },
            )
        else:
            result = conn.execute(
                text("""
                    SELECT id, name, description, created_at, updated_at
                    FROM example_crud_items
                    ORDER BY id
                    LIMIT :limit OFFSET :offset
                """),
                {
                    "limit": PAGE_SIZE,
                    "offset": offset,
                },
            )

        df = pd.DataFrame(result.fetchall(), columns=result.keys())

    return df

st.set_page_config(layout="wide")

st.title("Table Pagination Example CRUD")
st.write("This is a table of data from the PostgreSQL database using table pagination")

col1, col2 = st.columns([2,1])
with col1:
    search = st.text_input("Search name or description, press enter to search")
    if st.button("Search", key="btn_search"):
        search = st.text_input("Search name or description, press enter to search")

    total_rows = get_total_rows(search)
    total_pages = max(1, math.ceil(total_rows / PAGE_SIZE))

with col2:
    page_number = st.selectbox(
        "Page",
        options=list(range(1, total_pages + 1)),
        index=0
    )

st.session_state.page_number = page_number


df_table_1 = load_table_1(page_number, search)



st.dataframe(
    df_table_1,
    width='stretch',
    hide_index=True,
)

st.write(f"Page {page_number} of {total_pages} Total rows: {total_rows}")
