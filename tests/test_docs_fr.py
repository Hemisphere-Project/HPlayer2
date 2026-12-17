"""extra/docs-fr: the French player documents render, and their renderer keeps its promises.

The PDFs themselves need a browser, so only the Markdown -> HTML half runs here: every document
has one title, its source cartouche stays out of the print, no Markdown is left raw, and no
unsettled ⟦à confirmer⟧ marker ships.
"""
import importlib.util
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOCS = ROOT / 'extra' / 'docs-fr'

_spec = importlib.util.spec_from_file_location('docs_fr_render', DOCS / 'render.py')
render = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(render)

DOCUMENTS = sorted(p for p in DOCS.glob('*.md') if p.name != 'README.md')


def test_both_documents_are_here():
    assert {p.stem for p in DOCUMENTS} >= {'fiche-operateur', 'documentation-technique'}


@pytest.mark.parametrize('doc', DOCUMENTS, ids=lambda p: p.stem)
def test_document_renders_clean(doc):
    text = doc.read_text(encoding='utf-8')
    out = render.md_to_html(text)
    assert '⟦' not in text
    assert out.count('<h1>') == 1
    assert 'cartouche' not in out                       # the opening blockquote is not printed
    visible = re.sub(r'<code>.*?</code>|<pre>.*?</pre>', '', out, flags=re.S)
    assert '**' not in visible and '`' not in visible   # no Markdown left raw
    assert '<table>' in out


def test_code_span_stays_literal_and_bold_renders():
    out = render.md_to_body('- `a**b**` puis **gras** et *italique*')
    assert '<code>a**b**</code>' in out
    assert '<b>gras</b>' in out and '<i>italique</i>' in out


def test_pipe_in_code_span_is_not_a_cell_boundary():
    out = render.md_to_body('| clé | valeurs |\n|---|---|\n| `a|b` | c |')
    assert '<td><code>a|b</code></td><td>c</td>' in out


def test_nested_list_and_wrapped_lines():
    out = render.md_to_body('- un\n  suite\n  - deux\n- trois')
    assert out == '<ul>\n<li>un suite</li>\n<ul>\n<li>deux</li>\n</ul>\n<li>trois</li>\n</ul>'


def test_html_is_escaped_outside_code():
    out = render.md_to_body('conduite <média>.dmx & `<média>.dmx`')
    assert '&lt;média&gt;.dmx &amp; <code>&lt;média&gt;.dmx</code>' in out


def test_chrome_env_wins(monkeypatch):
    monkeypatch.setenv('CHROME', '/opt/x/chrome')
    assert render.find_chrome() == '/opt/x/chrome'


def test_pdf_page_count_ignores_the_pages_node(tmp_path):
    pdf = tmp_path / 'x.pdf'
    pdf.write_bytes(b'<< /Type /Pages /Count 2 >> << /Type /Page >> << /Type/Page >>')
    assert render.pdf_pages(pdf) == 2
