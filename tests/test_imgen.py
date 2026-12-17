"""
Text-to-screen: ImGen.txt2img, the `playtext` path the SMS profiles use (25-kxkm, 27-kxkm, sacvp)
— hplayer2#t-124.

It called `font.getsize()` and `draw.textsize()`, both removed in Pillow 10, so on every
uv-built player (Pillow 11) it raised before drawing anything. These tests render for real on
whatever Pillow the lock installs, with the bundled font, and read the PNG back.
"""
import os
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

PIL = pytest.importorskip('PIL')
pytest.importorskip('pilmoji')

from PIL import Image  # noqa: E402

from core.engine.imgen import ImGen  # noqa: E402

W, H = 1920, 1080


@pytest.fixture
def imgen(tmp_path, monkeypatch):
    # the launcher's argv[0] is /opt/HPlayer2/launcher.py; under pytest it is pytest's own path,
    # so a font resolved from argv[0] would not be found — run from somewhere unrelated on purpose
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, 'argv', [str(tmp_path / 'elsewhere.py')])
    return ImGen(None)


def _ink(path):
    img = Image.open(path)
    assert img.size == (W, H)
    return img.convert('L').point(lambda v: 255 if v > 0 else 0).getbbox()


@pytest.mark.parametrize('text', ['Ok', 'Bonjour à tous, joyeux anniversaire Marie !', 'Ok super ❤'])
def test_txt2img_renders_centred_and_fitted(imgen, text):
    path = imgen.txt2img(text, suffix='-t124')
    try:
        assert path == '/tmp/txt2img-t124.png'
        box = _ink(path)
        assert box is not None, 'nothing drawn'
        l, t, r, b = box
        # fitted: the font grows until the text reaches 80 % of the width or the height
        assert (r - l) >= 0.70 * W or (b - t) >= 0.70 * H, box
        assert (r - l) <= 0.85 * W and (b - t) <= 0.85 * H, box
        # centred: vertically on the ink; horizontally on the advance box, as before the port —
        # a big O or k carries its side bearings, so the ink may sit a few % off (27 px for 'Ok')
        assert abs((l + r) / 2 - W / 2) <= 0.025 * W, box
        assert abs((t + b) / 2 - H / 2) <= 2, box
    finally:
        if path and os.path.exists(path):
            os.remove(path)


def test_txt2img_decodes_ucs2_sms(imgen):
    # the commented example in profiles/sacvp.py: "Ok super ❤️" as a UCS2 SMS payload
    path = imgen.txt2img('004F006B00200073007500700065007200202764FE0F', 'UCS2', suffix='-t124u')
    try:
        assert _ink(path) is not None
    finally:
        if path and os.path.exists(path):
            os.remove(path)


def test_txt2img_blank_text_terminates(imgen):
    # an empty SMS used to grow the font forever; it now stops at the screen height
    path = imgen.txt2img('', suffix='-t124e')
    try:
        assert _ink(path) is None
    finally:
        if path and os.path.exists(path):
            os.remove(path)


def test_txt2img_multiline_fits_the_block(imgen):
    path = imgen.txt2img('Premiere ligne\nseconde ligne plus longue', suffix='-t124m')
    try:
        l, t, r, b = _ink(path)
        assert (r - l) <= 0.85 * W and (b - t) <= 0.85 * H
        assert abs((t + b) / 2 - H / 2) <= 2
    finally:
        if path and os.path.exists(path):
            os.remove(path)
