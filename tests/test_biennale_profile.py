"""profiles/biennale.py on a fresh card behaves like a generic player (RastaOS 7.5.1, hplayer2#t-058).

The Biennale players go to storage and come back in unrelated installations. A card that runs the
biennale profile with nothing on /boot plays its media in a loop and survives uploads, as
profiles/default.py does; every Biennale behaviour (sync role, radar one-shots, DMX) is switched on by
/boot/hplayer2.conf or a /boot/wifi marker.

The real profile file runs on the real HPlayer2 (Settings, Playlist, FileManager). The card's /data
and /boot are tmp folders, the player a stub that records what it was told to play, every interface
a stub that records what it was told to emit (a zyre broadcast, with no node up, is an emit on the
zyre interface, which runs the engine's own play/stop locally), and run() is the boot's last two steps. The folder watcher is stopped: a test calls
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
        self.local = None                # zyre: what the engine runs locally for an emitted event

    def listeners(self, ev):
        return []

    def off(self, *a):
        pass

    def send(self, *a):
        pass

    def emit(self, *a):
        self.emitted.append(a)
        if self.local:
            self.local(*a)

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

    def _boot(media=(), conf=None, markers=(), ifaces=(), before_run=None):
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
                if name == 'zyre':
                    stubs[name].local = lambda ev, *a: (hp.playlist.play(a[0]) if ev == 'play' else
                                                        player.stop() if ev == 'stop' else None)
                return stubs[name]
            hp.addInterface = addInterface
            hp.interface = lambda name: stubs.get(name)

            def run():                                                  # settings.load(), then app-run
                if before_run:
                    before_run(hp)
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


# --- a fresh card: no conf, no marker -> the whole card loops, like profiles/default.py ---------

def test_a_fresh_card_plays_every_media_numbered_or_not(card, capsys):
    c = card(['2_main.mp4', '1_intro.mp4', '4MONTHS_1080p25.mp4', 'clip.mp4', 'sub/3_x.mp4', '0_mire.mp4'])

    assert c.names(c.hplayer.playlist.export()) == ['media/1_intro.mp4', 'media/2_main.mp4',
                                                     'media/4MONTHS_1080p25.mp4', 'media/clip.mp4',
                                                     'media/sub/3_x.mp4']
    assert c.names(c.played) == ['media/1_intro.mp4']
    assert c.hplayer.settings.get('loop') == 2 and c.hplayer.settings.get('volume') == 100
    for _ in range(5):                                                    # the set ends -> wraps
        c.hplayer.playlist.onMediaEnd()
    assert c.names(c.played)[-1] == 'media/1_intro.mp4' and len(c.played) == 6
    assert c.ns['SYNC'] is False and c.ns['RADAR'] is False
    assert sorted(c.stubs) == ['audiohub', 'http2', 'nowde', 'schedule']
    out = capsys.readouterr().out
    assert 'SYNC_MASTER!' not in out
    leftout = [line for line in out.splitlines() if 'left out' in line]
    assert leftout and all(line.endswith("['0_mire.mp4']") for line in leftout)    # the mire alone


def test_a_usb_key_plays_beside_the_card_but_never_its_trash(card):
    c = card([])
    c.write('show.mp4', 'usb')
    c.write('.Trashes/501/deleted.mp4', 'usb')
    c.write('System Volume Information/x.mp4', 'usb')
    c.write('clip.mp4')
    c.hplayer.files.refresh()

    assert c.names(c.hplayer.playlist.export()) == ['media/clip.mp4', 'usb/show.mp4']


def test_a_single_file_card_loops_it(card):
    c = card(['clip.mp4'])

    c.hplayer.playlist.onMediaEnd()

    assert c.names(c.played) == ['media/clip.mp4', 'media/clip.mp4']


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
    assert c.broadcasts('play')                                           # the group plays ...
    assert c.names(c.played)[-1] == 'media/clip.mp4'                      # ... this player first


def test_a_conf_role_without_iface_rides_wlan0_never_the_hotspot_radio(card):
    c = card(['clip.mp4'], conf='[sync]\nrole = master\n', ifaces={'wint', 'wlan0'})

    assert c.stubs['zyre'].args[0] == ('wlan0',)


def test_a_conf_role_with_only_wint_plays_solo(card, capsys):
    c = card(['clip.mp4'], conf='[sync]\nrole = master\niface = auto\n', ifaces={'wint'})

    assert c.ns['SYNC'] is False and c.names(c.played) == ['media/clip.mp4']
    assert 'sync role MASTER but no usable sync interface (none found)' in capsys.readouterr().out


def test_a_wired_master_is_never_turned_solo(card):
    c = card(['clip.mp4'], markers=['eth0-sync-AP.nmconnection'])        # eth0 taken as there

    assert c.ns['SYNC_MASTER'] is True and c.stubs['zyre'].args[0] == ('eth0',)


# --- a change in the media folders restarts the show only when it changes the loop (T2) ---------

def test_a_dmx_conduite_saved_while_playing_does_not_restart(card):
    c = card(['clip.mp4'])
    n = len(c.played)

    c.write('clip.dmx')                                                   # what http2.dmx-save writes
    c.hplayer.files.refresh()                                             # what the watcher runs

    assert len(c.played) == n and c.player.isPlaying()


def test_an_upload_in_progress_or_a_non_media_file_does_not_restart(card):
    c = card(['clip.mp4'])
    n = len(c.played)

    c.write('.new.mp4.part')                                              # http2's upload staging
    c.hplayer.files.refresh()
    c.write('notes.txt')
    c.hplayer.files.refresh()

    assert len(c.played) == n


def test_new_media_restart_the_loop_with_them(card, capsys):
    c = card(['b.mp4'])

    c.write('a.mp4')                                                      # the upload lands
    c.hplayer.files.refresh()

    assert c.names(c.hplayer.playlist.export()) == ['media/a.mp4', 'media/b.mp4']
    assert c.names(c.played) == ['media/b.mp4', 'media/a.mp4']
    assert 'media changed: restarting the loop of 2 media' in capsys.readouterr().out


def test_a_card_with_no_media_starts_when_media_arrive(card):
    c = card([])
    assert c.played == []

    c.write('clip.mp4')
    c.hplayer.files.refresh()

    assert c.names(c.played) == ['media/clip.mp4']


def test_a_player_stopped_by_hand_stays_stopped(card):
    c = card(['clip.mp4'])
    c.player.stop()                                                       # the web page's stop

    c.write('new.mp4')
    c.hplayer.files.refresh()

    assert len(c.played) == 1


def test_a_media_event_during_boot_plays_nothing_before_app_run(card):
    seen = []
    c = card(['clip.mp4'], before_run=lambda hp: (hp.files.refresh(), seen.append(hp.playlist.export())))

    assert seen == [[]]
    assert len(c.played) == 1                                             # app-run's play, once


def test_a_master_does_not_restart_its_group_on_a_dmx_save(card):
    c = card(['clip.mp4'], markers=['eth0-sync-AP.nmconnection'])
    n = len(c.broadcasts('play'))

    c.write('clip.dmx')
    c.hplayer.files.refresh()
    assert len(c.broadcasts('play')) == n                                 # the slaves never hear of it

    c.write('more.mp4')
    c.hplayer.files.refresh()
    assert len(c.broadcasts('play')) == n + 1                             # a new media does restart them


# --- the image's 0_mire is a fallback, not a loop member (T3) -----------------------------------

def test_a_fresh_card_with_only_the_mire_plays_it(card):
    c = card(['0_mire.mp4'])

    assert c.names(c.played) == ['media/0_mire.mp4']
    assert c.hplayer.settings.get('loop') == 2


def test_the_mire_leaves_the_loop_beside_other_media(card):
    c = card(['0_mire.mp4', 'film.mp4'])

    assert c.names(c.hplayer.playlist.export()) == ['media/film.mp4']


def test_an_upload_replaces_the_mire_and_deleting_it_all_brings_it_back(card):
    c = card(['0_mire.mp4'])

    film = c.write('film.mp4')
    c.hplayer.files.refresh()
    assert c.names(c.played) == ['media/0_mire.mp4', 'media/film.mp4']

    os.remove(film)
    c.hplayer.files.refresh()
    assert c.names(c.played)[-1] == 'media/0_mire.mp4'


def test_a_radar_card_with_only_its_pieces_stays_silent_mire_or_not(card):
    c = card(['0_mire.mp4', 'oneshot/1_piece.mp4'], conf='[interfaces]\nradar = yes\n')

    assert 'radar' in c.stubs
    assert c.played == []


# --- radar and DMX grab USB serial gear only when /boot asks (T6) -------------------------------

def test_a_fresh_card_loads_neither_radar_nor_dmx_but_nowde(card):
    c = card(['clip.mp4'])

    assert 'radar' not in c.stubs and 'dmx' not in c.stubs
    assert 'nowde' in c.stubs and 'http2' in c.stubs


def test_the_conf_turns_radar_and_dmx_on(card):
    c = card(['clip.mp4'], conf='[interfaces]\nradar = yes\ndmx = yes\n')

    assert 'radar' in c.stubs and 'dmx' in c.stubs
    assert c.hplayer.interface('radar') is c.ns['radar']


def test_radar_on_a_presence_plays_the_first_oneshot_piece_once(card):
    c = card(['oneshot/2_b.mp4', 'oneshot/1_a.mp4'], conf='[interfaces]\nradar = yes\n')
    assert c.played == []                                                 # silent until someone comes

    c.hplayer.emit('radar.enter')

    assert c.names(c.played) == ['media/oneshot/1_a.mp4']
    assert c.hplayer.settings.get('loop') == -1                           # play-out, once


def test_radar_on_an_upload_into_oneshot_does_not_restart_the_loop(card):
    c = card(['ambient.mp4', 'oneshot/1_a.mp4'], conf='[interfaces]\nradar = yes\n')
    n = len(c.played)

    c.write('oneshot/2_b.mp4')
    c.hplayer.files.refresh()

    assert len(c.played) == n and c.names(c.hplayer.playlist.export()) == ['media/ambient.mp4']
