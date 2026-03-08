import pandas as pd
import streamlit as st
from sqlalchemy import text
# import database connection
from app_db import get_sql_engine

@st.cache_data(ttl=60)
def load_table_2():
    with get_sql_engine().connect() as conn:
        result = conn.execute(
            text("""
                SELECT id, name, description, created_at, updated_at
                FROM example_crud_items
                ORDER BY id
                LIMIT :pagesize
            """),
            {"pagesize": 10},
        )
        df = pd.DataFrame(result.fetchall(), columns=result.keys())
    return df

st.title("Table View Example CRUD")
st.write("This is a table of data from the PostgreSQL database using table view")
df_table_2 = load_table_2()
# Display st.dataframe(df, use_container_width=True)
st.dataframe(df_table_2, width='stretch', hide_index=True)
