"""
Stage 1 - PDF extraction.

Extracts Telugu text from the source PDF using poppler's `pdftotext`
command-line tool, called via subprocess.

WHY pdftotext AND NOT a pip-only library (pdfplumber / PyMuPDF / pypdf)?
During development we compared all of them on this exact document and
only pdftotext rendered Telugu correctly. The others reordered or
duplicated vowel signs and conjunct consonants (a known issue with
pdfminer/MuPDF's handling of complex-script glyph reordering), for example
turning "బాల కాండము" into "బాల కాిండము" or "నిర్వహించి" into
"నిర్వహింహించి". Since translation accuracy is the whole point of this
assignment, we standardize on the extractor that's actually faithful to
the source, even though it requires a one-time system package install
(see README.md).

Output: a JSON file with the full extracted text plus a page-boundary
index, so later stages can report which PDF pages a given chapter came
from.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from dataclasses import dataclass, asdict
from pathlib import Path

FORM_FEED = "\f"


@dataclass
class ExtractedDocument:
    source_pdf: str
    full_text: str
    page_count: int
    # line_index -> 1-based page number, for every line in full_text.split("\n")
    line_page_map: list[int]

    def to_json_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_json_dict(d: dict) -> "ExtractedDocument":
        return ExtractedDocument(**d)


def _check_pdftotext_available() -> None:
    if shutil.which("pdftotext") is None:
        raise RuntimeError(
            "pdftotext was not found on your PATH. This pipeline requires "
            "poppler-utils for accurate Telugu text extraction.\n"
            "Install it with:\n"
            "  macOS:   brew install poppler\n"
            "  Ubuntu:  sudo apt-get install poppler-utils\n"
            "  Windows: download poppler for Windows and add its bin/ "
            "folder to PATH (see README.md for a link).\n"
            "Then verify with: pdftotext -v"
        )


def extract_pdf_text(pdf_path: Path) -> ExtractedDocument:
    """
    Run pdftotext on the whole PDF with layout preservation, then build a
    line -> page-number map using the form-feed characters pdftotext
    inserts between pages.
    """
    _check_pdftotext_available()

    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found at: {pdf_path}")

    result = subprocess.run(
        ["pdftotext", "-layout", str(pdf_path), "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"pdftotext failed (exit code {result.returncode}):\n{result.stderr}"
        )

    full_text = result.stdout
    lines = full_text.split("\n")

    # pdftotext inserts a form-feed character at the end of each page's
    # text. We track cumulative form-feed count to assign a page number
    # to every line.
    line_page_map: list[int] = []
    current_page = 1
    for line in lines:
        ff_count_in_line = line.count(FORM_FEED)
        # If the line itself starts a new page (form feed at line start,
        # which is how pdftotext emits it), bump the page number before
        # recording, since the rest of this line belongs to the new page.
        if FORM_FEED in line:
            current_page += ff_count_in_line
        line_page_map.append(current_page)

    page_count = current_page

    return ExtractedDocument(
        source_pdf=str(pdf_path),
        full_text=full_text,
        page_count=page_count,
        line_page_map=line_page_map,
    )


def save_extracted_document(doc: ExtractedDocument, out_path: Path) -> None:
    out_path.write_text(
        json.dumps(doc.to_json_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_extracted_document(in_path: Path) -> ExtractedDocument:
    data = json.loads(in_path.read_text(encoding="utf-8"))
    return ExtractedDocument.from_json_dict(data)


def run(pdf_path: Path, out_path: Path, force: bool = False) -> ExtractedDocument:
    if out_path.exists() and not force:
        print(f"[extract] Using cached extraction at {out_path}")
        return load_extracted_document(out_path)

    print(f"[extract] Running pdftotext on {pdf_path} ...")
    doc = extract_pdf_text(pdf_path)
    save_extracted_document(doc, out_path)
    print(f"[extract] Extracted {doc.page_count} pages -> {out_path}")
    return doc


if __name__ == "__main__":
    # Allows quick manual testing: python -m src.pdf_extract path/to.pdf
    if len(sys.argv) < 2:
        print("Usage: python -m src.pdf_extract <pdf_path> [out_path]")
        sys.exit(1)
    pdf_arg = Path(sys.argv[1])
    out_arg = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("full_text.json")
    run(pdf_arg, out_arg, force=True)
