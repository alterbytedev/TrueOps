import plotly.express as px
import altair as alt
import streamlit as st
import pandas as pd
import numpy as np
import time
import matplotlib.pyplot as plt
st.sidebar.title("My App Title")
# Note: set_page_config is called by the main streamlit_app.py - do not call it here in multipage apps
st.title("Streamlit Components Demo")

# ---- UI SAFETY: show toast once per session ----
if "boot_toast" not in st.session_state:
    st.toast("Welcome to the Playground")
    st.session_state.boot_toast = True

# ---- UI SAFETY: force scroll to top on first paint (optional) ----
st.markdown("""
<script>
document.addEventListener("DOMContentLoaded", () => window.scrollTo(0, 0));
</script>
""", unsafe_allow_html=True)

# =========================
# TEXT & MARKDOWN
# =========================
st.header("Text & Markdown")
st.write("st.write / magic markdown")
st.markdown("**Bold**, _italic_, `code`")
st.text("st.text - preformatted fixed-width text")
st.caption("Caption text")
st.badge("New")
st.code("print('hello world')", language="python")
st.latex(r"\int_0^\infty e^{-x} dx = 1")
st.divider()

with st.echo():
    st.write("st.echo - code shown and executed")

try:
    st.html("<p><span style='text-decoration: line-through double red;'>st.html</span> - custom HTML</p>")
except AttributeError:
    st.markdown("<p><b>st.html</b> - use st.markdown(unsafe_allow_html=True) in older Streamlit</p>", unsafe_allow_html=True)

# =========================
# WRITE & MAGIC
# =========================
st.header("Write & Magic")


def stream_generator():
    for word in "st.write_stream - typewriter effect for generators.".split():
        yield word + " "


if st.button("Run write_stream demo", key="btn_write_stream"):
    st.write_stream(stream_generator())

# session state demo
st.header("Session State Demo")
st.write(
    "Session state is a dictionary that stores the state of the application. "
)
if "session_state_demo" not in st.session_state:
    st.session_state.session_state_demo = "Hello, World!"
if st.button("Change session state", key="btn_change_session_state"):
    st.session_state.session_state_demo = "Hello, World! Changed"
    # rerun the page to update the session state
    st.rerun()
st.write(st.session_state.session_state_demo)


# =========================
# STATUS & FEEDBACK (on-demand)
# =========================
st.header("Status & Feedback")
st.success("Success")
st.warning("Warning")
st.error("Error")
st.info("Info")

if st.button("Run Status Demo", key="btn_status"):
    with st.spinner("Loading..."):
        time.sleep(0.3)
    with st.status("Running job...", expanded=False):
        time.sleep(0.3)

if st.button("Balloons", key="btn_balloons"):
    st.balloons()
if st.button("Snow", key="btn_snow"):
    st.snow()

st.subheader("Exception")
if st.button("Show exception", key="btn_exception"):
    try:
        1 / 0
    except Exception as e:
        st.exception(e)

# =========================
# LAYOUT
# =========================
st.header("Layout")

st.subheader("Sidebar")
st.sidebar.write("st.sidebar - widgets go here")
st.sidebar.slider("Sidebar slider", 0, 10, 5, key="sidebar_slider")
st.sidebar.selectbox("Sidebar select", ["A", "B"], key="sidebar_select")
# all session state are stored in st.session_state so we can access everywhere
if st.session_state.sidebar_select == "A":
    st.sidebar.write("Text example in sidebar A")
elif st.session_state.sidebar_select == "B":
    st.sidebar.write("Text example in sidebar B")
st.sidebar.write("Text example in sidebar")

st.subheader("Columns, Tabs, Expander, Popover, Container")
c1, c2, c3 = st.columns(3)
c1.write("Column 1")
c2.write("Column 2")
c3.write("Column 3")

st.space("small")
st.text("st.space - vertical spacing (small, medium, large)")
st.space("medium")

st.subheader("Empty container")
empty_ph = st.empty()
empty_ph.write("st.empty() - placeholder, replace with .write()")

t1, t2 = st.tabs(["Tab A", "Tab B"])
with t1:
    st.write("Tab A content")
    st.write("Lorem ipsum dolor sit amet...")
with t2:
    st.write("Tab B content")
    st.write("Lorem ipsum dolor sit amet...")

with st.expander("Expander"):
    st.write("Hidden content")

with st.popover("Popover"):
    st.button("Quick action")

with st.container(border=True):
    st.write("Bordered container")

st.subheader("Dialog (modal)")


@st.dialog("Demo Dialog")
def demo_dialog():
    name = st.text_input("Name", key="dialog_name")
    if st.button("Close", key="dialog_close"):
        st.rerun()


if st.button("Open dialog", key="btn_dialog"):
    demo_dialog()

# =========================
# INPUT WIDGETS
# =========================
st.header("Input Widgets")
st.text_input("Text input")
st.text_area("Text area")
st.number_input("Number input", 0, 100, 10)
st.slider("Slider", 0, 100, 20)
st.slider("Range slider", 0, 100, (25, 75))
st.select_slider("Select slider", options=["S", "M", "L"], value="M")
st.color_picker("Color picker", "#ff5733")
st.checkbox("Checkbox")
st.toggle("Toggle")
st.radio("Radio", ["A", "B", "C"], horizontal=True)
st.selectbox("Selectbox", ["One", "Two", "Three"])
st.multiselect("Multiselect", ["infra", "network", "linux", "cloud"])
st.pills("Pills", ["Sports", "AI", "Politics"])
st.segmented_control("Segmented control", ["Open", "Closed", "All"])
st.date_input("Date input")
st.time_input("Time input")
st.datetime_input("Datetime input")
st.button("Button")
st.link_button("Link button", "https://streamlit.io", type="primary")

# =========================
# FORMS
# =========================
st.header("Forms")
with st.form("demo_form", clear_on_submit=True):
    f_name = st.text_input("Name")
    f_email = st.text_input("Email")
    f_role = st.selectbox("Role", ["Admin", "User", "Viewer"])
    submitted = st.form_submit_button("Submit")
if submitted:
    st.success({"name": f_name, "email": f_email, "role": f_role})

# =========================
# DATAFRAME & TABLE
# =========================
st.header("DataFrame & Table")
df = pd.DataFrame(
    {"a": [1, 2, 3, 4], "b": [10, 20, 30, 40], "c": [1, 2, 3, 4]})
st.dataframe(df, width="stretch")
st.data_editor(df, num_rows="fixed", key="data_editor")
st.table(df)
sty = pd.DataFrame(np.random.randn(10, 5), columns=list("abcde"))
st.dataframe(sty.style.highlight_max(axis=0))

# =========================
# METRICS
# =========================
st.header("Metrics")
m1, m2, m3 = st.columns(3)
m1.metric("CPU", "42%", "+3%")
m2.metric("RAM", "6.2 GB", "-0.4 GB")
m3.metric("Disk", "71%", "+1%")


st.write("togle Example")
if st.toggle("Show Hidden text"):
    st.write("This is hidden text")

# =========================
# CHARTS (on-demand)
# =========================
st.header("Charts")


chart_data = pd.DataFrame(np.random.randn(30, 4), columns=list("abcd"))
st.line_chart(chart_data)
st.bar_chart(chart_data)
st.area_chart(chart_data)
st.scatter_chart(chart_data)

pie_df = pd.DataFrame({
    "label": ["Network", "Infra", "Cloud", "Linux"],
    "value": [40, 25, 20, 15],
})

pie = alt.Chart(pie_df).mark_arc().encode(
    theta=alt.Theta(field="value", type="quantitative"),
    color=alt.Color(field="label", type="nominal"),
    tooltip=["label", "value"]
)

donut = alt.Chart(pie_df).mark_arc(innerRadius=70).encode(
    theta=alt.Theta(field="value", type="quantitative"),
    color=alt.Color(field="label", type="nominal"),
    tooltip=["label", "value"]
)

st.subheader("Pie Chart")
st.altair_chart(pie, width="stretch")

st.subheader("Donut Chart")
st.altair_chart(donut, width="stretch")

radar_df = pd.DataFrame({
    "metric": ["CPU", "RAM", "Disk", "IO", "Net"],
    "value": [70, 55, 80, 60, 65],
})
radar = px.line_polar(radar_df, r="value", theta="metric", line_close=True)
st.subheader("Radar Chart")
st.plotly_chart(radar, width="stretch")

heat_df = pd.DataFrame(np.random.randn(10, 10))
heat = px.imshow(heat_df)
st.subheader("Heatmap")
st.plotly_chart(heat, width="stretch")

st.subheader("Matplotlib (st.pyplot)")
fig, ax = plt.subplots()
ax.plot([1, 2, 3], [1, 4, 2])
st.pyplot(fig)
plt.close(fig)

st.subheader("Vega-Lite (st.vega_lite_chart)")
vega_spec = {
    "mark": "bar",
    "encoding": {"x": {"field": "a", "type": "quantitative"}, "y": {"field": "b", "type": "quantitative"}},
    "data": {"values": [{"a": 1, "b": 10}, {"a": 2, "b": 20}, {"a": 3, "b": 15}]},
}
st.vega_lite_chart(vega_spec, use_container_width=True)

st.subheader("GraphViz (st.graphviz_chart)")
try:
    import graphviz
    dot = graphviz.Digraph()
    dot.edge("A", "B")
    dot.edge("B", "C")
    dot.edge("A", "C")
    st.graphviz_chart(dot)
except ImportError:
    st.info("Install graphviz: pip install graphviz (and brew install graphviz on macOS)")

st.subheader("PyDeck (st.pydeck_chart)")
try:
    import pydeck as pdk
    deck_df = pd.DataFrame({"lat": [37.76], "lon": [-122.4], "size": [1000]})
    st.pydeck_chart(pdk.Deck(
        map_style=None,
        initial_view_state=pdk.ViewState(latitude=37.76, longitude=-122.4, zoom=11),
        layers=[pdk.Layer("ScatterplotLayer", data=deck_df, get_position="[lon, lat]", get_radius="size")],
    ))
except ImportError:
    st.info("Install pydeck: pip install pydeck")

# =========================
# MAP (on-demand)
# =========================
st.header("Map")

map_df = pd.DataFrame({"lat": [-6.2, -7.25], "lon": [106.8, 112.75]})
st.map(map_df)

# =========================
# FILE UPLOAD / DOWNLOAD
# =========================
st.header("File Upload / Download")
up = st.file_uploader("Upload CSV", type=["csv"])
if up:
    udf = pd.read_csv(up)
    st.dataframe(udf, width="stretch")
st.download_button("Download sample CSV", df.to_csv(index=False), "sample.csv")

st.subheader("PDF (st.pdf)")
try:
    st.pdf("static/example_pdf/sample.pdf")
except Exception as e:
    st.warning(f"PDF load failed: {e}")

# =========================
# MEDIA (on-demand)
# =========================
st.header("Media")
st.image("https://picsum.photos/600/200")
if st.toggle("Show other Media"):
    
    st.video("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    st.audio("https://www.soundhelix.com/examples/mp3/SoundHelix-Song-1.mp3")
    st.camera_input("Camera input")
    st.audio_input("Audio input (record)")


# =========================
# PROGRESS (on-demand)
# =========================
st.header("Progress")
if st.button("Run Progress Demo", key="btn_progress"):
    ph = st.empty()
    p = st.progress(0)
    for i in range(1, 6):
        time.sleep(0.1)
        ph.write(f"Step {i}/5")
        p.progress(i * 20)

# =========================
# SESSION STATE
# =========================
st.header("Session State")
st.text_input("Your name", key="name")
st.write("Hello", st.session_state.get("name"))
if st.button("Reset name"):
    st.session_state.pop("name", None)
    st.rerun()

# =========================
# NAVIGATION & EXECUTION
# =========================
st.header("Navigation & Execution")

st.subheader("Page link")
st.page_link("streamlit_pages/home.py", label="Home", icon=":material/home:")

st.subheader("Query params")
st.write("Current URL params:", dict(st.query_params))
if st.button("Set query param", key="btn_query"):
    st.query_params["demo"] = "cheatsheet"
    st.rerun()

st.subheader("Fragment (independent rerun)")
@st.fragment(run_every=60)
def live_clock():
    from datetime import datetime
    st.caption(f"Fragment updates every 60s: {datetime.now().strftime('%H:%M:%S')}")

live_clock()

st.subheader("Stop execution")
if st.button("Trigger st.stop()", key="btn_stop"):
    st.warning("Stopping...")
    st.stop()
    st.write("This never runs")

# =========================
# DEBUG
# =========================
st.header("Debug display")
st.json(st.session_state)

st.header("display python module help (example pd.DataFrame)")
st.help(pd.DataFrame)