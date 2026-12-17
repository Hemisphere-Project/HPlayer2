"""The biennale boot loop is every media of the card; radar one-shots are opt-in, in a oneshot/ folder
(hplayer2#t-058, RastaOS 7.5.1).

Files reads a playlist pattern as a regex (`*` -> `.*`). The old "[^1-9_]*.*" was written as a glob,
so its leading class dropped EVERY name starting with 1-9 or `_`: building sarachang-74 for MAC Lyon
(2026-09-13), the artist's `4MONTHS_1080p25.mp4` never played from boot, and the log said only
"Play list empty". 40a4c91 narrowed it to « every file but the 1_..9_ one-shots » — still a trap for a
card reused elsewhere: a playlist numbered 1_intro, 2_main played nothing (Thomas, 2026-12-17: remove
it). Now the loop is every media; with `[interfaces] radar = yes` the proximity pieces live in a
oneshot/ folder that the loop skips. Each file a pattern drops is logged by name.

The real FileManager lists a tmp media folder; the patterns are read from profiles/biennale.py itself.
"""
import ast
import pathlib

import pytest

import core.engine.hplayer as engine

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'profiles' / 'biennale.py'

LOOP = ['1_intro.mp4', '2_main.mp4', '4MONTHS_1080p25.mp4', 'ambient.mp4', '01_cue.mp4', '10_ten.mp4',
        '_intro.mp4', 'sub/9_last.mp4']
ONE_SHOTS = ['oneshot/1_piece.mp4', 'OneShot/2_piece.mp4']
NOT_MEDIA = ['.hidden.mp4', 'readme.txt', 'oneshot/notes.txt']


def profile_constant(name):
    for node in ast.parse(PROFILE.read_text()).body:
        if isinstance(node, ast.Assign) and any(getattr(t, 'id', None) == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise LookupError(name)


LOOP_ALL = profile_constant('LOOP_ALL')
LOOP_BUT_ONESHOTS = profile_constant('LOOP_BUT_ONESHOTS')
RADAR_PATTERN = profile_constant('RADAR_PATTERN')
MIRE_GUARD = profile_constant('MIRE_GUARD')


class StubPlayer:
    def validExt(self, f):
        return f.endswith('.mp4')


@pytest.fixture
def card(tmp_path):
    """A player whose media folder holds the given names; returns (files, media dir)."""
    def _card(names):
        media = tmp_path / 'media'
        media.mkdir()
        for n in names:
            (media / n).parent.mkdir(parents=True, exist_ok=True)
            (media / n).write_bytes(b'')
        hp = engine.HPlayer2(mediaPath=[str(media)], config=str(tmp_path / 'hp.cfg'),
                             datadir=str(tmp_path / 'hp'))
        hp._players['player'] = StubPlayer()
        return hp.files, media
    return _card


def paths(media, names):
    return sorted(str(media / n) for n in names)


def test_no_pattern_holds_a_glob_star():
    # a slave on an older build resolves the master's broadcast pattern: `*` would read differently
    for p in (LOOP_ALL, LOOP_BUT_ONESHOTS, RADAR_PATTERN, MIRE_GUARD):
        assert '*' not in p


def test_without_radar_the_loop_is_every_media_numbered_or_not(card):
    files, media = card(LOOP + ONE_SHOTS + NOT_MEDIA)

    assert files.listFiles(LOOP_ALL) == paths(media, LOOP + ONE_SHOTS)   # 1_intro, 2_main play from boot


def test_with_radar_the_oneshot_folder_leaves_the_loop(card):
    files, media = card(LOOP + ONE_SHOTS + NOT_MEDIA)

    loop = files.listFiles(LOOP_BUT_ONESHOTS)
    radar = files.listFiles(RADAR_PATTERN)

    assert loop == paths(media, LOOP)                       # 1_..9_ names at the root still loop
    assert radar == paths(media, ONE_SHOTS)                 # the folder name is case-insensitive
    assert not set(loop) & set(radar)                       # the two sets split the card


def test_a_radar_only_card_has_an_empty_loop(card):
    # an outdoor player carries only proximity pieces: silent until someone enters range
    files, _ = card(ONE_SHOTS)

    assert files.listFiles(LOOP_BUT_ONESHOTS) == []
    assert len(files.listFiles(RADAR_PATTERN)) == 2


def test_a_pattern_names_every_media_it_left_out(card, capsys):
    files, _ = card(LOOP + ONE_SHOTS + NOT_MEDIA)
    capsys.readouterr()

    files.listFiles(LOOP_BUT_ONESHOTS)
    said = [l for l in capsys.readouterr().out.splitlines() if 'left out' in l]

    assert len(said) == 1
    assert said[0].endswith("left out 2 media in %s: ['OneShot/2_piece.mp4', 'oneshot/1_piece.mp4']"
                            % files.root_paths[0])


def test_the_whole_card_pattern_says_nothing(card, capsys):
    files, _ = card(LOOP + ONE_SHOTS + NOT_MEDIA)
    capsys.readouterr()

    files.listFiles(LOOP_ALL)

    assert 'left out' not in capsys.readouterr().out


def test_the_mire_guard_leaves_out_the_image_test_card_alone(card):
    files, media = card(LOOP + ONE_SHOTS + ['0_mire.mp4', '0_MIRE_hd.mp4', 'sub/0_mire.mp4'])

    assert files.listFiles(MIRE_GUARD + LOOP_ALL) == paths(media, LOOP + ONE_SHOTS + ['sub/0_mire.mp4'])
    assert files.listFiles(MIRE_GUARD + LOOP_BUT_ONESHOTS) == paths(media, LOOP + ['sub/0_mire.mp4'])
