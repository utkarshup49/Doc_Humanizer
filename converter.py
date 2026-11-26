"""
File conversions:
  PDF  -> Word  with pdf2docx (keeps images in place)
  Word -> PDF   with LibreOffice, or Microsoft Word on Windows as a backup
"""

import os
import shutil
import subprocess

WINDOWS_LIBREOFFICE_PATHS = [
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
]


def pdf_to_docx(pdf_path, docx_path):
    from pdf2docx import Converter  # imported here so Word-only use works without it

    converter = Converter(pdf_path)
    try:
        converter.convert(docx_path)
    finally:
        converter.close()


def find_libreoffice():
    for name in ["soffice", "libreoffice"]:
        path = shutil.which(name)
        if path:
            return path
    for path in WINDOWS_LIBREOFFICE_PATHS:
        if os.path.exists(path):
            return path
    return None


def docx_to_pdf(docx_path, pdf_path):
    out_dir = os.path.dirname(os.path.abspath(pdf_path))

    soffice = find_libreoffice()
    if soffice:
        subprocess.run(
            [soffice, "--headless", "--convert-to", "pdf", "--outdir", out_dir, docx_path],
            check=True,
            capture_output=True,
            timeout=300,
        )
        made = os.path.join(out_dir, os.path.splitext(os.path.basename(docx_path))[0] + ".pdf")
        if made != os.path.abspath(pdf_path):
            shutil.move(made, pdf_path)
        return

    # Backup for Windows laptops that have Microsoft Word installed
    try:
        from docx2pdf import convert
    except ImportError:
        raise RuntimeError(
            "PDF output needs LibreOffice (free: libreoffice.org) "
            "or Microsoft Word with 'pip install docx2pdf'. Word output still works."
        )
    convert(docx_path, pdf_path)
