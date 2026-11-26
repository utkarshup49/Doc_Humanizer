"""
Doc Humanizer - web app.
Upload a PDF or Word report, get back the same report with only the body
text rewritten. Images, tables, headings, captions and references stay as they are.

Run:  streamlit run app.py
"""

import os
import tempfile

import streamlit as st

from converter import docx_to_pdf, pdf_to_docx
from docx_processor import humanize_docx
from humanizer import DEFAULT_MODEL, humanize_batch, load_api_key


def get_saved_key():
    """Key from .env / environment, or from Streamlit Cloud secrets."""
    key = load_api_key()
    if key:
        return key
    try:
        return st.secrets.get("GROQ_API_KEY", "")
    except Exception:
        return ""


st.set_page_config(page_title="Doc Humanizer", page_icon="📝")
st.title("📝 Doc Humanizer")
st.write(
    "Upload your report. Only the normal paragraphs get rewritten. "
    "Images, diagrams, tables, headings, captions and references stay untouched."
)

# ---------- Settings ----------
with st.sidebar:
    st.header("Settings")
    saved_key = get_saved_key()
    api_key = st.text_input(
        "Groq API key",
        value=saved_key,
        type="password",
        help="Free key from console.groq.com -> API Keys",
    )
    model = st.text_input("Model", value=DEFAULT_MODEL, help="Any chat model listed in your Groq console")
    passes = st.radio(
        "Rewrite passes",
        [1, 2],
        index=1,
        horizontal=True,
        help="Pass 2 roughens the word choice. Lower AI score, but uses twice the free tokens.",
    )
    st.caption("Tip: Word files keep formatting perfectly. PDFs work too, but the layout may shift a little.")

# ---------- Upload ----------
uploaded = st.file_uploader("Upload your report", type=["docx", "pdf"])
output_choice = st.radio("Download as", ["Word", "PDF", "Both"], horizontal=True)

if uploaded and st.button("Humanize", type="primary"):
    if not api_key:
        st.error("Add your Groq API key in the sidebar first.")
        st.stop()

    work_dir = tempfile.mkdtemp()
    base_name = os.path.splitext(uploaded.name)[0]
    input_path = os.path.join(work_dir, uploaded.name)
    with open(input_path, "wb") as f:
        f.write(uploaded.getbuffer())

    # 1. PDF -> Word, if needed
    if uploaded.name.lower().endswith(".pdf"):
        with st.spinner("Converting PDF to Word..."):
            docx_input = os.path.join(work_dir, base_name + "_converted.docx")
            pdf_to_docx(input_path, docx_input)
    else:
        docx_input = input_path

    # 2. Rewrite the text
    progress = st.progress(0.0, text="Starting...")

    def show_progress(done, total):
        progress.progress(done / total, text=f"Rewriting batch {done} of {total}")

    def rewrite(paragraphs):
        return humanize_batch(paragraphs, api_key, model, passes)

    docx_output = os.path.join(work_dir, base_name + "_humanized.docx")
    try:
        summary = humanize_docx(docx_input, docx_output, rewrite, show_progress)
    except Exception as error:
        st.error(f"Something went wrong: {error}")
        st.stop()
    progress.progress(1.0, text="Done")

    # 3. Word -> PDF, if asked
    results = {"summary": summary, "files": []}
    if output_choice in ["Word", "Both"]:
        with open(docx_output, "rb") as f:
            results["files"].append((base_name + "_humanized.docx", f.read()))
    if output_choice in ["PDF", "Both"]:
        pdf_output = os.path.join(work_dir, base_name + "_humanized.pdf")
        try:
            with st.spinner("Making the PDF..."):
                docx_to_pdf(docx_output, pdf_output)
            with open(pdf_output, "rb") as f:
                results["files"].append((base_name + "_humanized.pdf", f.read()))
        except Exception as error:
            st.warning(f"Could not make the PDF ({error}). Download the Word file instead.")
            if output_choice == "PDF":
                with open(docx_output, "rb") as f:
                    results["files"].append((base_name + "_humanized.docx", f.read()))

    # Keep results so download buttons survive the page refresh
    st.session_state["results"] = results

# ---------- Results ----------
if "results" in st.session_state:
    summary = st.session_state["results"]["summary"]
    st.success(
        f"Rewrote {summary['changed']} of {summary['selected']} text paragraphs "
        f"({summary['total_paragraphs']} paragraphs in the file in total)."
    )
    if summary.get("failed_batches"):
        st.warning(
            f"{summary['failed_batches']} batch(es) could not reach Groq and kept their original text. "
            "Upload the downloaded file again to rewrite just those parts."
        )
    if summary["changed"] < summary["selected"]:
        st.caption("Paragraphs whose rewrite lost a number or citation were kept as the original.")

    for file_name, data in st.session_state["results"]["files"]:
        if file_name.endswith(".pdf"):
            mime = "application/pdf"
        else:
            mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        st.download_button(f"Download {file_name}", data, file_name=file_name, mime=mime)
