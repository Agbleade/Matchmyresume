"""MatchMyResume: the User Interface (module 6).

Run with:  streamlit run app.py
It opens in your browser but runs entirely on this computer: the resume is read
in memory, matched against the stored jobs, and never saved or sent anywhere.
"""

from pathlib import Path

import streamlit as st

from jobmatcher import update
from jobmatcher.embedder import Embedder
from jobmatcher.location import STATES
from jobmatcher.matcher import TOP_N
from jobmatcher.resume import ResumeError
from jobmatcher.search import NoJobsError, SearchService
from jobmatcher.store import JobStore

SAMPLES = Path(__file__).resolve().parent / "data" / "samples"
ANYWHERE = "Anywhere in the US (no filter)"
LABEL_COLOURS = {"Strong": "green", "Partial": "orange", "Low": "gray"}

st.set_page_config(page_title="MatchMyResume", page_icon="📄", layout="centered")


@st.cache_resource(show_spinner="Loading the matching model and jobs (only when the app starts)…")
def get_service():
    """One search service (and one loaded model) shared by every search."""
    service = SearchService(embedder=Embedder())
    service.warm_up()
    return service


def refresh_jobs():
    with st.status("Collecting today's jobs. This takes a few minutes…", expanded=True) as status:
        store = JobStore()
        try:
            report = update.run(store, get_service().embedder)
        finally:
            store.close()
        st.text(report.summary())
        status.update(label="Jobs updated", state="complete")


def show_status(service):
    count, collected, stale = service.status()
    if count == 0:
        st.warning("No jobs have been collected yet. Collect them once to start (a few minutes).")
        if st.button("Collect jobs now", type="primary"):
            refresh_jobs()
            st.rerun()
        st.stop()
    when = collected.astimezone().strftime("%b %d, %Y at %I:%M %p") if collected else "never"
    cols = st.columns([3, 1])
    cols[0].caption(f"Searching **{count:,}** entry-level US jobs, last collected {when}.")
    if stale:
        cols[0].caption(":orange[These jobs are more than a day old.] Searching still works on them.")
    if cols[1].button("Refresh jobs", help="Collect today's postings (a few minutes)"):
        refresh_jobs()
        st.rerun()


def show_match(rank, m):
    job = m.job
    with st.container(border=True):
        st.markdown(f"**{rank}. [{job['title']}]({job['url']})**  \n{job['company']} · {', '.join(job['locations'])}")
        st.markdown(f":{LABEL_COLOURS[m.label]}[**{m.label} match**] · you meet **{m.covered} of {m.total}** requirements")

        tags = []
        if job["remote"]:
            tags.append("🏠 Remote")
        if job["level"] == "not_stated":
            tags.append("❔ Level not stated")
        if job["internship"]:
            tags.append("🎓 Internship")
        if job["education"] == "required":
            tags.append("📜 Degree/licence required")
        elif job["education"] == "preferred":
            tags.append("📜 Degree preferred")
        if job["us_status"] == "unknown":
            tags.append("📍 Location not clear")
        if tags:
            st.caption(" · ".join(tags))

        with st.expander("Why this job?"):
            for requirement, resume_line, similarity in m.covered_lines:
                st.markdown(f"✅ {requirement}  \n<small>matched by your line: “{resume_line}”</small>", unsafe_allow_html=True)
            for requirement in m.missing_lines:
                st.markdown(f"➖ {requirement}")
        if m.other_postings:
            with st.expander(f"Also posted in {len(m.other_postings)} other location(s)"):
                for other in m.other_postings:
                    st.markdown(f"- [{', '.join(other['locations'])}]({other['url']})")


def main():
    st.title("📄 MatchMyResume")
    st.write("Upload your resume and see the entry-level jobs that fit it best, and why.")
    st.caption("🔒 Your resume is read on this computer only. It is never saved or sent anywhere.")

    service = get_service()
    show_status(service)

    source = st.radio("Resume", ["Upload my resume", "Try a sample resume"], horizontal=True, label_visibility="collapsed")
    pdf_bytes, name = None, None
    if source == "Upload my resume":
        upload = st.file_uploader("Your resume (PDF)", type=["pdf"])
        if upload is not None:
            pdf_bytes, name = upload.getvalue(), upload.name
    else:
        samples = sorted(path.name for path in SAMPLES.glob("*.pdf"))
        choice = st.selectbox("Sample resume (fictional people)", samples)
        if choice:
            pdf_bytes, name = (SAMPLES / choice).read_bytes(), choice

    state_names = {code: name.title() for code, name in STATES.items()}
    state = st.selectbox(
        "Where do you want to work?",
        [ANYWHERE] + sorted(STATES, key=lambda code: state_names[code]),
        format_func=lambda code: code if code == ANYWHERE else f"{state_names[code]} (+ remote jobs)",
    )

    how_many = st.select_slider("How many results?", options=[5, 10, 20], value=TOP_N)

    if st.button("Find my matches", type="primary", disabled=pdf_bytes is None):
        with st.spinner("Reading your resume and comparing it with every job…"):
            try:
                result = service.search(pdf_bytes, state=None if state == ANYWHERE else state, top_n=how_many)
            except ResumeError as error:
                st.error(str(error))
                return
            except NoJobsError as error:
                st.error(str(error))
                return

        if not result.matches:
            tip = " Try choosing “Anywhere in the US”." if state != ANYWHERE else ""
            st.info(f"No matching jobs found among {result.jobs_searched:,} jobs.{tip}")
        else:
            st.subheader(f"Your top {len(result.matches)} matches")
            st.caption(f"From {result.jobs_searched:,} jobs, for {name}. Strong = 60%+ of a job's requirements covered.")
            for rank, m in enumerate(result.matches, 1):
                show_match(rank, m)

        with st.expander("What we read from your resume"):
            st.caption("Contact details were removed before matching. Each line below was compared with every job's requirements.")
            for line in result.resume_lines:
                st.markdown(f"- {line}")


main()
