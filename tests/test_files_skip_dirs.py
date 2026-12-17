"""Files never walks into a USB key's trash or system folders (RastaOS 7.5.1, biennale audit T4).

A key that held `.Trashes/501/deleted.mp4` (macOS) or `$RECYCLE.BIN/…` (Windows) put the deleted
films in the loop of a card that plays every media: the walk recursed into every folder and only
skipped a FILE whose own name starts with a dot. It now prunes hidden folders and Windows' own,
on all three paths Files lists by: a pattern, a folder, and the folder list (refresh).
"""
import pytest

import core.engine.hplayer as engine

KEPT = ['show.mp4', 'old/clip.mp4', 'Recycled art/piece.mp4']
TRASH = ['.Trashes/501/deleted.mp4', '.Spotlight-V100/x.mp4', '._show.mp4',
         'System Volume Information/y.mp4', '$RECYCLE.BIN/S-1-5-21/$R1.mp4', 'RECYCLER/z.mp4']


class StubPlayer:
    def validExt(self, f):
        return f.endswith('.mp4')


@pytest.fixture
def files(tmp_path):
    usb = tmp_path / 'usb'
    for n in KEPT + TRASH:
        (usb / n).parent.mkdir(parents=True, exist_ok=True)
        (usb / n).write_bytes(b'')
    hp = engine.HPlayer2(mediaPath=[str(usb)], config=str(tmp_path / 'hp.cfg'), datadir=str(tmp_path / 'hp'))
    for o in hp.files.pathObservers:
        o.stop()
    hp._players['player'] = StubPlayer()
    return hp.files, usb


def test_a_pattern_never_lists_the_trash(files, capsys):
    f, usb = files

    assert f.listFiles('.+') == sorted(str(usb / n) for n in KEPT)
    assert f.listFiles('(?!show).+') == sorted(str(usb / n) for n in KEPT[1:])
    assert 'deleted.mp4' not in capsys.readouterr().out            # not even as « left out »


def test_a_folder_never_lists_the_trash(files):
    f, usb = files

    assert f.listFiles(str(usb)) == sorted(str(usb / n) for n in KEPT)


def test_the_folder_list_holds_no_trash(files):
    f, _ = files

    f.refresh()

    assert f.listDir() == ['/', 'Recycled art', 'old']
