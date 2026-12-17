#!/usr/bin/env python3
"""Render the French player documents to PDF — one command, Python stdlib only.

    python3 extra/docs-fr/render.py                 # every document here -> build/*.pdf
    python3 extra/docs-fr/render.py fiche-operateur.md
    python3 extra/docs-fr/render.py --html          # HTML only, no browser needed

Markdown -> HTML here (the small subset these documents use), HTML -> PDF by a
Chromium-family browser in headless mode (`--print-to-pdf`). `CHROME=/path` picks
the browser; otherwise PATH, then Playwright's cache. Each document's opening
blockquote (its source cartouche) stays out of the output. A line
`![caption](qr:<url>)` prints a QR code of <url>, encoded here, byte for byte.
PDFs are build output: `build/` is gitignored, never commit them.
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
QR_LINE = re.compile(r'!\[([^\]]*)\]\(qr:([^)\s]+)\)\s*$')
BLOCK_START = re.compile(r'(#{1,3} |\||- |```|>|!\[)')


# --- QR code (ISO/IEC 18004), byte mode, versions 1-6 --------------------------------------
# Enough for an address on a printed sheet (106 bytes at level M), and small enough to need no
# version-information block. The URL is encoded exactly as written: a QR code that says
# `http://` opens plain http, where a typed bare address may be upgraded to https.

# per version 1..6, per level L M Q H: EC codewords per block, number of blocks
QR_EC_PER_BLOCK = {'L': (7, 10, 15, 20, 26, 18), 'M': (10, 16, 26, 18, 24, 16),
                   'Q': (13, 22, 18, 26, 18, 24), 'H': (17, 28, 22, 16, 22, 28)}
QR_BLOCKS = {'L': (1, 1, 1, 1, 1, 2), 'M': (1, 1, 1, 2, 2, 4),
             'Q': (1, 1, 2, 2, 4, 4), 'H': (1, 1, 2, 4, 4, 4)}
QR_FORMAT_BITS = {'L': 1, 'M': 0, 'Q': 3, 'H': 2}
QR_MASKS = (
    lambda x, y: (x + y) % 2 == 0,
    lambda x, y: y % 2 == 0,
    lambda x, y: x % 3 == 0,
    lambda x, y: (x + y) % 3 == 0,
    lambda x, y: (x // 3 + y // 2) % 2 == 0,
    lambda x, y: x * y % 2 + x * y % 3 == 0,
    lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
)


def _qr_codewords(version):
    """Codewords a version holds: modules left once the function patterns are drawn."""
    bits = (16 * version + 128) * version + 64
    if version >= 2:
        bits -= 25                                     # one alignment pattern
    return bits // 8


def _qr_data_capacity(version, level):
    i = version - 1
    return _qr_codewords(version) - QR_EC_PER_BLOCK[level][i] * QR_BLOCKS[level][i]


def _gf_mul(a, b):
    r = 0
    for i in range(7, -1, -1):
        r = (r << 1) ^ ((r >> 7) * 0x11D)
        r ^= ((b >> i) & 1) * a
    return r


def _rs_remainder(data, degree):
    """Reed-Solomon error-correction codewords of `data` (generator of `degree`)."""
    divisor, root = [0] * (degree - 1) + [1], 1
    for _ in range(degree):
        for j in range(degree):
            divisor[j] = _gf_mul(divisor[j], root)
            if j + 1 < degree:
                divisor[j] ^= divisor[j + 1]
        root = _gf_mul(root, 0x02)
    result = [0] * degree
    for b in data:
        factor = b ^ result.pop(0)
        result.append(0)
        for k, coef in enumerate(divisor):
            result[k] ^= _gf_mul(coef, factor)
    return result


def _qr_penalty(m):
    n, score = len(m), 0
    lines = m + [list(col) for col in zip(*m)]
    for line in lines:                                 # runs of five or more
        run = 1
        for a, b in zip(line, line[1:]):
            if a == b:
                run += 1
                continue
            if run >= 5:
                score += run - 2
            run = 1
        if run >= 5:
            score += run - 2
        text = ''.join('1' if v else '0' for v in line)   # finder-like 1:1:3:1:1
        for pattern in ('10111010000', '00001011101'):
            score += 40 * sum(1 for k in range(len(text) - 10) if text.startswith(pattern, k))
    for y in range(n - 1):                             # 2x2 blocks of one colour
        for x in range(n - 1):
            if m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                score += 3
    dark = sum(map(sum, m))
    return score + 10 * (abs(dark * 100 // (n * n) - 50) // 5)


def qr_matrix(text, level='M', version=None, mask=None):
    """QR code of `text` as rows of booleans (True = dark), quiet zone not included.

    The smallest version that holds it, the strongest level that still fits that version
    (never below `level`), and the mask with the lowest standard penalty, unless given.
    """
    data = text.encode('utf-8')
    if version is None:
        version = next((v for v in range(1, 7)
                        if 12 + 8 * len(data) <= 8 * _qr_data_capacity(v, level)), None)
        if version is None:
            raise ValueError('too long for a QR code here (%d bytes)' % len(data))
        for better in 'MQH'[('LMQH'.index(level)):]:
            if 12 + 8 * len(data) <= 8 * _qr_data_capacity(version, better):
                level = better
    capacity = _qr_data_capacity(version, level)
    if 12 + 8 * len(data) > 8 * capacity:
        raise ValueError('%d bytes do not fit version %d-%s' % (len(data), version, level))

    bits = '0100' + format(len(data), '08b') + ''.join(format(b, '08b') for b in data)
    bits += '0' * min(4, 8 * capacity - len(bits))
    bits += '0' * (-len(bits) % 8)
    words = [int(bits[k:k + 8], 2) for k in range(0, len(bits), 8)]
    words += [(0xEC, 0x11)[k % 2] for k in range(capacity - len(words))]

    i = version - 1
    n_blocks, ec_len = QR_BLOCKS[level][i], QR_EC_PER_BLOCK[level][i]
    total = _qr_codewords(version)
    n_short, short_len = n_blocks - total % n_blocks, total // n_blocks
    blocks, k = [], 0
    for b in range(n_blocks):
        length = short_len - ec_len + (0 if b < n_short else 1)
        dat = words[k:k + length]
        k += length
        blocks.append((dat, _rs_remainder(dat, ec_len)))
    codewords = []
    for col in range(short_len - ec_len + 1):          # interleave data, then EC
        codewords += [dat[col] for dat, _ in blocks if col < len(dat)]
    for col in range(ec_len):
        codewords += [ec[col] for _, ec in blocks]

    size = 4 * version + 17
    grid = [[False] * size for _ in range(size)]
    fixed = [[False] * size for _ in range(size)]

    def put(x, y, dark):
        grid[y][x], fixed[y][x] = dark, True

    for k in range(size):                              # timing
        put(6, k, k % 2 == 0)
        put(k, 6, k % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):   # finders + separators
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x, y = cx + dx, cy + dy
                if 0 <= x < size and 0 <= y < size:
                    put(x, y, max(abs(dx), abs(dy)) not in (2, 4))
    if version >= 2:                                   # the one alignment pattern
        c = size - 7
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                put(c + dx, c + dy, max(abs(dx), abs(dy)) != 1)
    for k in range(9):                                 # reserve the format areas
        for x, y in ((8, k), (k, 8)) + (((size - 1 - k, 8), (8, size - 1 - k)) if k < 8 else ()):
            if not fixed[y][x]:
                put(x, y, False)

    stream = ''.join(format(w, '08b') for w in codewords)
    pos, right = 0, size - 1
    while right >= 1:                                  # the zigzag, two columns at a time
        if right == 6:
            right = 5
        upward = (right + 1) & 2 == 0
        for vert in range(size):
            y = size - 1 - vert if upward else vert
            for x in (right, right - 1):
                if not fixed[y][x] and pos < len(stream):
                    grid[y][x] = stream[pos] == '1'
                    pos += 1
        right -= 2

    def finish(mask_id):
        m = [[grid[y][x] ^ (not fixed[y][x] and QR_MASKS[mask_id](x, y))
              for x in range(size)] for y in range(size)]
        word = QR_FORMAT_BITS[level] << 3 | mask_id
        rem = word
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 0x537)
        fmt = (word << 10 | rem) ^ 0x5412
        bit = [(fmt >> j) & 1 == 1 for j in range(15)]
        for j in range(6):
            m[j][8] = bit[j]
        m[7][8], m[8][8], m[8][7] = bit[6], bit[7], bit[8]
        for j in range(9, 15):
            m[8][14 - j] = bit[j]
        for j in range(8):
            m[8][size - 1 - j] = bit[j]
        for j in range(8, 15):
            m[size - 15 + j][8] = bit[j]
        m[size - 8][8] = True                          # the dark module
        return m

    if mask is not None:
        return finish(mask)
    return min((finish(k) for k in range(8)), key=_qr_penalty)


def qr_svg(text, label=''):
    """The QR code of `text` as an inline SVG, four modules of quiet zone around it."""
    m, q = qr_matrix(text), 4
    side = len(m) + 2 * q
    path = ''.join('M%d %dh1v1h-1z' % (x + q, y + q)
                   for y, row in enumerate(m) for x, dark in enumerate(row) if dark)
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" role="img" '
            'aria-label="%s" shape-rendering="crispEdges"><path d="%s"/></svg>'
            % (side, side, html.escape(label or text), path))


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
        m = QR_LINE.match(line)
        if m:
            body.append('<figure class="qr">%s<figcaption>%s</figcaption></figure>'
                        % (qr_svg(m.group(2), m.group(1)), inline(m.group(1))))
            i += 1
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
