import streamlit as st

st.title("Chat UI Demo")

st.header("Debug display")
st.json(st.session_state)

st.header("Chat UI")
if "msgs" not in st.session_state:
    st.session_state.msgs = []
for m in st.session_state.msgs:
    with st.chat_message(m["role"]):
        st.write(m["content"])
msg = st.chat_input("Type a message")
if msg:
    st.session_state.msgs.append({"role": "user", "content": msg})
    st.session_state.msgs.append(
        {"role": "assistant", "content": "Echo: " + msg})
    st.rerun()  # Rerun so the loop above renders the new messages immediately
