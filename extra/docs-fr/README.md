# docs-fr — French player documents (RastaOS 7.5.1)

Two documents for the people who run the players, not for developers:

- `fiche-operateur.md` — the operator sheet, **one A4 page**, web interface only: plug, connect,
  manage media, settings, recommendations, troubleshooting. The `/boot/hplayer2.conf` switches
  live in the technical reference: an operator never edits the card.
- `documentation-technique.md` — the technical reference for a technical coordinator: « En bref »,
  then what an installation needs (identify, media, solo or sync, HDMI, network and access, sound
  and schedule, system, reset), then an appendix with the details and the ssh commands.

The Markdown here is the source. The PDFs are build output and never committed.

## Render

```sh
python3 extra/docs-fr/render.py                       # both -> extra/docs-fr/build/*.pdf
python3 extra/docs-fr/render.py fiche-operateur.md    # one document
python3 extra/docs-fr/render.py --html                # HTML only, no browser
```

Python 3 (stdlib only) and a Chromium-family browser to print: `chrome-headless-shell`,
`chromium` or `google-chrome` on the PATH, else Playwright's under `~/.cache/ms-playwright/`;
`CHROME=/path/to/binary` picks one. Layout is `print.css` (A4, 8.6 pt).

- Each document's opening blockquote is its source cartouche: it stays out of the PDF.
- The operator sheet must hold one page: the script prints each PDF's page count and exits 1
  when the sheet runs over.
- Markdown subset: `#`–`###` headings, `-` lists (two-space nesting), `|` tables, fenced code,
  `**bold**`, `*italic*`, `` `code` ``. Anything else prints as plain text.
- A line `![caption](qr:<url>)` prints a QR code of `<url>`, floated right, caption under it.
  `render.py` encodes it itself (byte mode, versions 1–6), so the URL is exactly what is written:
  the operator sheet's says `http://`, because a phone that forces HTTPS turns a typed bare
  `10.0.0.1` into `https://`, and the player serves http only.
