"""profiles/biennale.py on a fresh card behaves like a generic player (RastaOS 7.5.1, hplayer2#t-058).

The Biennale players go to storage and come back in unrelated installations. A card that runs the
biennale profile with nothing on /boot plays its media in a loop and survives uploads, as
profiles/default.py does; every Biennale behaviour (sync role, radar one-shots, DMX) is switched on by
/boot/hplayer2.conf or a /boot/wifi marker.

The real profile file runs on the real HPlayer2 (Settings, Playlist, FileManager). The card's /data
and /boot are tmp folders, the player a stub that records what it was told to play, every interface
a stub that records what it was told to emit (a zyre broadcast, with no node up, is an emit on the
zyre interface), and run() is the boot's last two steps. The folder watcher is stopped: a test calls
files.refresh() itself, which is what the watcher runs ~0.5 s after a change.
"""
import copy
import os
import pathlib
import runpy
import tempfile
import time

import pytest

import core.engine.hplayer as engine
from core.engine import bootconf, network
from core.engine.settings import Settings

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'profiles' / 'biennale.py'
DEFAULTS = copy.deepcopy(Settings._settings)


class StubPlayer:
    def __init__(self):
        self.playing = False
        self.played = []
        self.doLog = {}

    def validExt(self, f):
        return f.endswith('.mp4')

    def isPlaying(self):
        return self.playing

    def play(self, media, pause=False):
        self.played.append(media)
        self.playing = True

    def stop(self):
        self.playing = False

    def imagetime(self, t):
        pass

    def _applyOneLoop(self, v):
        pass

    def status(self, k=None):
        return None

    def emit(self, *a, **k):
        pass


class StubIface:
    def __init__(self, name, args):
        self.name = name
        self.args = args
        self.node = None                 # zyre: no node up -> zbroadcast emits here
        self.role = None                 # nowde: no node linked
        self.lastCC = None
        self.compensate = True
        self.drifter = None
        self.emitted = []

    def listeners(self, ev):
        return []

    def off(self, *a):
        pass

    def send(self, *a):
        pass

    def emit(self, *a):
        self.emitted.append(a)

    def isMaster(self):
        return False

    def relinking(self):
        return False

    def isOpen(self):
        return True

    def latency(self):
        return 0

    def resuming(self):
        return False

    def oneLoop(self):
        return True


@pytest.fixture
def card(tmp_path, monkeypatch):
    """boot(media=, conf=, markers=, ifaces=) -> Card: the profile booted on <tmp>/data + <tmp>/boot."""
    monkeypatch.setattr(Settings, '_settings', copy.deepcopy(DEFAULTS))
    data = tmp_path / 'data'
    (data / 'media').mkdir(parents=True)
    boot = tmp_path / 'boot'
    (boot / 'wifi').mkdir(parents=True)
    monkeypatch.setenv('HPLAYER2_CONF', str(boot / 'hplayer2.conf'))
    present = set()
    monkeypatch.setattr(network, 'has_interface', lambda i: i in present)
    real_resolve = bootconf.resolve_sync
    monkeypatch.setattr(bootconf, 'resolve_sync',
                        lambda conf, *a, **k: real_resolve(conf, *a, **dict(k, wifi_dir=str(boot / 'wifi'))))
    real_makedirs = os.makedirs

    def remap(p):
        return str(data / p[len('/data/'):]) if isinstance(p, str) and p.startswith('/data/') else p

    monkeypatch.setattr(os, 'makedirs', lambda p, *a, **k: real_makedirs(remap(p), *a, **k))
    monkeypatch.setattr(tempfile, 'tempdir', tempfile.tempdir)       # the profile spools uploads on /data
    monkeypatch.setattr(time, 'sleep', lambda s: None)                # a master's 10 s wait for its slaves
    real = engine.HPlayer2

    class Card:
        def write(self, name, where='media'):
            f = data / where / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b'')
            return str(f)

        def names(self, paths):
            return [os.path.relpath(p, str(data)) for p in paths]

        def broadcasts(self, event):
            z = self.stubs.get('zyre')
            return [e for e in (z.emitted if z else []) if e[0] == event]

    def _boot(media=(), conf=None, markers=(), ifaces=()):
        c = Card()
        if conf is not None:
            (boot / 'hplayer2.conf').write_text(conf)
        for m in markers:
            (boot / 'wifi' / m).write_text('')
        for name in media:
            c.write(name)
        present.update(ifaces)
        stubs = {}

        def factory(mediaPath=None, config=None):
            hp = real(mediaPath=[remap(p) for p in mediaPath], config=remap(config),
                      datadir=str(tmp_path / 'hp'))
            for o in hp.files.pathObservers:                          # the test refreshes by hand
                o.stop()
            player = StubPlayer()
            hp._players['player'] = player
            hp.addPlayer = lambda ptype, name: player

            def addInterface(name, *a, **k):
                if name in ('schedule', 'radar'):                       # their tunables, as the real ctor
                    from core.interfaces.schedule import ScheduleInterface
                    from core.interfaces.radar import RadarInterface
                    cls = ScheduleInterface if name == 'schedule' else RadarInterface
                    for kk, vv in cls.DEFAULTS.items():
                        hp.settings._settings.setdefault(kk, vv)
                stubs[name] = StubIface(name, (a, k))
                return stubs[name]
            hp.addInterface = addInterface
            hp.interface = lambda name: stubs.get(name)

            def run():                                                  # settings.load(), then app-run
                hp.settings.load()
                hp.appRunning = True
                hp.emit('app-run')
            hp.run = run
            c.hplayer, c.player, c.played, c.stubs = hp, player, player.played, stubs
            return hp

        monkeypatch.setattr(engine, 'HPlayer2', factory)
        c.ns = runpy.run_path(str(PROFILE), run_name='biennale_under_test')
        c.data = data
        return c

    return _boot


# --- a sync role with no usable interface plays SOLO (T7) --------------------------------------

def test_a_master_marker_without_its_dongle_plays_solo(card, capsys):
    c = card(['clip.mp4'], markers=['wlan0-sync-AP.nmconnection'])        # no wlan0, no wlan1

    assert c.names(c.played) == ['media/clip.mp4']                        # not a black player
    assert 'zyre' not in c.stubs and 'wallclock' not in c.stubs
    assert c.ns['SYNC'] is False
    out = capsys.readouterr().out
    assert 'sync role MASTER but no usable sync interface' in out and 'SYNC_MASTER!' not in out


def test_a_conf_role_naming_an_absent_iface_plays_solo(card, capsys):
    c = card(['clip.mp4'], conf='[sync]\nrole = slave\niface = wlan1\n', ifaces={'wlan0'})

    assert c.names(c.played) == ['media/clip.mp4']
    assert c.ns['SYNC'] is False
    assert 'sync role SLAVE but no usable sync interface (wlan1)' in capsys.readouterr().out


def test_a_marker_with_its_dongle_still_syncs(card):
    c = card(['clip.mp4'], markers=['wlan0-sync-AP.nmconnection'], ifaces={'wlan0'})

    assert c.ns['SYNC_MASTER'] is True and c.stubs['zyre'].args[0] == ('wlan0',)
    assert c.played == []                                                 # the master broadcasts ...
    assert c.broadcasts('play')                                           # ... the play


def test_a_wired_master_is_never_turned_solo(card):
    c = card(['clip.mp4'], markers=['eth0-sync-AP.nmconnection'])        # eth0 taken as there

    assert c.ns['SYNC_MASTER'] is True and c.stubs['zyre'].args[0] == ('eth0',)
