"""
Offline test - needs no API key.
Uses a fake rewriter to check that only normal paragraphs change and that
images, tables, captions, links, headings and references stay untouched.

Run:  python samples/make_sample.py   then   python test_pipeline.py
"""

import os

from docx import Document

from docx_processor import humanize_docx

HERE = os.path.dirname(os.path.abspath(__file__))
INPUT = os.path.join(HERE, "samples", "sample_report.docx")
OUTPUT = os.path.join(HERE, "samples", "sample_report_fake_humanized.docx")


def fake_rewriter(paragraphs):
    return ["[REWRITTEN] " + p for p in paragraphs]


def count_images(doc):
    return len(doc.element.body.xpath(".//*[local-name()='drawing']"))


def main():
    before = Document(INPUT)
    summary = humanize_docx(INPUT, OUTPUT, fake_rewriter)
    after = Document(OUTPUT)
    print("Summary:", summary)

    assert count_images(before) == count_images(after), "images changed!"
    assert len(before.inline_shapes) == len(after.inline_shapes), "inline images changed!"
    assert before.tables[0].cell(1, 1).text == after.tables[0].cell(1, 1).text, "table changed!"

    for old, new in zip(before.paragraphs, after.paragraphs):
        changed = old.text != new.text
        label = "CHANGED" if changed else "kept   "
        print(f"{label} | {old.style.name:<10} | {old.text[:60]!r}")

        if changed:
            assert new.text.startswith("[REWRITTEN]")
            assert old.style.name not in ("Title", "Heading 1", "Caption")
            assert not old.text.startswith("[1]"), "reference was changed!"

    assert summary["changed"] == 4, f"expected 4 changed paragraphs, got {summary['changed']}"
    print("\nAll checks passed. Images:", count_images(after))


if __name__ == "__main__":
    main()
