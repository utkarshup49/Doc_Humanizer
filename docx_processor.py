"""
Finds the normal text paragraphs in a Word file, sends them to the rewriter
in small batches, and puts the new text back.

Everything else is left exactly as it was: images, diagrams, tables,
headings, captions, equations, links, the table of contents and references.
"""

from docx import Document

MIN_WORDS = 12          # shorter paragraphs are skipped (titles, labels, one-liners)
MIN_TABLE_WORDS = 15    # table cells shorter than this are labels or numbers, so skipped
MAX_BATCH_WORDS = 350   # words sent to the rewriter in one request
MAX_BATCH_PARAGRAPHS = 3

SKIP_STYLE_WORDS = ["heading", "title", "caption", "toc", "code", "quote"]
SKIP_STARTS = ["figure", "fig.", "fig ", "table", "source:", "eq.", "equation", "keywords", "key words"]
REFERENCE_HEADINGS = ["references", "reference", "bibliography", "works cited", "citations"]
# Certificate, declaration etc. come before the abstract and must keep their official wording
START_HEADINGS = ["abstract"]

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


def looks_like_data(text):
    """Table cells full of numbers, formulas or symbols (specs, pseudocode) are not prose."""
    digits = sum(c.isdigit() for c in text)
    if digits > len(text) * 0.08:
        return True
    return any(symbol in text for symbol in "←→≥≤×∈∑πλ=")


def is_reference_heading(paragraph):
    text = paragraph.text.strip().lower().rstrip(":")
    # also catches "7. References" or "Chapter 8 References"
    return any(text == h or text.endswith(" " + h) for h in REFERENCE_HEADINGS)


def is_start_heading(paragraph):
    text = paragraph.text.strip().lower().rstrip(":")
    return len(text.split()) <= 3 and any(text.endswith(h) for h in START_HEADINGS)


def should_humanize(paragraph, min_words=MIN_WORDS):
    text = paragraph.text.strip()

    if len(text.split()) < min_words:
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

    # Manual line breaks mean a formatted block (address, pseudocode, list in a cell)
    if "\n" in text:
        return False

    # Safety check: the visible text must come only from simple runs we can edit
    run_text = "".join(run.text for run in paragraph.runs)
    if run_text.strip() != text:
        return False

    return True


def find_paragraphs(doc):
    """
    Return the paragraphs that are safe to rewrite, in document order.
    Looks at normal paragraphs and at text inside table cells.
    Skips everything before the Abstract (if the report has one) and after References.
    """
    has_abstract = any(is_start_heading(p) for p in doc.paragraphs)
    started = not has_abstract
    in_references = False

    targets = []
    seen = set()  # merged table cells show up more than once

    for block in doc.iter_inner_content():
        if hasattr(block, "rows"):  # it is a table
            if not started or in_references:
                continue
            for row in block.rows:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        if paragraph._p in seen:
                            continue
                        seen.add(paragraph._p)
                        if looks_like_data(paragraph.text):
                            continue
                        if should_humanize(paragraph, MIN_TABLE_WORDS):
                            targets.append(paragraph)
            continue

        paragraph = block
        if is_start_heading(paragraph):
            started = True
        if is_reference_heading(paragraph):
            in_references = True
        if started and not in_references and should_humanize(paragraph):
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

    # 1. Keep leading runs that the new text still starts with,
    #    e.g. a list number "2." or a bold title "Make revocation verifier-enforced."
    rest = new_text
    kept = 0
    for run in text_runs[:-1]:
        piece = run.text.strip()
        if piece and rest.lstrip().startswith(piece):
            rest = rest.lstrip()[len(piece):]
            kept += 1
        else:
            break

    # 2. The rest goes into the run that held most of the old text, so the
    #    paragraph keeps its normal body formatting (not a bold title's)
    remaining = text_runs[kept:]
    main_run = max(remaining, key=lambda run: len(run.text))
    if kept > 0 and not rest.startswith(" "):
        rest = " " + rest.lstrip()
    if kept == 0:
        rest = rest.strip()
    for run in remaining:
        run.text = rest if run is main_run else ""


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
    failed_batches = 0
    for i, batch in enumerate(batches, start=1):
        originals = [p.text.strip() for p in batch]
        try:
            new_texts = rewrite_function(originals)
        except Exception:
            # One bad batch must not throw away the whole document: keep its original text
            new_texts = originals
            failed_batches += 1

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
        "failed_batches": failed_batches,
    }
