"""The player's role, read from /boot/hplayer2.conf.

One base image, roles by files on /boot (RastaOS-7.5): what used to be a constant or a
/boot/wifi marker test inside a per-site profile is a key in this file, so a card is
re-roled by editing /boot, never by shipping code.

    # /boot/hplayer2.conf
    [player]
    profile = biennale          ; used when the service passes no profile

    [sync]
    iface = eth0                ; eth0 | wlan0 | wlan1 | wint | auto (wireless) | none
    role  = master              ; master | slave | elected | none
    wall  = yes                 ; WALL_SYNC: continuous frame-lock (wallclock + chase)
                                ; a mesh profile (25-/27-kxkm) reads iface alone: mesh_iface()

    [schedule]
    enabled     = yes           ; no = no playback window and no daily reboot at all
    require_rtc = yes           ; gate only with a real clock
    open        = 10:00         ; the window: seeds for a fresh card (see below)
    close       = 19:00
    days        = 0111111       ; Monday first, 1 = open that day
    reboot      = no

    [interfaces]                ; which optional interfaces the profile loads
    keypad  = no
    teleco2 = no
    nowde   = no
    radar   = no                ; proximity one-shots (biennale: default no)
    dmx     = no                ; DMX conduite on an FTDI adapter (biennale: default no)

    [nowde]
    link   = auto               ; auto | midi | serial: how the player reaches its node
    serial = /dev/serial/by-id/usb-Silicon_Labs_CP2102_...   ; pin one tty (serial link)

An ABSENT file is not an error: `present` is False and every accessor returns the
default the caller passes, so a profile that asks keeps its old behaviour on a card
that has no conf. A malformed file is reported and read as absent — boot never stops
on a typo in /boot. An unknown section or key is reported (a misspelt switch would
otherwise be silently ignored) and changes nothing.

Switches decide at every boot: `enabled = no` or `teleco2 = no` is never overridden.
The window keys are SEEDS: they fill Settings before the saved cfg is loaded, so they
set up a card with no /data/hplayer2-<profile>.cfg, and once the web UI (or any save)
has written that file, the file wins — /boot sets a card up, the web UI tunes it.
biennale saves it at its first boot: to re-seed a card from /boot, stop the player and
delete the file.

A profile states what it can run: a switch turned on for something it has no code for
is reported and stays off (see `interface()` and `schedule()`).

One example per bench role sits in extra/boot/ — copy it to /boot/hplayer2.conf.
"""

import configparser
import os
import re

DEFAULT_PATH = '/boot/hplayer2.conf'
ENV_PATH = 'HPLAYER2_CONF'                 # dev/test override of the path

ROLES = ('master', 'slave', 'elected')
IFACES_AUTO = ('wint', 'wlan0', 'wlan1')    # wireless only: every Pi has an eth0 (anna's order;
                                            # a profile may pass its own: biennale never takes wint)

_TRUE = ('1', 'yes', 'true', 'on')
_FALSE = ('0', 'no', 'false', 'off', '')

INTERFACES = ('keypad', 'teleco2', 'nowde', 'radar', 'dmx')
KNOWN = {
    'player': ('profile',),
    'sync': ('iface', 'role', 'wall'),
    'schedule': ('enabled', 'require_rtc', 'open', 'close', 'days', 'reboot'),
    'interfaces': INTERFACES,
    'nowde': ('link', 'serial'),
}
NOWDE_LINKS = ('auto', 'midi', 'serial')
_HM = re.compile(r'([01]?[0-9]|2[0-3]):([0-5][0-9])')
_DAYS = re.compile(r'[01]{7}')


class BootConf:

    def __init__(self, path=None):
        self.path = path or os.environ.get(ENV_PATH) or DEFAULT_PATH
        self.present = False
        self.errors = []
        self._cp = configparser.ConfigParser(inline_comment_prefixes=(';', '#'),
                                             interpolation=None)
        if not os.path.isfile(self.path):
            return
        try:
            with open(self.path, encoding='utf-8') as f:
                self._cp.read_file(f, source=self.path)
            self.present = True
        except (configparser.Error, OSError, UnicodeDecodeError) as e:
            self.errors.append(str(e).splitlines()[0])
            self._cp = configparser.ConfigParser(interpolation=None)
            print('[bootconf] ' + self.path + ' unreadable, ignored: ' + self.errors[-1])
            return
        for section in self._cp.sections():
            if section not in KNOWN:
                self._report('[%s]: unknown section' % section, 'ignored')
                continue
            for key in self._cp.options(section):
                if key not in KNOWN[section]:
                    self._report('%s.%s: unknown key' % (section, key), 'ignored')

    def _report(self, error, outcome):
        self.errors.append(error)
        print('[bootconf] ' + error + ' — ' + outcome)

    # --- raw accessors -------------------------------------------------------------

    def get(self, section, key, default=None):
        """The stripped string value, or `default` when the section/key is absent."""
        if not self._cp.has_option(section, key):
            return default
        return self._cp.get(section, key).strip()

    def flag(self, section, key, default=False):
        """A yes/no key. An unparseable value keeps `default` and is reported."""
        v = self.get(section, key)
        if v is None:
            return default
        v = v.lower()
        if v in _TRUE:
            return True
        if v in _FALSE:
            return False
        self.errors.append('%s.%s: not a yes/no value: %r' % (section, key, v))
        print('[bootconf] ' + self.errors[-1] + ' — keeping ' + str(default))
        return default

    # --- the role --------------------------------------------------------------------

    def profile(self, default=None):
        return self.get('player', 'profile', default) or default

    def sync_role(self, default=None):
        """'master' | 'slave' | 'elected', or None when this player does not sync."""
        v = self.get('sync', 'role')
        if v is None:
            return default
        v = v.lower()
        if v in ROLES:
            return v
        if v not in ('none', 'off', 'no', ''):
            self.errors.append('sync.role: unknown role %r' % v)
            print('[bootconf] ' + self.errors[-1] + ' — sync off')
        return None

    def sync_iface(self, has_interface=None, default=None, auto=IFACES_AUTO):
        """The sync interface name, or None for none.

        `auto` (or an absent key while a role is set) picks the first of `auto` that
        `has_interface` reports — by default wint, wlan0, wlan1, the order anna uses. eth0 is
        never guessed (every Pi has one): a wired sync names it.
        """
        v = self.get('sync', 'iface')
        if v is None:
            if self.sync_role() is None:
                return default
            v = 'auto'
        v = v.lower()
        if v in ('none', 'off', 'no', ''):
            return None
        if v != 'auto':
            return v
        if has_interface is None:
            from core.engine import network
            has_interface = network.has_interface
        for iface in auto:
            if has_interface(iface):
                return iface
        return None

    def wall_sync(self, default=False):
        return self.flag('sync', 'wall', default)

    def mesh_iface(self, default=None, has_interface=None):
        """[sync] iface for a profile whose sync is a peer mesh (Zyre) with no role: 25-kxkm, 27-kxkm.

        The iface key alone decides — absent = `default` (a role never implies `auto`
        here), `none` = None (Zyre binds its own choice: the mesh still runs), `auto` and
        a name as in `sync_iface()`. A role or a wall the conf turns on is reported and
        ignored: every player of a mesh is a peer, and a mesh profile has no wallclock.
        """
        for key in ('role', 'wall'):
            v = self.get('sync', key)
            if v is not None and v.lower() not in _FALSE + ('none',):
                self._report('sync.%s: not run by this profile (a peer mesh)' % key, 'ignored')
        if self.get('sync', 'iface') is None:
            return default
        return self.sync_iface(has_interface)

    # --- the schedule and the optional interfaces ----------------------------------

    def interface(self, name, default=False, runs=True):
        """[interfaces] <name>: whether the profile loads it; absent = `default`.

        `runs=False` = the calling profile has no code for it: a `yes` is reported and
        read as no, so a conf never half-loads a remote or a mesh nobody listens to.
        """
        on = self.flag('interfaces', name, default)
        if on and not runs and self.get('interfaces', name) is not None:
            self._report('interfaces.%s: not run by this profile' % name, 'not loaded')
            return False
        return on

    def schedule(self, default=False, runs=True):
        """[schedule] enabled: whether the profile loads its playback window; absent = `default`."""
        on = self.flag('schedule', 'enabled', default)
        if on and not runs and self.get('schedule', 'enabled') is not None:
            self._report('schedule.enabled: not run by this profile', 'no schedule')
            return False
        return on

    def nowde_link(self, default='auto'):
        """[nowde] link: 'auto' | 'midi' | 'serial' (hplayer2#t-105). An unknown value is
        reported and reads as `default`."""
        v = self.get('nowde', 'link')
        if v is None or v == '':
            return default
        v = v.lower()
        if v in NOWDE_LINKS:
            return v
        self._report('nowde.link: not one of %s: %r' % ('|'.join(NOWDE_LINKS), v), default)
        return default

    def nowde_serial(self, default=None):
        """[nowde] serial: the tty that IS the node (a /dev/serial/by-id/... path), or `default`.
        A value that is not an absolute path is reported and ignored."""
        v = self.get('nowde', 'serial')
        if not v:
            return default
        if not v.startswith('/'):
            self._report('nowde.serial: not a device path: %r' % v, 'ignored')
            return default
        return v

    def schedule_require_rtc(self, default=True):
        return self.flag('schedule', 'require_rtc', default)

    def schedule_seeds(self):
        """The [schedule] window as Settings defaults, e.g. {'schedule-open': '08:30'}.

        Only the keys the conf sets, each checked: a bad value is reported and left out,
        so the interface keeps its own default. `enabled = yes` also seeds
        'schedule-enable', so a fresh card gates without a visit to the web UI. Seeds,
        not overrides: the profile writes them before the saved cfg loads (module doc).
        """
        seeds = {}
        v = (self.get('schedule', 'enabled') or '').lower()
        if v in _TRUE:
            seeds['schedule-enable'] = True
        for key in ('open', 'close'):
            v = self.get('schedule', key)
            if v is None:
                continue
            m = _HM.fullmatch(v)
            if m:
                seeds['schedule-' + key] = '%02d:%s' % (int(m.group(1)), m.group(2))
            else:
                self._report('schedule.%s: not an HH:MM time: %r' % (key, v), 'left to the cfg')
        v = self.get('schedule', 'days')
        if v is not None:
            if _DAYS.fullmatch(v):
                seeds['schedule-days'] = v
            else:
                self._report('schedule.days: not 7 digits 0/1, Monday first: %r' % v, 'left to the cfg')
        if self.get('schedule', 'reboot') is not None:
            seeds['schedule-reboot'] = self.flag('schedule', 'reboot', False)
        return seeds


def markers_sync(wifi_dir='/boot/wifi', has_interface=None):
    """The legacy role: /boot/wifi/<iface>-sync-AP|STA.nmconnection → (iface, role).

    AP = master, STA = slave; eth0 wins over wlan0, and a wlan0 marker binds wlan0, else
    wlan1 (a USB dongle). (None, None) when no marker is there. Kept so a 7.4 card with
    markers and no conf boots exactly as before.
    """
    def marker(iface, side):
        return os.path.isfile(os.path.join(wifi_dir, iface + '-sync-' + side + '.nmconnection'))

    if has_interface is None:
        from core.engine import network
        has_interface = network.has_interface
    if marker('eth0', 'AP') or marker('eth0', 'STA'):
        return 'eth0', ('master' if marker('eth0', 'AP') else 'slave')
    if marker('wlan0', 'AP') or marker('wlan0', 'STA'):
        role = 'master' if marker('wlan0', 'AP') else 'slave'
        for iface in ('wlan0', 'wlan1'):
            if has_interface(iface):
                return iface, role
        return None, role
    return None, None


def resolve_sync(conf, roles=ROLES, wifi_dir='/boot/wifi', has_interface=None, auto=IFACES_AUTO):
    """(iface, role) for this player: the conf's [sync] when it sets a role, else the markers.

    `roles` is what the calling profile can run; a conf role outside it is reported and
    the markers decide, so an unsupported role never boots a player into a mode its
    profile has no code for. `auto` is the order `iface = auto` (or no iface) tries.
    """
    if conf.get('sync', 'role') is not None:
        role = conf.sync_role()
        if role is None:
            return None, None                  # role = none: sync off, markers ignored
        if role in roles:
            return conf.sync_iface(has_interface, auto=auto), role
        conf.errors.append('sync.role: %r not run by this profile (%s)' % (role, '|'.join(roles)))
        print('[bootconf] ' + conf.errors[-1] + ' — using /boot/wifi markers')
    return markers_sync(wifi_dir, has_interface)


def pick_profile(arg, conf=None, default='default'):
    """The profile to import. `arg` is what the service passed (hplayer2@<arg>).

    `auto` = the conf's [player] profile, else `default` — so a starter that runs
    hplayer2@auto takes its profile from /boot and a card is re-roled by one file. Any
    other `arg` is used as given, as before. A conf value that is not a plain module name
    is refused: it is fed to __import__.
    """
    if arg != 'auto':
        return arg
    conf = conf if conf is not None else load()
    name = conf.profile()
    if name and re.fullmatch(r'[A-Za-z0-9_-]+', name):
        return name
    if name:
        conf.errors.append('player.profile: not a profile name: %r' % name)
        print('[bootconf] ' + conf.errors[-1] + ' — ' + default)
    return default


def load(path=None):
    return BootConf(path)
