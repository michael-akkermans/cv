"""Build a pdf from README.md, the cv in markdown, and check it.

Usage, from the repo root of ~/os: uv run cv/make_pdf.py

The pdf may have at most MAX_PAGES pages, and every word of the cv must be readable in one piece
from the pdf; otherwise the script exits with 1.
"""

import base64
import html
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

from markdown_it import MarkdownIt
from playwright.sync_api import sync_playwright

CV_DIR = Path(__file__).parent
SOURCE = CV_DIR / "README.md"
STYLE = CV_DIR / "stijl.css"
TARGET = CV_DIR / "Michael-Akkermans-cv.pdf"
MAX_PAGES = 2


def embed_fonts(css: str, base: Path) -> str:
    """Replace every url(fonts/...) by a data URI, so that the html stands on its own.

    Args:
        css: Stylesheet.
        base: Directory that holds `fonts/`.

    Returns:
        The stylesheet with embedded fonts.
    """

    def data_uri(match: re.Match[str]) -> str:
        data = (base / match.group(1)).read_bytes()
        return f"url(data:font/woff2;base64,{base64.b64encode(data).decode()})"

    return re.sub(r"url\((fonts/[^)]+)\)", data_uri, css)


def build_header(header_html: str) -> str:
    """Build the header from the first three blocks: name, role and contact line.

    Args:
        header_html: Html before the first section.

    Returns:
        The header element.

    Raises:
        ValueError: When one of the three blocks is missing.
    """
    match = re.match(
        r"<h1>(.*?)</h1>\s*<p>(.*?)</p>\s*<p>(.*?)</p>", header_html, re.DOTALL
    )
    if match is None:
        raise ValueError("the cv does not start with name, role and contact line")
    name, role, contact = match.groups()
    contact = contact.replace(" | ", "\n")
    return (
        f"<header><h1>{name}</h1>"
        f'<p class="functie">{role}</p>'
        f'<p class="contact">{contact}</p></header>'
    )


def format_jobs(section: str) -> str:
    """Put every job in its own article, with title, company and date apart.

    Args:
        section: Html of one section.

    Returns:
        The section with an article per job.
    """
    section = re.sub(
        r"<h3>(.*?) \| (.*?) \| (.*?)</h3>",
        r'<h3><span class="titel">\1</span> <span class="bedrijf">\2</span> '
        r'<span class="datum">\3</span></h3>',
        section,
    )
    intro, *jobs = re.split(r"(?=<h3>)", section)
    return intro + "".join(f"<article>{job}</article>" for job in jobs)


def build_body(markdown: str) -> str:
    """Convert the markdown to the body, with a section per h2.

    Args:
        markdown: The cv.

    Returns:
        The html for the body.

    Raises:
        ValueError: When the header is incomplete or a section title starts without a word.
    """
    header, *sections = re.split(r"(?=<h2>)", MarkdownIt().render(markdown))
    parts = [build_header(header)]
    for section in sections:
        match = re.match(r"<h2>(\w+)", section)
        if match is None:
            raise ValueError("a section title does not start with a word")
        css_class = match.group(1).lower()
        parts.append(f'<section class="{css_class}">{format_jobs(section)}</section>')
    return f'<div class="pagina">{"".join(parts)}</div>'


def build_html(body: str, css: str) -> str:
    """Build the complete html document.

    Args:
        body: Html for the body.
        css: Stylesheet.

    Returns:
        The document.
    """
    return (
        '<!doctype html><html lang="nl"><head><meta charset="utf-8">'
        f"<title>Cv Michael Akkermans</title><style>{css}</style></head>"
        f"<body>{body}</body></html>"
    )


def write_pdf(document: str, target: Path) -> None:
    """Render an html document to a pdf with Chromium.

    Args:
        document: Html document.
        target: Pdf file to write.
    """
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.set_content(document, wait_until="load")
        page.evaluate("document.fonts.ready")
        page.pdf(
            path=str(target),
            prefer_css_page_size=True,
            print_background=True,
            tagged=True,
        )
        browser.close()


def read_pdf(pdf: Path) -> str:
    """Read the text from a pdf, the way software of a recruiter does.

    Args:
        pdf: Pdf file.

    Returns:
        The text.

    Raises:
        subprocess.CalledProcessError: When pdftotext cannot read the file.
    """
    result = subprocess.run(  # noqa: S603 -- fixed command, no shell
        ["pdftotext", str(pdf), "-"],  # noqa: S607 -- pdftotext from PATH
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def split_words(text: str) -> set[str]:
    """Return the words; hyphens separate too, because the pdf breaks lines there.

    Args:
        text: Text to split.

    Returns:
        The words, with ligatures normalized.
    """
    return set(re.split(r"[\s-]+", unicodedata.normalize("NFKC", text))) - {""}


def missing_words(body: str, pdf_text: str) -> list[str]:
    """Return the words of the body that are not in one piece in the pdf.

    Args:
        body: Html for the body.
        pdf_text: Text of the pdf.

    Returns:
        The words, sorted.
    """
    without_tags = html.unescape(re.sub(r"<[^>]+>", " ", body))
    return sorted(split_words(without_tags) - split_words(pdf_text))


def count_pages(pdf_text: str) -> int:
    """Count the pages: pdftotext ends every page with a form feed.

    Args:
        pdf_text: Text of the pdf.

    Returns:
        The number of pages.
    """
    return pdf_text.count("\f")


def main() -> int:
    """Build the pdf and check it.

    Returns:
        0 when the pdf meets the requirements, otherwise 1.
    """
    body = build_body(SOURCE.read_text(encoding="utf-8"))
    css = embed_fonts(STYLE.read_text(encoding="utf-8"), STYLE.parent)
    write_pdf(build_html(body, css), TARGET)

    pdf_text = read_pdf(TARGET)
    pages = count_pages(pdf_text)
    missing = missing_words(body, pdf_text)
    if pages > MAX_PAGES:
        sys.stderr.write(f"ERROR: too long: {pages} pages, maximum {MAX_PAGES}\n")
    if missing:
        sys.stderr.write(f"ERROR: not readable in one piece: {', '.join(missing)}\n")
    if pages > MAX_PAGES or missing:
        return 1
    sys.stdout.write(f"{TARGET.name}: {pages} pagina's, alle woorden leesbaar.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
