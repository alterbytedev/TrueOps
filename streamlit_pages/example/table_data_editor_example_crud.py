import pandas as pd
import streamlit as st
from sqlalchemy import text

from app_db import get_sql_engine
from app_db.example_crud import update_item


@st.cache_data(ttl=60)
def load_table():
    with get_sql_engine().connect() as conn:
        result = conn.execute(
            text("""
                SELECT id, name, description, created_at, updated_at
                FROM example_crud_items
                ORDER BY id
            """),
        )
        df = pd.DataFrame(result.fetchall(), columns=result.keys())
    return df


st.title("Table Data Editor Example CRUD")
st.write("This is a table of data from the PostgreSQL database using table data editor. We can use checkbox, selectbox, radio button, and other input widgets to edit the data.")
st.write("Check: https://docs.streamlit.io/develop/api-reference/data/st.column_config for more information on how to customize the columns.")

try:
    df_original = load_table()

    if df_original.empty:
        st.info("No items in the table yet.")
    else:
        column_config = {
            "id": st.column_config.NumberColumn("ID", disabled=True),
            "created_at": st.column_config.DatetimeColumn("Created", disabled=True),
            "updated_at": st.column_config.DatetimeColumn("Updated"),
        }

        edited_df = st.data_editor(
            df_original,
            column_config=column_config,
            use_container_width=True,
            hide_index=True,
            key="data_editor_example_crud",
        )

        def _norm(v):
            return "" if (v is None or (isinstance(v, float) and pd.isna(v))) else str(v)

        def _dt_eq(a, b):
            if pd.isna(a) and pd.isna(b):
                return True
            if pd.isna(a) or pd.isna(b):
                return False
            return pd.Timestamp(a) == pd.Timestamp(b)

        if st.button("Save changes"):
            changed_count = 0
            validation_errors = []
            for idx, row in edited_df.iterrows():
                orig = df_original.iloc[idx]
                name_changed = _norm(row["name"]) != _norm(orig["name"])
                desc_changed = _norm(row["description"]) != _norm(orig["description"])
                updated_at_changed = not _dt_eq(row["updated_at"], orig["updated_at"])
                if name_changed or desc_changed or updated_at_changed:
                    name_val = str(row["name"]).strip()
                    if not name_val:
                        validation_errors.append(f"Row ID {row['id']}: name cannot be empty.")
                        continue
                    desc = row["description"]
                    desc_val = str(desc).strip() if pd.notna(desc) else None
                    updated_at_val = row["updated_at"] if updated_at_changed else None
                    if update_item(int(row["id"]), name_val, desc_val, updated_at_val):
                        changed_count += 1
            if validation_errors:
                for msg in validation_errors:
                    st.error(msg)
            elif changed_count > 0:
                load_table.clear()
                st.success(f"Saved {changed_count} row(s).")
                st.rerun()
            else:
                st.info("No changes to save.")

except Exception as e:
    st.error(f"Error loading data: {e}")
