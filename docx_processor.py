"""
Finds the normal text paragraphs in a Word file, sends them to the rewriter
in small batches, and puts the new text back.

Everything else is left exactly as it was: images, diagrams, tables,
headings, captions, equations, links, the table of contents and references.
"""

from docx import Document

MIN_WORDS = 25          # shorter paragraphs are skipped (titles, labels, one-liners)
MAX_BATCH_WORDS = 350   # words sent to the rewriter in one request
MAX_BATCH_PARAGRAPHS = 3

SKIP_STYLE_WORDS = ["heading", "title", "caption", "toc", "code", "quote"]
SKIP_STARTS = ["figure", "fig.", "fig ", "table", "source:", "eq.", "equation"]
REFERENCE_HEADINGS = ["references", "reference", "bibliography", "works cited", "citations"]

# XML parts that mean "do not touch this paragraph"
UNSAFE_PARTS = [
    "oMath",              # equations
    "hyperlink",          # links
    "fldChar", "fldSimple", "instrText",   # fields: page numbers, cross-references, TOC
    "footnoteReference", "endnoteReference",
    "txbxContent",        # text boxes
]

# XML parts inside a run that hold a picture or object
PICTURE_PARTS = ["drawing", "pict", "object"]


def has_part(element, part_names):
    """True if the XML element contains any child with one of these tag names."""
    for name in part_names:
        if element.xpath(f".//*[local-name()='{name}']"):
            return True
    return False


def looks_like_code(text):
    symbols = sum(text.count(c) for c in "{};=<>()[]_#")
    return symbols > len(text) * 0.05


def is_reference_heading(paragraph):
    text = paragraph.text.strip().lower().rstrip(":")
    # also catches "7. References" or "Chapter 8 References"
    return any(text == h or text.endswith(" " + h) for h in REFERENCE_HEADINGS)


def should_humanize(paragraph):
    text = paragraph.text.strip()

    if len(text.split()) < MIN_WORDS:
        return False

    style_name = (paragraph.style.name or "").lower() if paragraph.style is not None else ""
    if any(word in style_name for word in SKIP_STYLE_WORDS):
        return False

    if any(text.lower().startswith(start) for start in SKIP_STARTS):
        return False

    if has_part(paragraph._p, UNSAFE_PARTS):
        return False

    if looks_like_code(text):
        return False

    # Safety check: the visible text must come only from simple runs we can edit
    run_text = "".join(run.text for run in paragraph.runs)
    if run_text.strip() != text:
        return False

    return True


def find_paragraphs(doc):
    """Return the list of body paragraphs that are safe to rewrite."""
    targets = []
    in_references = False
    for paragraph in doc.paragraphs:
        if is_reference_heading(paragraph):
            in_references = True
        if in_references:
            continue
        if should_humanize(paragraph):
            targets.append(paragraph)
    return targets


def make_batches(paragraphs):
    """Group paragraphs into small batches so each request stays small."""
    batches = []
    current = []
    current_words = 0
    for paragraph in paragraphs:
        words = len(paragraph.text.split())
        too_big = current_words + words > MAX_BATCH_WORDS
        too_many = len(current) >= MAX_BATCH_PARAGRAPHS
        if current and (too_big or too_many):
            batches.append(current)
            current = []
            current_words = 0
        current.append(paragraph)
        current_words += words
    if current:
        batches.append(current)
    return batches


def replace_paragraph_text(paragraph, new_text):
    """
    Put new text into the paragraph but keep its look (font, size, style).
    Runs that hold a picture are never touched.
    """
    text_runs = []
    for run in paragraph.runs:
        if has_part(run._r, PICTURE_PARTS):
            continue
        if run.text:
            text_runs.append(run)

    if not text_runs:
        return

    # The first run keeps its formatting and gets all the new text
    text_runs[0].text = new_text
    for run in text_runs[1:]:
        run.text = ""


def humanize_docx(input_path, output_path, rewrite_function, progress_callback=None):
    """
    rewrite_function: takes a list of strings, returns a list of the same length.
    progress_callback: optional, called as progress_callback(done_batches, total_batches).
    Returns a small summary dictionary.
    """
    doc = Document(input_path)
    targets = find_paragraphs(doc)
    batches = make_batches(targets)

    changed = 0
    for i, batch in enumerate(batches, start=1):
        originals = [p.text.strip() for p in batch]
        new_texts = rewrite_function(originals)

        for paragraph, original, new_text in zip(batch, originals, new_texts):
            if new_text and new_text != original:
                replace_paragraph_text(paragraph, new_text)
                changed += 1

        if progress_callback:
            progress_callback(i, len(batches))

    doc.save(output_path)

    return {
        "total_paragraphs": len(doc.paragraphs),
        "selected": len(targets),
        "changed": changed,
        "batches": len(batches),
    }
