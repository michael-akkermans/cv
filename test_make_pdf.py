"""Tests for make_pdf.py; the pdf is really rendered with Chromium."""

import base64
import subprocess

import pytest

from cv import make_pdf

MARKDOWN = """# Jan Jansen

Engineer

Breda | jan@example.nl

## Profiel

Ik bouw dingen.

## Werkervaring

### Engineer | Bedrijf, Breda | 2020 – heden

Inleiding.

- Iets gebouwd

### Beheerder | Ander Bedrijf, Almere | 2010 – 2020

- Iets beheerd

## Eigen projecten

- Hobby
"""

CSS = "@page { size: A4; margin: 20mm; } body { font: 12pt serif; }"


def test_embed_fonts_replaces_url_by_data_uri(tmp_path):
    (tmp_path / "fonts").mkdir()
    (tmp_path / "fonts" / "a.woff2").write_bytes(b"inhoud")
    css = "src: url(fonts/a.woff2) format('woff2'); background: url(plaatje.png);"
    expected = base64.b64encode(b"inhoud").decode()
    assert make_pdf.embed_fonts(css, tmp_path) == (
        f"src: url(data:font/woff2;base64,{expected}) format('woff2'); "
        "background: url(plaatje.png);"
    )


def test_build_header_splits_contact_over_lines():
    header = "<h1>Jan</h1>\n<p>Engineer</p>\n<p>Breda | jan@example.nl | site.nl</p>\n"
    assert make_pdf.build_header(header) == (
        "<header><h1>Jan</h1>"
        '<p class="functie">Engineer</p>'
        '<p class="contact">Breda\njan@example.nl\nsite.nl</p></header>'
    )


def test_build_header_refuses_incomplete_header():
    with pytest.raises(ValueError, match="name, role and contact line"):
        make_pdf.build_header("<h1>Jan</h1>\n<p>Engineer</p>\n")


def test_format_jobs_makes_an_article_per_job():
    section = (
        "<h2>Werk</h2>\n"
        "<h3>Rol | Bedrijf | 2020</h3>\n<p>Tekst</p>\n"
        "<h3>Oud | Ander | 2010</h3>\n"
    )
    assert make_pdf.format_jobs(section) == (
        "<h2>Werk</h2>\n"
        '<article><h3><span class="titel">Rol</span> '
        '<span class="bedrijf">Bedrijf</span> '
        '<span class="datum">2020</span></h3>\n<p>Tekst</p>\n</article>'
        '<article><h3><span class="titel">Oud</span> '
        '<span class="bedrijf">Ander</span> '
        '<span class="datum">2010</span></h3>\n</article>'
    )


def test_format_jobs_keeps_a_section_without_jobs():
    section = "<h2>Talen</h2>\n<ul>\n<li>Nederlands</li>\n</ul>\n"
    assert make_pdf.format_jobs(section) == section


def test_build_body_names_the_class_after_the_first_word():
    body = make_pdf.build_body(MARKDOWN)
    assert body.startswith('<div class="pagina"><header><h1>Jan Jansen</h1>')
    assert body.endswith("</section></div>")
    assert '<section class="profiel"><h2>Profiel</h2>' in body
    assert '<section class="werkervaring"><h2>Werkervaring</h2>' in body
    assert '<section class="eigen"><h2>Eigen projecten</h2>' in body
    assert body.count("<article>") == 2


def test_build_body_refuses_a_section_title_without_a_word():
    with pytest.raises(ValueError, match="section title"):
        make_pdf.build_body(MARKDOWN + "\n## (leeg)\n")


def test_build_html_sets_language_title_style_and_body():
    document = make_pdf.build_html("<p>Body</p>", "p { color: red }")
    assert document == (
        '<!doctype html><html lang="nl"><head><meta charset="utf-8">'
        "<title>Cv Michael Akkermans</title><style>p { color: red }</style></head>"
        "<body><p>Body</p></body></html>"
    )


def test_written_pdf_can_be_read_back(tmp_path):
    target = tmp_path / "uit.pdf"
    make_pdf.write_pdf(make_pdf.build_html("<p>Hallo Wereld</p>", CSS), target)
    assert target.read_bytes().startswith(b"%PDF")
    assert "Hallo Wereld" in make_pdf.read_pdf(target)


def test_write_pdf_follows_page_size_and_background_of_the_css(tmp_path):
    target = tmp_path / "uit.pdf"
    css = "@page { size: A5; margin: 0; } body { background: #000; margin: 0; }"
    document = make_pdf.build_html('<div style="height:100mm">x</div>', css)
    make_pdf.write_pdf(document, target)
    data = target.read_bytes()
    assert b"/MediaBox [0 0 420 " in data
    assert b"/StructTreeRoot" in data
    pixels = subprocess.run(  # noqa: S603 -- fixed command, no shell
        ["pdftoppm", "-r", "10", str(target)],  # noqa: S607 -- pdftoppm from PATH
        capture_output=True,
        check=True,
    ).stdout
    assert pixels.startswith(b"P6\n59 83\n255\n\x00\x00\x00")


def test_read_pdf_fails_on_a_broken_file(tmp_path):
    broken = tmp_path / "kapot.pdf"
    broken.write_bytes(b"geen pdf")
    with pytest.raises(Exception, match="pdftotext"):
        make_pdf.read_pdf(broken)


def test_split_words_splits_on_whitespace_and_hyphen():
    assert make_pdf.split_words(" AI-\nagents  en\n(2013-2015) ") == {
        "AI",
        "agents",
        "en",
        "(2013",
        "2015)",
    }


def test_split_words_normalizes_ligatures():
    assert make_pdf.split_words("ﬁles") == {"files"}


def test_missing_words_finds_a_broken_word():
    body = "<h2>Werkervaring</h2><p>Jira &amp; Confluence</p>"
    assert make_pdf.missing_words(body, "WERKERVARI NG Jira & Confluence") == [
        "Werkervaring"
    ]


def test_missing_words_are_sorted():
    assert make_pdf.missing_words("<p>zebra aap</p>", "") == ["aap", "zebra"]


def test_missing_words_is_empty_when_all_are_there():
    assert make_pdf.missing_words("<p>Jira</p>", "Jira") == []


def test_maximum_is_two_pages():
    assert make_pdf.MAX_PAGES == 2


def test_count_pages():
    assert make_pdf.count_pages("een\ftwee\f") == 2


@pytest.fixture
def cv_files(tmp_path, monkeypatch):
    """Point the script at a small cv; return the stylesheet and the pdf."""
    source, style, target = (tmp_path / n for n in ("cv.md", "stijl.css", "uit.pdf"))
    source.write_text(MARKDOWN, encoding="utf-8")
    style.write_text(CSS, encoding="utf-8")
    monkeypatch.setattr(make_pdf, "SOURCE", source)
    monkeypatch.setattr(make_pdf, "STYLE", style)
    monkeypatch.setattr(make_pdf, "TARGET", target)
    return style, target


def test_main_succeeds_and_reports_the_pages(cv_files, capsys):
    assert make_pdf.main() == 0
    assert capsys.readouterr().out == "uit.pdf: 1 pagina's, alle woorden leesbaar.\n"


def test_main_accepts_exactly_the_maximum(cv_files, monkeypatch):
    monkeypatch.setattr(make_pdf, "MAX_PAGES", 1)
    assert make_pdf.main() == 0


def test_main_refuses_a_cv_that_is_too_long(cv_files, monkeypatch, capsys):
    monkeypatch.setattr(make_pdf, "MAX_PAGES", 0)
    assert make_pdf.main() == 1
    output = capsys.readouterr()
    assert "too long: 1 pages, maximum 0" in output.err
    assert output.out == ""


def test_main_refuses_unreadable_words(cv_files, capsys):
    style, _ = cv_files
    style.write_text(CSS + "h2 { letter-spacing: 3em; }", encoding="utf-8")
    assert make_pdf.main() == 1
    output = capsys.readouterr()
    assert "not readable in one piece: " in output.err
    assert "Werkervaring" in output.err
    assert output.out == ""


def test_real_cv_fits_on_two_pages(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(make_pdf, "TARGET", tmp_path / "cv.pdf")
    assert make_pdf.main() == 0
    assert "alle woorden leesbaar" in capsys.readouterr().out
