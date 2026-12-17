#!/usr/bin/env python3
"""Render the French player documents to PDF — one command, Python stdlib only.

    python3 extra/docs-fr/render.py                 # every document here -> build/*.pdf
    python3 extra/docs-fr/render.py fiche-operateur.md
    python3 extra/docs-fr/render.py --html          # HTML only, no browser needed

Markdown -> HTML here (the small subset these documents use), HTML -> PDF by a
Chromium-family browser in headless mode (`--print-to-pdf`). `CHROME=/path` picks
the browser; otherwise PATH, then Playwright's cache. Each document's opening
blockquote (its source cartouche) stays out of the output. PDFs are build output:
`build/` is gitignored, never commit them.
"""
import argparse
import glob
import html
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
CSS = HERE / 'print.css'
# Documents whose contract is a single A4 page: exceeding it fails the render.
ONE_PAGE = {'fiche-operateur'}

LIST_ITEM = re.compile(r'( *)- (.*)')
HEADING = re.compile(r'(#{1,3}) (.*)')
BLOCK_START = re.compile(r'(#{1,3} |\||- |```|>)')


def inline(text):
    """Code spans first (kept literal), then escape, then **bold** and *italic*."""
    codes = []

    def keep(m):
        codes.append('<code>' + html.escape(m.group(1)) + '</code>')
        return '\x00%d\x00' % (len(codes) - 1)

    text = re.sub(r'`([^`]+)`', keep, text)
    text = html.escape(text, quote=False)
    text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text)
    text = re.sub(r'(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])', r'<i>\1</i>', text)
    return re.sub('\x00(\\d+)\x00', lambda m: codes[int(m.group(1))], text)


def split_row(row):
    """Cells of one `| a | b |` row; a `|` inside a code span is not a boundary."""
    cells, cur, in_code = [], [], False
    for ch in row.strip().strip('|'):
        if ch == '`':
            in_code = not in_code
        if ch == '|' and not in_code:
            cells.append(''.join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    cells.append(''.join(cur).strip())
    return cells


def render_list(items):
    out, depth = [], -1
    for level, text in items:
        while depth < level:
            out.append('<ul>')
            depth += 1
        while depth > level:
            out.append('</ul>')
            depth -= 1
        out.append('<li>' + inline(text) + '</li>')
    while depth >= 0:
        out.append('</ul>')
        depth -= 1
    return '\n'.join(out)


def md_to_body(text):
    src = text.splitlines()
    body, i, n = [], 0, len(src)
    while i < n:
        line = src[i]
        if line.startswith('>'):                       # source cartouche: not printed
            i += 1
            continue
        if line.startswith('```'):
            j, code = i + 1, []
            while j < n and not src[j].startswith('```'):
                code.append(src[j])
                j += 1
            body.append('<pre>' + html.escape('\n'.join(code)) + '</pre>')
            i = j + 1
            continue
        m = HEADING.match(line)
        if m:
            k = len(m.group(1))
            body.append('<h%d>%s</h%d>' % (k, inline(m.group(2)), k))
            i += 1
            continue
        if line.startswith('|'):
            rows = []
            while i < n and src[i].startswith('|'):
                rows.append(split_row(src[i]))
                i += 1
            out = ['<table><tr>' + ''.join('<th>%s</th>' % inline(c) for c in rows[0]) + '</tr>']
            for r in rows[2:]:                         # rows[1] is the |---| separator
                out.append('<tr>' + ''.join('<td>%s</td>' % inline(c) for c in r) + '</tr>')
            body.append('\n'.join(out) + '</table>')
            continue
        if LIST_ITEM.match(line):
            items = []
            while i < n:
                m = LIST_ITEM.match(src[i])
                if m:
                    items.append([len(m.group(1)) // 2, m.group(2)])
                elif src[i].startswith('  ') and src[i].strip() and items:
                    items[-1][1] += ' ' + src[i].strip()   # wrapped continuation line
                else:
                    break
                i += 1
            body.append(render_list(items))
            continue
        if not line.strip():
            i += 1
            continue
        para = []
        while i < n and src[i].strip() and not BLOCK_START.match(src[i]):
            para.append(src[i].strip())
            i += 1
        body.append('<p>' + inline(' '.join(para)) + '</p>')
    return '\n'.join(body)


def md_to_html(text, css=''):
    return ('<!doctype html><html lang="fr"><head><meta charset="utf-8"><style>' + css
            + '</style></head><body>' + md_to_body(text) + '</body></html>\n')


def find_chrome():
    env = os.environ.get('CHROME')
    if env:
        return env
    for name in ('chrome-headless-shell', 'chromium', 'chromium-browser', 'google-chrome',
                 'google-chrome-stable', 'chrome'):
        path = shutil.which(name)
        if path:
            return path
    cache = os.path.expanduser('~/.cache/ms-playwright')
    for pattern in ('chromium_headless_shell-*/chrome-*/chrome-headless-shell',
                    'chromium_headless_shell-*/chrome-*/headless_shell',
                    'chromium-*/chrome-*/chrome'):
        found = sorted(glob.glob(os.path.join(cache, pattern)))
        if found:
            return found[-1]
    mac = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
    return mac if os.path.exists(mac) else None


def pdf_pages(path):
    return len(re.findall(rb'/Type\s*/Page(?![a-zA-Z])', path.read_bytes()))


def print_pdf(chrome, html_path, pdf_path):
    cmd = [chrome, '--headless', '--disable-gpu', '--no-pdf-header-footer',
           '--print-to-pdf-no-header', '--print-to-pdf=' + str(pdf_path)]
    if hasattr(os, 'geteuid') and os.geteuid() == 0:
        cmd.append('--no-sandbox')
    with tempfile.TemporaryDirectory() as profile:
        cmd += ['--user-data-dir=' + profile, html_path.as_uri()]
        try:
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=60)
        except subprocess.TimeoutExpired:
            # Seen on a display-less VM: Playwright's full Chrome hung in headless mode
            # where its chrome-headless-shell printed the same page in a second.
            sys.exit('%s hung printing %s — try CHROME=<chrome-headless-shell>'
                     % (chrome, html_path.name))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('docs', nargs='*', help='Markdown files (default: every document here)')
    ap.add_argument('--out', default=str(HERE / 'build'), help='output folder (default: build/)')
    ap.add_argument('--html', action='store_true', help='write HTML only, no browser')
    args = ap.parse_args(argv)

    docs = [pathlib.Path(d) if os.path.exists(d) else HERE / d for d in args.docs] or \
        sorted(p for p in HERE.glob('*.md') if p.name != 'README.md')
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    css = CSS.read_text(encoding='utf-8')

    chrome = None if args.html else find_chrome()
    if not args.html and not chrome:
        sys.exit('no Chromium-family browser found: install chromium, set CHROME=/path, '
                 'or use --html')

    status = 0
    for doc in docs:
        html_path = out / (doc.stem + '.html')
        html_path.write_text(md_to_html(doc.read_text(encoding='utf-8'), css), encoding='utf-8')
        if args.html:
            print(html_path)
            continue
        pdf_path = out / (doc.stem + '.pdf')
        print_pdf(chrome, html_path.resolve(), pdf_path.resolve())
        pages = pdf_pages(pdf_path)
        note = ''
        if doc.stem in ONE_PAGE and pages > 1:
            note, status = '  <- must hold ONE page: shorten it', 1
        print('%s  %d page%s%s' % (pdf_path, pages, 's' if pages > 1 else '', note))
    return status


if __name__ == '__main__':
    sys.exit(main())
