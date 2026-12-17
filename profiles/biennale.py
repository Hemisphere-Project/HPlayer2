from core.engine.hplayer import HPlayer2
from core.engine import hdmi
from core.engine import network
from core.engine import bootconf
from core.interfaces.nowde import media_index_of
import os
import time

# BIENNALE unified profile (merges biennale24.py + biennale26-wall.py)
#
# Per-device MODE, from /boot markers:
#   (no marker)                              -> SOLO : local play, loop
#   /boot/wifi/<iface>-sync-AP.nmconnection  -> SYNC master : zyre-synchronized start
#   /boot/wifi/<iface>-sync-STA.nmconnection -> SYNC slave
#
# WALL_SYNC below upgrades every SYNC device to continuous frame-lock
# (wallclock clock + chase servo, seamless mpv loop, slaves self-start
# if they boot after the master). Comment it out to fall back to the
# 2024 behavior: loop 0, the master re-broadcasts a synchronized play
# at every media end.
WALL_SYNC = True
# WALL_SYNC = False

# EXTRA TMP UPLOAD
# spool http2 uploads on the /data partition (not tmpfs /tmp: a media-sized upload
# would eat the RPi's RAM). The dir must exist or werkzeug's spooling crashes.
import tempfile
try:
	os.makedirs('/data/var/tmp', exist_ok=True)
except OSError:
	pass                                   # dev machine without /data: profile won't run anyway
tempfile.tempdir = '/data/var/tmp'

# MEDIA PATH
mediaPath = ['/data/media', '/data/usb']

# AUDIO: the plumbing (ALSA hub graph, snd-aloop, forwarder units) belongs to
# the PLATFORM — Pi-tools audiohub module. HPlayer2 only detects the
# /etc/audiohub.conf contract (+/data override): present = play the hub + compensate its
# latency; absent = generic ALSA, audio config untouched (laptop/dev).

# INIT HPLAYER
hplayer = HPlayer2(mediaPath, '/data/hplayer2-biennale.cfg')


# PLAYER
player = hplayer.addPlayer('mpv', 'player')

# Broadcast through the zyre node — or, while the node is not up yet, take the same path a received
# broadcast takes, minus the network. An eth0 master waits up to 90 s for its address at boot and the
# profile's app-run fires before that: `.node` did not exist, AttributeError, HPlayer2 exited and
# systemd restarted it — six times in two minutes on the wall master, black all along (2026-09-21).
# Emitting the event on the zyre interface runs the engine's own play/stop/loop handlers locally;
# the slaves follow the wallclock and the next broadcast reaches them once the node is up.
# With the node up, the broadcast is LOCAL FIRST (hplayer2#t-067): this player obeys its own page
# before zyre is asked anything, so a master cut off from its network still plays and stops.
def zbroadcast(event, args=None, delay_ms=0):
	z = hplayer.interface('zyre')
	node = getattr(z, 'node', None) if z else None
	if node:
		return node.broadcast(event, args, delay_ms, localFirst=True)
	a = [] if args is None else (args if isinstance(args, list) else [args])
	print('[zyre]     node not up yet: ' + event + ' handled locally')
	if z:
		z.emit(event, *a)

player.imagetime(15)

player.doLog['events'] = True
player.doLog['cmds'] = False

# The boot loop is EVERY media of the card, sorted by path (name files 01_, 02_ … to order them),
# sub-folders included: what is on the card is the show. Files reads a pattern as a regex matched
# against the path under each media root (`*` -> `.*`); none of these holds a `*`, so a slave on an
# older build resolves a broadcast pattern the same way. What a pattern leaves out is logged by name.
# Until 7.5.1 the loop left out every 1_..9_ name (the radar one-shots), so a playlist numbered
# 1_intro, 2_main played nothing on a card with no radar (hplayer2#t-058, Thomas: « a trap for
# future users »). One-shots are opt-in now: [interfaces] radar = yes in /boot/hplayer2.conf, and
# the pieces live in a oneshot/ folder of a media root, which the loop then skips.
LOOP_ALL = ".+"
LOOP_BUT_ONESHOTS = "(?!oneshot/).+"
RADAR_PATTERN = "oneshot/.+"
# The image's test card, /data/media/0_mire.mp4, is a FALLBACK: it plays on a card that holds no
# other media, and leaves the loop as soon as one arrives — the user's film no longer loops beside
# it until someone deletes it. Any media counts, a radar's oneshot/ pieces too: a radar card with
# only those stays silent until someone comes.
MIRE_GUARD = "(?!0_mire)"

def default_pattern():
	# same content at boot, at schedule-open and on a Nowde master (Thomas 2026-09-04): the
	# whole card, looping. Only the numeric prefix of the current file travels to the Nowde
	# slaves, so outdoor loop content is named 01_…, 02_… (zero-padded: index 1, 2, …).
	if hplayer.files.listFiles(MIRE_GUARD + LOOP_ALL):
		return MIRE_GUARD + PLAY_PATTERN
	return PLAY_PATTERN

def nowde_slave():
	n = globals().get('nowde')
	return bool(n and n.role == 'slave')      # a Nowde master drives this player over CC#100/MTC

def schedule_open_now():
	s = globals().get('schedule')             # defined further down; disabled/no RTC = always open
	return (s is None) or s.isOpen()


# ROLE detection (same /boot/wifi marker convention as biennale24)
#   /boot/hplayer2.conf [sync] role = master|slave (+ iface, wall) wins over the markers;
#   no conf, or no role in it, = the markers exactly as before (hplayer2#t-101).
SYNC_BUFFER = 200
BOOTCONF = bootconf.load()
RADAR = BOOTCONF.interface('radar', False)    # proximity one-shots: opt-in (see RADAR below)
PLAY_PATTERN = LOOP_BUT_ONESHOTS if RADAR else LOOP_ALL
# `[sync] iface = auto` (or a role with no iface) tries wlan0, then wlan1 — the markers' rule — and
# never wint: on the 7.5.1 image wint carries the venue hotspot, and the sync rides the dongle.
SYNC_AUTO = ('wlan0', 'wlan1')
SYNC_IFACE, SYNC_ROLE = bootconf.resolve_sync(BOOTCONF, roles=('master', 'slave'), auto=SYNC_AUTO)

def sync_iface_usable(iface):
	# eth0 is taken as there (every Pi has one, bootconf's rule): a wired wall never goes SOLO
	# on a boot race with its USB LAN chip. Any other name must exist on this Pi.
	return bool(iface) and (iface == 'eth0' or network.has_interface(iface))

# A role whose interface is missing (a wlan0 marker with no dongle, `iface = none`, a named iface
# this Pi lacks) used to make a black player: SYNC on, no zyre, every play a broadcast to nobody
# and the web buttons rebound to the same void. It plays SOLO instead, and says so once.
if SYNC_ROLE and not sync_iface_usable(SYNC_IFACE):
	print('[biennale]  !!! sync role %s but no usable sync interface (%s): playing SOLO'
	      % (SYNC_ROLE.upper(), SYNC_IFACE or 'none found'))
	SYNC_IFACE, SYNC_ROLE = None, None
SYNC = SYNC_ROLE is not None
SYNC_MASTER = SYNC_ROLE == 'master'

# (globals().get: commenting the WALL_SYNC line out entirely is safe; [sync] wall overrides it)
WALL = bool(SYNC and SYNC_IFACE and BOOTCONF.wall_sync(bool(globals().get('WALL_SYNC'))))

if SYNC_MASTER: print("SYNC_MASTER!")
if WALL: print("WALL mode: continuous sync")


# Interfaces
hplayer.addInterface('http2', 80, {'playlist': False, 'loop': False, 'mute': True})

if SYNC and SYNC_IFACE:
	# Health: watch process / zyre / wallclock and heal by itself — repairs first, a restart at
	# the loop point last (2026-09-25, after KOUAGOU's desyncs). Added first: its thread-starvation
	# guard must be in place before the other interfaces start their threads.
	hplayer.addInterface('health')
	# Zyre: peer discovery, clockshift measurement, synchronized start
	hplayer.addInterface('zyre', SYNC_IFACE)

if WALL:
	# Wallclock: continuous position sync (master emits, slaves chase)
	hplayer.addInterface('wallclock', SYNC_IFACE, SYNC_MASTER)


# ── Loop gap + volume link (2026-09-10, Thomas) — both default OFF: no behaviour change.
#   loop-gap    : seconds of black + silence at the end of the playlist before it loops.
#                 0 = today's behaviour. On a SYNC master the gap is a real stop (broadcast),
#                 then the usual synchronized play; the slaves' files end on their own (they
#                 mirror the master's loop mode from the clock packet) so nobody wraps alone.
#   volume-link : off | absolute | relative — MASTER only. absolute = the master's slider
#                 sets every player to the same value (what WALL did for any peer before);
#                 relative = the master's move is a delta each player adds to its own level,
#                 so per-player trims survive. A slave's own slider is always local.
for _k, _v in (('loop-gap', 0), ('volume-link', 'off')):
	hplayer.settings._settings.setdefault(_k, _v)

def loop_gap():
	try:
		return max(0.0, float(hplayer.settings.get('loop-gap') or 0))
	except (TypeError, ValueError):
		return 0.0

def seamless_master():
	# mpv loops the file itself only when there is exactly one file and no gap; otherwise
	# the playlist owns the loop (media ends -> playlist.end -> play0), the 2024 path.
	return hplayer.playlist.size() <= 1 and loop_gap() <= 0

_gapTimer = None
def gap_cancel():
	global _gapTimer
	if _gapTimer is not None:
		_gapTimer.cancel()
		_gapTimer = None

# PLAY action
debounceLastTime = 0
debounceLastMedia = ""
resumePlayed = False                     # hplayer2#t-079: the resuming master's one local boot play went out

def wall_resuming():
	# hplayer2#t-079: health restarted this master and the slaves still play on their model of it
	wc = hplayer.interface('wallclock') if WALL else None
	return bool(wc and wc.resuming())

def doPlay(media, debounce=0):

	# DEBOUNCE media
	global debounceLastTime, debounceLastMedia, resumePlayed
	now = int(round(time.time() * 1000))
	if debounce > 0 and debounceLastMedia == media and (now - debounceLastTime) < debounce:
		return
	debounceLastTime = now
	debounceLastMedia = media

	# PLAY SYNC -> forward to peers
	if SYNC:
		if SYNC_MASTER and wall_resuming():
			# a stop/play to the slaves would replay them from 0: play here, once - the wallclock
			# seeks this player to where their model of it already is. "Once" is a flag, not
			# player.isPlaying(): the resume's exact seek reads as stopped (mpv core-idle) while
			# it decodes - about 1 s into a 1080p film on a Pi 3B+ - and the second boot play
			# (sync_init2, 1 s after app-run) landed inside it and replayed the file from 0 (rig 20/11)
			if not resumePlayed:
				resumePlayed = True
				hplayer.playlist.play(media)
			print('doPlay: sync master resuming after a self-restart.. local play, no broadcast')
		elif SYNC_MASTER:
			zbroadcast('stop')
			zbroadcast('play', media, SYNC_BUFFER)
			print('doPlay: sync master.. broadcast')
		else:
			print('doPlay: sync slave.. do nothing')

	# PLAY SOLO
	else:
		hplayer.playlist.play(media)

# The loop's list as it last started (hplayer2#t-058): a change in the media folders restarts the
# show only when it changes what the loop plays.
_loopList = None

def start_loop():
	global _loopList
	pattern = default_pattern()
	_loopList = hplayer.files.listFiles(pattern)
	doPlay(pattern)

# SYNC_MASTER INIT: let slaves join zyre before the first broadcast
@hplayer.on('app-run')
def sync_init(ev, *args):
	if SYNC_MASTER and not wall_resuming():
		time.sleep(10)                       # (a resume broadcasts nothing: no one to wait for)

# DEFAULT File
@hplayer.on('app-run')
@hplayer.on('playlist.end')
def play0(ev, *args):
	global _gapTimer
	if nowde_slave():
		return                               # a Nowde master drives this player over CC#100
	if not schedule_open_now():
		return                               # booted (or restarted) outside the window: stay silent
	gap = loop_gap()
	slave = SYNC and not SYNC_MASTER
	if slave:
		pass                                 # a slave never (re)starts the set on its own: the master's
		                                     # play broadcast / wallclock do (doPlay was a no-op here)
	elif ev == 'playlist.end' and gap > 0:
		# End gap: black + silence, then the usual (synchronized) play. Playlist loop is 0
		# below so the set stops here instead of wrapping; a manual play cancels the timer.
		import threading
		gap_cancel()
		if SYNC_MASTER:
			zbroadcast('stop')
		else:
			player.stop()
		print('loop-gap: end of set, black for %.1f s' % gap)
		_gapTimer = threading.Timer(gap, start_loop)
		_gapTimer.daemon = True
		_gapTimer.start()
	else:
		gap_cancel()
		start_loop()
	# playlist loop flag: seamless (2) for a WALL/solo set with no gap — a WALL slave starts
	# there too and the wallclock mirrors the master's mode live; 0 = end -> playlist.end ->
	# play0 (the 2024 sync trigger, and the gap)
	if slave and WALL and ev == 'playlist.end':
		return                               # past its start the wallclock holds a WALL slave's flag
		                                     # (every packet): a 2 here at each end only made them fight,
		                                     # one cfg write each (hplayer2#t-052)
	if (WALL or not SYNC) and (gap <= 0 or (slave and WALL)):
		hplayer.settings.set('loop', 2) # blackless loop (wall: mpv loop=inf below)
	else:
		hplayer.settings.set('loop', 0)

# MEDIA CHANGED: an upload, a USB key, a DMX conduite saved next to its media — the folder watcher
# refreshes the list on any change. Until 7.5.1 each one replayed the show from file 1, and on a
# master the whole group with it. Now, as in profiles/default.py, new media never interrupt what
# plays unless they change it: the loop starts when the card is idle with nothing loaded, and
# restarts when the list it plays changed. A stopped-by-hand player stays stopped.
@hplayer.on('files.filelist-updated')
def media_changed(ev, *args):
	if not hplayer.appRunning:
		return                               # the folder watcher during boot: app-run starts the loop
	if nowde_slave() or not schedule_open_now() or (SYNC and not SYNC_MASTER):
		return                               # play0's rules: a slave is started by its master
	now = hplayer.files.listFiles(default_pattern())
	changed = now != _loopList
	idle = not player.isPlaying() and hplayer.playlist.size() == 0
	if (idle and now) or (changed and player.isPlaying()):
		print('[biennale]  media changed: %s loop of %d media' % ('restarting the' if changed else 'starting the', len(now)))
		play0(ev)

# SYNC_MASTER INIT PART 2
@hplayer.on('app-run')
def sync_init2(ev, *args):
	if SYNC_MASTER:
		time.sleep(1)
		start_loop()


# WALL: seamless loop + drifter arming + late-boot self-start
if WALL:
	@hplayer.on('player.playing')
	def wall_playing(ev, *args):
		# mpv loop=inf: blackless wrap, position wraps seamlessly on master
		# and slaves alike; the drifter only trims the residual drift.
		# Master with several files (01_, 02_ cues): let the playlist advance (loop 2) so the
		# cue changes and the slaves switch with it — same rule as the Nowde master.
		# Slave following a cue whose master file has another length: its file must END
		# (shorter: hold and wait; longer: the master's wrap seeks it back), not wrap alone.
		if SYNC_MASTER:
			s = seamless_master()
			player._applyOneLoop(s)
			hplayer.interface('wallclock').seamless = s     # announced in every clock packet
		else:
			player._applyOneLoop(hplayer.interface('wallclock').oneLoop())
			hplayer.interface('wallclock').drifter.arm()

	if not SYNC_MASTER:
		# Slave boots after the master: no play broadcast will ever come
		# (the master loops seamlessly, playlist.end never fires). The
		# drifter sees a playing master clock but a stopped player, and
		# calls this hook: self-start the pattern, then chase-lock.
		def wall_selfstart():
			pattern = default_pattern()
			print('wallclock: master is playing, self-starting', pattern)
			hplayer.playlist.play(pattern)
		hplayer.interface('wallclock').drifter.onStalled = wall_selfstart



if SYNC:
	# HTTP2 Ctrl unbind — the MASTER's volume slider too (its link mode decides what it does);
	# a slave's slider stays local: it is that player's trim.
	uev = ['play', 'pause', 'resume', 'stop'] + (['volume'] if SYNC_MASTER else [])
	for ev in uev:
		for func in hplayer.interface('http2').listeners(ev):
			hplayer.interface('http2').off(ev, func)

	# HTTP2 Ctrl re-bind with Zyre
	@hplayer.on('http2.play')
	@hplayer.on('http2.pause')
	@hplayer.on('http2.resume')
	@hplayer.on('http2.stop')
	def ctrl2(ev, *args):
		ev = ev.replace('http2.', '')
		gap_cancel()                          # a manual transport action ends a loop gap
		if ev == 'play':
			zbroadcast('stop')
		zbroadcast(ev, args, SYNC_BUFFER)
		if ev == 'play':
			zbroadcast('loop', [2 if (WALL and loop_gap() <= 0) else 0], SYNC_BUFFER)

	if SYNC_MASTER:
		@hplayer.on('http2.volume')
		def vol2(ev, *args):
			try:
				v = int(args[0])
			except (TypeError, ValueError, IndexError):
				return
			mode = str(hplayer.settings.get('volume-link') or 'off')
			if mode == 'absolute':
				zbroadcast('volume', v, 0)          # reaches self too
			elif mode == 'relative':
				try:
					cur = int(hplayer.settings.get('volume') or 0)
				except (TypeError, ValueError):
					cur = v
				zbroadcast('volume-delta', v - cur, 0)  # self too
			else:
				hplayer.settings.set('volume', v)                                  # local only

	@hplayer.on('zyre.volume-delta')
	def voldelta(ev, *args):
		# relative link: every player (master included) moves by the master's delta, keeps its trim
		try:
			d = int(args[0]); cur = int(hplayer.settings.get('volume') or 0)
		except (TypeError, ValueError, IndexError):
			return
		hplayer.settings.set('volume', max(0, min(100, cur + d)))


# HTTP2 Logs
@hplayer.on('player.*')
@hplayer.on('sampler.*')
@hplayer.on('gpio.*')
@hplayer.on('serial.*')
@hplayer.on('wallclock.*')
def http2_logs(ev, *args):
	if ev.startswith('gpio') and ev.find('-') == -1: return
	if len(args) and args[0] == 'time': return
	if ev.endswith('.drift'): return
	hplayer.interface('http2').send('logs', [ev]+list(args))

# ─── AUTO-REFRESH: match the HDMI output mode to the media's frame rate ──────
# Legacy Pi stack only (tvservice + dispmanx); a no-op under KMS / on x86.
# Default ON at rung 1 since 7.5.1 (Thomas, 17/12: the players adapt to the media by themselves).
#  - a SOLO player: one file, one rate, one switch at its first play;
#  - a sync fleet: each player switches once at its first play and the sync pulls it back;
#    a playlist that mixes rates switches (and blacks 1-2 s) at each change of rate, so a
#    set that cannot take that sets 0 in the web page. A card's saved cfg still wins.
#
# Three states, because recovering the picture after a live mode switch is the one
# unproven half of this and no software can observe "the screen went black":
#   0 = off · 1 = switch, then REPLAY the media (~1-2 s black)
#   2 = switch, then RESTART the unit (~5 s black)
# On 2026-09-10, across 22 players, the only recovery proven to bring a picture back
# after a live `tvservice -e` was a unit restart — but that was without auto-refresh
# replaying first. Rung 1 is the cheap bet; rung 2 is the known-good fallback, so the
# projector session can settle it by changing a setting, not the code.
#
# Declared here, before run(): Settings.load() restores only keys already present in
# _settings, so a key created by set() alone would silently reset at the next boot.
# The persisted cfg still wins (the nowde-jumpfix idiom above).
hplayer.settings._settings['auto-refresh'] = 1     # 7.5.1 default (Thomas, 17/12): switch, then replay

@hplayer.on('http2.auto-refresh')
def http2_auto_refresh(ev, *args):
	try:
		mode = int(args[0]) if args else 0
	except (TypeError, ValueError):
		mode = 0
	hplayer.settings.set('auto-refresh', mode if mode in (0, 1, 2) else 0)

@hplayer.on('player.fps')
def auto_refresh(ev, *args):
	rung = hplayer.settings.get('auto-refresh')
	if not rung: return
	if not args: return
	fps = args[0]

	offered = hdmi.offered_modes()
	if not offered:
		hplayer.log('auto-refresh: no CEA mode list (tvservice absent?) — leaving the mode alone')
		return

	mode, why = hdmi.pick_mode(fps, offered)
	drift = hdmi.drift_seconds(fps)
	residual = '' if drift is None else ' — residual %.1f s/frame (NTSC film on an exact-Hz link)' % drift
	if mode is None:
		hplayer.log('auto-refresh: %s fps —' % fps, why)
		return

	current = hdmi.current_mode()
	if current == mode:
		hplayer.log('auto-refresh: %s fps — already on %s%s' % (fps, why, residual))
		return

	hplayer.log('auto-refresh: %s fps — switching %s -> %s%s'
	            % (fps, current if current is not None else '?', why, residual))
	if not hdmi.switch(mode, why='auto-refresh %s fps' % fps):
		hplayer.log('auto-refresh: tvservice refused CEA %d — mode unchanged' % mode)
		return

	# The link was just powered off and on under a running mpv, which on the legacy
	# stack draws on dispmanx — a surface the fbset dance does not touch. Recover at
	# the configured rung; ② reports which one the projector actually needed.
	if rung >= 2:
		hplayer.log('auto-refresh: restarting the unit to re-attach to the new link')
		player.emit('hardreset')            # ~5 s: the 2026-09-10 field-proven recovery
		return

	media = player.status('media')
	if media:
		hplayer.log('auto-refresh: replaying', media)
		hplayer.playlist.play(media)

# ─── RADAR proximity + SCHEDULE window (biennale-2026-module-radar) ──────────
#  - radar: OFF unless /boot/hplayer2.conf [interfaces] radar = yes. Then the interface listens
#    on USB and fires radar.enter once a box (extra/arduino/radar_ld2450) streams targets; the
#    proximity pieces sit in oneshot/ (e.g. /data/media/oneshot/1_piece.mp4), out of the loop.
#    An outdoor player carries only those, so its loop is empty and it stays silent until
#    someone enters range; then the first piece plays once (play-out).
#  - schedule: inert unless enabled from http2 AND an RTC is present (requireRtc).
#    /boot/hplayer2.conf [schedule] (hplayer2#t-101): enabled = no drops it (no window, no
#    daily reboot), require_rtc overrides the ctor flag, open/close/days/reboot seed a card
#    with no saved cfg — the cfg the web UI saves still wins, as for every key here.
radar    = hplayer.addInterface('radar') if RADAR else None
schedule = None
if BOOTCONF.schedule(True):
	hplayer.settings._settings.update(BOOTCONF.schedule_seeds())   # before the interface's setdefault
	schedule = hplayer.addInterface('schedule', 30, BOOTCONF.schedule_require_rtc(True))

@hplayer.on('radar.enter')
def radar_trigger(ev, *args):
	if nowde_slave():
		return
	if schedule_open_now() and not player.isPlaying():
		hplayer.settings.set('loop', -1)     # play the proximity piece once
		doPlay(RADAR_PATTERN)

# Nowde topology: only the MASTER's clock counts. Its stop/play reaches the slaves as
# MEDIA_SYNC state 0/1 -> CC#100 0/N, so a slave ignores its own schedule (RTC or not).
@hplayer.on('schedule.open')
def schedule_open(ev, *args):
	if nowde_slave():
		return
	start_loop()                              # resume default content when the window opens

@hplayer.on('schedule.close')
def schedule_close(ev, *args):
	if nowde_slave():
		return
	if SYNC and SYNC_MASTER:
		zbroadcast('stop')
	elif not SYNC:
		player.stop()                        # go silent when the window closes

# The window may carry a volume per weekday (schedule-volumes, 2026-10-19): set on entering the
# window, and at boot inside it; unset = the volume stays where it was. Same Nowde rule as above:
# a slave takes its volume from the master (CC#7), never from its own schedule. The handler is
# master's grid one (hplayer2#t-082) verbatim — same event, same payload.
@hplayer.on('schedule.slot')
def schedule_slot(ev, slot, *args):
	if nowde_slave():
		return
	if slot.get('volume') is not None:
		hplayer.settings.set('volume', slot['volume'])

# persist radar + schedule tunables edited from the http2 web UI (interfaces read live)
for _k in ('radar-range', 'radar-width', 'radar-enter-ms', 'radar-leave-ms',
           'schedule-enable', 'schedule-open', 'schedule-close', 'schedule-days', 'schedule-reboot',
           'schedule-volumes', 'schedule-grace', 'volume-link'):
	hplayer.on('http2.' + _k)(lambda ev, *a, k=_k: hplayer.settings.set(k, a[0]))

@hplayer.on('http2.loop-gap')
def set_loop_gap(ev, *args):
	# persist, then re-apply the loop rule live: the playlist loop flag and, on a master,
	# mpv's own loop + the mode announced to the slaves
	hplayer.settings.set('loop-gap', args[0])
	gap = loop_gap()
	if not (SYNC and not SYNC_MASTER):
		hplayer.settings.set('loop', 2 if ((WALL or not SYNC) and gap <= 0) else 0)
	if WALL and SYNC_MASTER:
		s = seamless_master()
		player._applyOneLoop(s)
		hplayer.interface('wallclock').seamless = s
	print('loop-gap set to', gap)

@hplayer.on('radar.*')
@hplayer.on('schedule.*')
def radar_schedule_logs(ev, *args):
	hplayer.interface('http2').send('logs', [ev] + list(args))

# ─── DMX conduite (biennale-2026-module-dmx) ─────────────────────────────────
# OFF unless /boot/hplayer2.conf [interfaces] dmx = yes (RastaOS 7.5.1): its USB scan takes any
# FT232 as a DMX output, which a card reused for another show must not do to that show's own
# FTDI board. Loaded, it scans USB for a cheap FTDI->DMX adapter and idles with none; with one
# it drives DMX from the sidecar conduite of the media currently playing (vague.mp4 -> vague.dmx),
# evaluated against the player's wall-synced clock, so DMX follows loops/seeks/sync.
dmx = hplayer.addInterface('dmx') if BOOTCONF.interface('dmx', False) else None

# ─── NOWDE ESP-NOW sync (biennale-2026-module-radar, lot 2: the 6 outdoor players) ──
# Self-activating like the radar: the interface idles until a "Nowde - XXXXXX" USB-MIDI
# node shows up, then the NODE's role picks the leg (its HELLO says master or slave):
#  - master node (AtomS3, LCD): this player loops its default content as usual (PLAY_PATTERN,
#    same as boot / schedule-open) and the interface streams {index, position, state} to the
#    node, which relays it over ESP-NOW. The index is the numeric prefix of the current file.
#  - slave node (AtomS3 Lite): CC#100 picks the clip by numeric prefix, MTC drives the
#    Drifter chase-lock. play0 above is skipped on a slave; the master's CC#100 drives it.
#  - a Nowde 3 node may change role while linked (election): its HELLO switches the leg on the
#    spot, and `standby` (a sender that yielded) runs the slave leg (hplayer2#t-106).
# In a Millumin show the interface is added with mode='slave' -- a Pi must never drive a
# Millumin mesh, whatever its node says (auto would follow a node that turned master).
# Content contract: zero-padded numeric prefixes on every unit (01_xxx.mp4 on the master and
# the slaves), same index = same cue, same duration if the master loops a single file
# seamlessly. Distinct from the wifi wall (wallclock).
# /boot/hplayer2.conf [interfaces] nowde = no leaves it out (hplayer2#t-101; default: loaded).
# [nowde] link / serial: how it reaches its node -- USB-MIDI (default) or the node's tty (hplayer2#t-105).
nowde = hplayer.addInterface('nowde', player, link=BOOTCONF.nowde_link(), serial=BOOTCONF.nowde_serial()) \
	if BOOTCONF.interface('nowde', True) else None

if nowde:
	# Seek-latency compensation for the 7.x image (kernel 6.18 mpv): the interface default
	# (500 ms, AnnaTV on 6.x) overshot by 360 ms on player-000; 200 lands in the dead zone
	# (bench 2026-09-04). The persisted cfg still wins.
	hplayer.settings._settings['nowde-jumpfix'] = 200

	@hplayer.on('nowde.role')
	def nowde_role(ev, *args):
		if args[0] == 'master':
			hplayer.settings.set('loop', 2)  # blackless loop of the whole default set
			if not schedule_open_now():
				return                       # outside the window: schedule.open will start it
			if not player.isPlaying():
				start_loop()                 # the role arrived after app-run: same start as boot
		elif args[0] == 'slave':
			# from here on the master's CC#100 drives this player: drop what boot started
			# (the role lands ~2 s after app-run), the master's state follows within 1 s.
			# A relink is not a boot: what plays is the master's clip, keep it (hplayer2#t-050).
			if player.isPlaying() and nowde.lastCC is None and not nowde.relinking():
				player.stop()

	@hplayer.on('player.playing')
	def nowde_playing(ev, *args):
		# A single-file loop wraps seamlessly in mpv (loop=inf): the master's position wraps
		# without a black and the slave's Drifter rides the wrap. Several files: let the
		# playlist advance (loop 2) so the index changes and the slaves switch with it.
		if nowde.role:
			player._applyOneLoop(hplayer.playlist.size() <= 1)

	# ── Master-driven volume over the Nowde mesh (2026-09-22, absolute only) ──────────────
	# The garden has no Zyre: the existing `volume-link` select (off | absolute | relative) drives
	# the MESH here. `absolute` = every MEDIA_SYNC carries the master's own level, each slave node
	# hands it to its Pi as CC#7 and the Pi applies it. A lost frame costs nothing (the level is
	# repeated, not a delta) — which is why `relative` is refused on a Nowde master.
	@hplayer.on('http2.volume-link')
	def nowde_volume_link(ev, *args):
		mode = str(args[0] or 'off')
		if mode == 'relative':
			print('[biennale]  volume-link: `relative` needs Zyre; on a Nowde master use `absolute`')
			mode = 'off'
		hplayer.settings.set('nowde-volume-link', mode if nowde.isMaster() else 'off')

	@hplayer.on('nowde.role')
	def nowde_volume_role(ev, *args):
		# a garden slave follows by construction: nothing to configure per player
		if args[0] == 'slave':
			hplayer.settings.set('nowde-volume-follow', True)
			hplayer.settings.set('nowde-volume-link', 'off')
		elif args[0] == 'master':
			hplayer.settings.set('nowde-volume-follow', False)
			hplayer.settings.set('nowde-volume-link', str(hplayer.settings.get('volume-link') or 'off').replace('relative', 'off'))

	# persist nowde tunables edited from the http2 web UI (interface reads them live)
	for _k in ('nowde-layer', 'nowde-index-default', 'nowde-jumpfix', 'nowde-dance', 'nowde-nodelog'):
		hplayer.on('http2.' + _k)(lambda ev, *a, k=_k: hplayer.settings.set(k, a[0]))

	@hplayer.on('nowde.*')
	def nowde_logs(ev, *args):
		if ev.endswith('.qf') or ev.endswith('.ff') or ev.endswith('.receivers'): return   # high-rate
		if ev.endswith('.nodelog'): return                                                # journal only
		if ev.endswith('.status'):
			hplayer.interface('http2').send('nowde-status', args[0])
			return
		hplayer.interface('http2').send('logs', [ev] + list(args))

# CoreS3 USB remote (teleco2): intentionally NOT loaded on biennale players
# (Thomas 2026-07-21). The radar box (extra/arduino/radar_ld2450) shares the
# generic Espressif 303a:1001 ROM-CDC id with the CoreS3 remote, and teleco2's
# hardcoded "HPlayer2|303a:1001" filter would grab the radar box and starve the
# radar interface. Biennale uses no remote; teleco2 still lives in profiles/anna.py.
# Nor the keypad: a conf that turns either on is reported and not obeyed (hplayer2#t-101).
for _i in ('keypad', 'teleco2'):
	BOOTCONF.interface(_i, False, runs=False)

# Audio hub monitor: watches the platform forwarder units + USB card, pushes
# per-output health to the http2 chips, and applies the latency compensation.
# Mode policy: WALL leads the drifter chase by the pipeline latency while mpv
# delays video by the same amount -> frames AND speakers land on the wallclock
# (mixed hub/non-hub fleets stay aligned). Start-sync (2024 mode) has no
# drifter to lead, so it keeps VISUAL priority: no compensation, audio runs
# the pipeline latency late (under the perception edge). Solo compensates.
audiohub = hplayer.addInterface('audiohub')

if audiohub:
	if SYNC and not WALL:
		audiohub.compensate = False
	if WALL and hplayer.interface('wallclock'):
		# Only slaves carry a drifter (the master emits the clock and has
		# none by design) — first WALL-master + audiohub boot crashed here
		# (mixed bench test, 2026-07-22).
		_drifter = hplayer.interface('wallclock').drifter
		if _drifter:
			_drifter.offset = audiohub.latency()

# persist dmx tunables edited from http2 (interface reads them live)
for _k in ('dmx-protocol', 'dmx-fps', 'dmx-filter'):
	hplayer.on('http2.' + _k)(lambda ev, *a, k=_k: hplayer.settings.set(k, a[0]))

@hplayer.on('dmx.*')
def dmx_logs(ev, *args):
	if ev.endswith('.status') or ev.endswith('.levels'): return   # high-rate: UI only
	hplayer.interface('http2').send('logs', [ev] + list(args))

@hplayer.on('audiohub.*')
def audiohub_logs(ev, *args):
	hplayer.interface('http2').send('logs', [ev] + list(args))


# RUN
hplayer.run()
