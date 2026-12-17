from .base import BaseInterface
import importlib
import ipaddress
import threading
import os
import time
import shutil
import subprocess
import collections

Flask = None
Request = None
request = None
send_from_directory = None
send_file = None
redirect = None
url_for = None
jsonify = None
SocketIO = None
emit = None
join_room = None
leave_room = None
close_room = None
rooms = None
disconnect = None
secure_filename = None

_HTTP2_IMPORT_ERRORS = []

try:
    _flask = importlib.import_module("flask")
    Flask = getattr(_flask, "Flask", None)
    Request = getattr(_flask, "Request", None)
    request = getattr(_flask, "request", None)
    send_from_directory = getattr(_flask, "send_from_directory", None)
    send_file = getattr(_flask, "send_file", None)
    redirect = getattr(_flask, "redirect", None)
    url_for = getattr(_flask, "url_for", None)
    jsonify = getattr(_flask, "jsonify", None)
except ImportError as err:
    _HTTP2_IMPORT_ERRORS.append(("flask", err))

try:
    _socketio = importlib.import_module("flask_socketio")
    SocketIO = getattr(_socketio, "SocketIO", None)
    emit = getattr(_socketio, "emit", None)
    join_room = getattr(_socketio, "join_room", None)
    leave_room = getattr(_socketio, "leave_room", None)
    close_room = getattr(_socketio, "close_room", None)
    rooms = getattr(_socketio, "rooms", None)
    disconnect = getattr(_socketio, "disconnect", None)
except ImportError as err:
    _HTTP2_IMPORT_ERRORS.append(("flask-socketio", err))

try:
    secure_filename = importlib.import_module("werkzeug.utils").secure_filename
except ImportError as err:
    _HTTP2_IMPORT_ERRORS.append(("werkzeug", err))

from ..engine import mdns
from ..engine.network import get_hostname


#
# Hotspot captive portal: a phone joining the player's own Wi-Fi opens the player page by itself
#
# With Pi-tools' `hotspot_portal = yes` (pitools.txt, off by default) the hotspot's DNS answers
# EVERY name with the player's hotspot address, so each OS's connectivity probe lands here:
# Android's generate_204, Apple's hotspot-detect.html, Windows' connecttest.txt, Firefox's
# detectportal. Answering any of them with a 302 to the page — never the 204 / « Success » / body
# it expects — makes the OS call the network a portal and open its sign-in window on the player
# page: nothing to type, and that window ignores the browser's HTTPS-only mode. One rule answers
# every probe, so there is no per-OS table to keep.
#
# Inert without that DNS: no other name resolves to the hotspot address, so the switch lives in
# Pi-tools alone. And never on a show LAN, by construction: the request must have ARRIVED on the
# hotspot address (eventlet's SERVER_NAME is the connection's local address) from a hotspot
# client — a kmini show LAN is 10.0.x.x/16 too, behind a 10.0.0.1 gateway, so the client range
# alone would not tell. A request for an IP literal, or for one of the player's own names, is
# served as always. Port 80 only: the phones' probes are plain http on 80.
# Design: hub pi-tools notes/2026-12-17-t-078-hotspot-captive-portal.md
PORTAL_ADDR = '10.0.0.1'                      # the `wint` hotspot (Pi-tools installer: 10.0.0.1/16)
PORTAL_NET = ipaddress.ip_network('10.0.0.0/16')
PORTAL_PORT = 80
PORTAL_URL = 'http://' + PORTAL_ADDR + '/'


def portal_redirect(environ, hostname):
    """The 302 target for a hotspot client's request for a name that is not ours, else None."""
    if environ.get('SERVER_NAME') != PORTAL_ADDR:
        return None                           # not the hotspot (or a server that cannot tell)
    try:
        if ipaddress.ip_address(environ.get('REMOTE_ADDR', '')) not in PORTAL_NET:
            return None
    except ValueError:
        return None

    host = environ.get('HTTP_HOST', '').strip().lower()
    if not host or host.startswith('['):
        return None                           # no Host (HTTP/1.0), or an IPv6 literal
    host = host.rsplit(':', 1)[0].rstrip('.')
    try:
        ipaddress.ip_address(host)
        return None                           # an IP literal: typed on purpose
    except ValueError:
        pass

    me = (hostname or '').strip().lower()
    if host == 'localhost' or (me and (host == me or host.startswith(me + '.'))):
        return None                           # player-000, player-000.local, a router's suffix
    return PORTAL_URL


class Http2Interface (BaseInterface):

    def  __init__(self, hplayer, port, confe={}):
        if _HTTP2_IMPORT_ERRORS:
            missing = ", ".join(name for name, _ in _HTTP2_IMPORT_ERRORS)
            raise RuntimeError(f"Http2Interface requires optional packages: {missing}")
        required = [Flask, Request, request, send_from_directory, send_file, redirect, url_for, jsonify, SocketIO, emit, join_room, leave_room, close_room, rooms, disconnect, secure_filename]
        if any(dep is None for dep in required):
            raise RuntimeError("Http2Interface dependencies are unavailable")
        super(Http2Interface, self).__init__(hplayer, "HTTP2")
        self._port = port

        self.logQuietEvents.append('do-socketio')

        self.conf = {
            'name'      : hplayer.hostname(),
            'isRPi'     : hplayer.isRPi(),
            'playlist'  : True,
            'loop'      : True,
            'mute'      : True,
            'surface'   : None,       # LED/output transform card: None = follow the players (hasSurface)
            'brightness': None,       # brightness/contrast sliders: None = follow the players (hasBrightness)
            'page'      : 'full'
        }
        self.conf.update(confe)


    # HTTP receiver THREAD
    def listen(self):
        # Advertise on ZeroConf — never fatal: a name already taken on the LAN (two players
        # with one hostname) is renamed, any other failure only logs; the server starts anyway
        advert = mdns.advertise([("_http._tcp.local.", "HPlayer2._"+get_hostname(), self._port)], self.log)

        # Start server
        self.log( "web interface on port", self._port)
        with ThreadedHTTPServer(self, self._port) as server:
            self.stopped.wait()

        # Unregister ZeroConf (bounded, see mdns.withdraw)
        mdns.withdraw(advert)


    # Effective config for a page: a None gate resolves against the players' capabilities
    # (the Surface card exists only where a backend applies the transform — mpv on x86;
    # a Pi's MMAL output has no GLSL, so its page never shows the card. Same for the
    # brightness/contrast sliders: only videonet applies them, every other backend no-ops)
    def config(self):
        conf = dict(self.conf)
        if conf.get('surface') is None:
            conf['surface'] = any(p.hasSurface() for p in self.hplayer.players())
        if conf.get('brightness') is None:
            conf['brightness'] = any(p.hasBrightness() for p in self.hplayer.players())
        return conf

    # SEND socketio message to clients
    def send(self, event, message):
        self.emit('do-socketio', event, message)


#
# Threaded HTTP Server
#
class ThreadedHTTPServer(object):
    def __init__(self, http2interface, port):

        self.http2interface = http2interface

        interface_path = os.path.dirname(os.path.realpath(__file__))
        www_path = os.path.join(interface_path, 'http2')

        app = Flask(__name__, template_folder=www_path)
        app.config['SECRET_KEY'] = 'secret!'
        socketio = SocketIO(app)

        http2interface = self.http2interface

        def upload_target(filename):
            filepath = os.path.join(http2interface.hplayer.files.root_paths[0],
                                    secure_filename(filename))
            # don't clobber a media already in the parc: clip.mp4 -> clip-2.mp4
            prefix, ext = os.path.splitext(filepath)
            n = 1
            while os.path.exists(filepath):
                n += 1
                filepath = prefix + '-' + str(n) + ext
            return filepath

        class UploadStreamingRequest(Request):
            """Write uploaded media straight to the media directory.

            Werkzeug spools every part above 500KB to a temp file, which
            file.save() then copies over: the whole media is written to the SD
            card twice and read back once. Handing the parser its destination
            makes it a single write.

            It lands on a hidden .part file (invisible to both the playlist and
            the web file tree) and is renamed into place only once complete, so
            an upload cut off mid-way -- a wifi drop, a closed tab -- never
            leaves a truncated media behind for a player to pick up.
            """

            def _get_file_stream(self, total_content_length, content_type,
                                 filename=None, content_length=None):
                self.upload_path = None
                self.upload_part = None
                if not filename or not http2interface.hplayer.files.validExt(filename):
                    # unusable anyway: spool it and let the route reject it
                    return super()._get_file_stream(total_content_length, content_type,
                                                    filename, content_length)

                self.upload_path = upload_target(filename)
                self.upload_part = os.path.join(
                                        os.path.dirname(self.upload_path),
                                        '.' + os.path.basename(self.upload_path) + '.part')
                return open(self.upload_part, 'wb+')

        app.request_class = UploadStreamingRequest
        self.app = app

        # the hotspot portal (see portal_redirect): only where the phones' probes arrive
        if port == PORTAL_PORT:
            @app.before_request
            def hotspot_portal():
                target = portal_redirect(request.environ, get_hostname())
                if target:
                    resp = redirect(target, code=302)
                    resp.headers['Cache-Control'] = 'no-store'   # never remembered off the hotspot
                    return resp

        @app.teardown_request
        def drop_partial_upload(exc):
            # upload interrupted: the route never got to rename it into place
            part = getattr(request, 'upload_part', None)
            if part and os.path.exists(part):
                try:
                    os.remove(part)
                    http2interface.log('dropped partial upload', part)
                except OSError:
                    pass

        #
        # FLASK Routing
        #
        @app.route('/')
        def index():
            # return render_template('index.html', async_mode=socketio.async_mode)
            # return send_from_directory(www_path, 'full.html')
            return redirect(url_for(self.http2interface.conf['page']), code=303)
        
        @app.route('/full')
        def full():
            return send_from_directory(www_path, 'full.html')
            
        @app.route('/simple')
        def simple():
            return send_from_directory(www_path, 'simple.html')
        
        @app.route('/mini')
        def mini():
            return send_from_directory(www_path, 'mini.html')

        @app.route('/filedownload', methods=['GET'])
        def filedownload():
            path = request.args.get('path')
            print(path)
            return send_file(path, as_attachment=True)

        @app.route('/upload', methods=['POST'])
        def files_upload():
            if 'file' not in request.files:
                return 'No file provided', 404

            file = request.files['file']

            # path = request.

            if file.filename == '':
                return 'No filename provided', 404

            filepath = getattr(request, 'upload_path', None)
            partpath = getattr(request, 'upload_part', None)

            if file and filepath:
                # streamed to partpath by UploadStreamingRequest: publish it
                file.close()
                os.replace(partpath, filepath)

                # the media list is otherwise refreshed off watchdog events,
                # whose types vary with the installed watchdog version: ask for
                # it explicitly rather than hope the right event fires
                self.http2interface.hplayer.files.refresh()

                fileslist_message()
                self.http2interface.emit('file-uploaded', filepath)
                # self.http2interface.hplayer.add(filepath)
                return 'ok'

            return 'No valid file provided', 404

        @app.route('/uploadraw/<path:filename>', methods=['PUT'])
        def files_upload_raw(filename):
            # werkzeug 1.0's multipart parser tops out ~1.2MB/s on a Pi3 core
            # (100MB = 83s of pure boundary scanning, whatever the link). A raw
            # PUT body reads at SD speed. Same .part staging as /upload above;
            # the web uploader is rerouted here by an ajaxPrefilter shim.
            if not self.http2interface.hplayer.files.validExt(filename):
                return 'No valid file provided', 404

            filepath = upload_target(filename)
            partpath = os.path.join(os.path.dirname(filepath),
                                    '.' + os.path.basename(filepath) + '.part')
            try:
                with open(partpath, 'wb') as out:
                    while True:
                        chunk = request.stream.read(1024 * 1024)
                        if not chunk:
                            break
                        out.write(chunk)
                    out.flush()
                    os.fsync(out.fileno())   # a power cut must never publish a truncated media
                os.replace(partpath, filepath)
            except Exception:
                try:
                    os.remove(partpath)
                except OSError:
                    pass
                raise

            self.http2interface.hplayer.files.refresh()
            fileslist_message()
            self.http2interface.emit('file-uploaded', filepath)
            return 'ok'

        # live DMX state for a script or curl, no socket.io client needed: the same
        # dmx-status / dmx-levels the page's meter gets (levels null while no link)
        @app.route('/dmx')
        def dmx_state():
            dmx = self.http2interface.hplayer.interface('dmx')
            if not dmx:
                return jsonify({'error': 'no dmx interface on this player'}), 404
            return jsonify(dmx.snapshot())


        @app.route('/<path:path>')
        def send_static(path):
            return send_from_directory(www_path, path)


        #
        # SOCKETIO Routing
        #
        
        # Bounded. On an installed player no browser ever connects, so background_thread() — started
        # on the first socketio 'connect' below — never runs and nothing drains this queue. As a
        # SimpleQueue it kept every dmx-status (re-sent every 2–3 s while no DMX port is found) and
        # every player.status event forever: 718 k tracked objects on the KOUAGOU master after 8 days
        # without a power cut (vs 104 k at start), and health's 10-min gc.collect() walking them took
        # ~1 s, freezing the sync controller that long — a speed-1.5 catch-up on every slave every
        # 10 min (2026-10-06). A deque keeps the last 200 events for a late browser and drops the rest.
        self.sendQueue = collections.deque(maxlen=200)

        # the queue's only consumer: started WITH the server (see serve() below), never on a
        # first connect — a player nobody browsed kept every send since boot, the DMX meter
        # alone ~16 MB/h (#t-080). With no client, emit() goes nowhere, as after a disconnect.
        def background_thread():
            while True:
                try:
                    socketio.emit('status', self.http2interface.hplayer.players()[0].status())  # {'msg': 'yo', 'timestamp': time.gmtime()}

                    while self.sendQueue:
                        try:
                            cmd = self.sendQueue.popleft()
                        except IndexError:
                            break
                        socketio.emit(cmd[0], cmd[1])
                except Exception as e:      # one bad message must not stop the drain for good
                    self.http2interface.log('socketio send error:', e)

                socketio.sleep(0.1)

        @self.http2interface.hplayer.on('settings.updated')
        @self.http2interface.hplayer.on('playlist.updated')
        def settings_send(ev, *args):
            self.sendQueue.append([ev] + list(args))

        @self.http2interface.on('do-socketio')
        def remote_send(ev, *args):
            self.sendQueue.append(args)


        @socketio.on('connect')
        def client_connect():
            socketio.emit('config',             self.http2interface.config())
            socketio.emit('settings.updated',   self.http2interface.hplayer.settings())
            socketio.emit('playlist.updated',   self.http2interface.hplayer.playlist())


        @socketio.on('reboot')
        def reboot_message():
            reboot_cmd = shutil.which('reboot')
            if reboot_cmd:
                subprocess.run([reboot_cmd], check=False)
            else:
                self.http2interface.log('reboot requested but command is unavailable')


        @socketio.on('restart')
        def restart_message():
            self.http2interface.emit('hardreset')


        @socketio.on('audiomute')
        def audiomute_message(message=None):
            hub = self.http2interface.hplayer.interface('audiohub')
            if hub:
                hub.setMute('hdmi', bool(message and message.get('mute')))


        @socketio.on('ping')
        def ping_message():
            socketio.send('pong')


        @socketio.on('event')
        def event_message(message=None):
            if message['event']:
                if 'data' in message:
                    self.http2interface.emit(message['event'], message['data'])
                else:
                    self.http2interface.emit(message['event'])


        @socketio.on('fileslist')
        def fileslist_message():
            def has_conduite(mediapath):
                # a real conduite = the .dmx sidecar exists with at least one
                # cue/def line (blank + # comment lines don't count)
                side = os.path.splitext(mediapath)[0] + '.dmx'
                try:
                    with open(side) as fd:
                        for line in fd:
                            s = line.strip()
                            if s and not s.startswith('#'):
                                return True
                except OSError:
                    pass
                return False

            def path_to_dict(path):
                if os.path.basename(path).startswith('.'):
                    return None
                if path.lower().endswith('.dmx'):
                    return None                     # sidecar: reached via the media's DMX chip, not listed
                d = {'text': os.path.basename(path),
                     'path': path}
                if os.path.isdir(path):
                    n = filter (None, [path_to_dict(os.path.join(path,x)) for x in sorted(os.listdir(path))])
                    d['nodes'] = [x for x in n if x is not None]
                    d['backColor'] = "#EEE"
                    d['selectable'] = False
                else:
                    d['selectable'] = True
                    d['text'] += ' <div class="media-edit float-right">'
                    # blue chip when a conduite exists, light chip when none yet (click to create)
                    _dmxcls = 'badge-info' if has_conduite(path) else 'badge-light'
                    d['text'] += '  <span class="badge '+_dmxcls+' ml-2"  onClick="dmxEdit(\''+path+'\'); event.stopPropagation();" title="edit DMX conduite">DMX</span>';
                    d['text'] += '  <span class="badge badge-success ml-2"  onClick="mediaDownload(\''+path+'\'); event.stopPropagation();"> <i class="fas fa-download"></i> </span>';
                    d['text'] += '  <span class="badge badge-warning ml-2"  onClick="mediaEdit(\''+path+'\'); event.stopPropagation();" ><i class="far fa-edit"></i> </span>'
                    d['text'] += '  <span class="badge badge-danger ml-2"  onClick="mediaRemove(\''+path+'\'); event.stopPropagation();" ><i class="far fa-trash-alt"></i> </span>';
                    d['text'] += ' </div>';
                return d

            liste = []
            for bp in self.http2interface.hplayer.files.root_paths:
                br = path_to_dict(bp)
                if br is not None:
                    # print(br)
                    liste.append(br)

            if len(liste) > 0 and 'nodes' in liste[0]:
                socketio.emit('files', liste )
            else:
                socketio.emit('files', None )


        @socketio.on('filesdelete')
        def filesdelete_message(message=None):
            # print ('delete', message)
            if message:
                for e in message:
                    e = e.replace('/..', '')
                    for basepath in self.http2interface.hplayer.files.root_paths:
                        if e.startswith(basepath):
                            os.remove(e)
                fileslist_message()


        @socketio.on('filerename')
        def filerename_message(old, new):
            old = old.replace('/..', '')
            new = new.replace('/..', '')
            self.http2interface.log('file rename', old, new)

            check = False
            for basepath in self.http2interface.hplayer.files.root_paths:
                if old.startswith(basepath):
                    check = True
            if not check: return

            check = True
            for basepath in self.http2interface.hplayer.files.root_paths:
                if new.startswith(basepath):
                    check = True
            if not check: return

            if not os.path.exists(old): return
            
            os.rename(old, new) 
            fileslist_message()


        @socketio.on('connect', namespace='/test')
        def test_connect():
            pass


        @socketio.on('disconnect', namespace='/test')
        def test_disconnect():
            print('Client disconnected', request.sid)


        # prepare sub-thread: the drain is spawned IN it — an eventlet green thread runs on
        # the hub of the thread that spawned it, and only the server's thread runs one
        def serve():
            socketio.start_background_task(target=background_thread)
            socketio.run(app, host='0.0.0.0', port=port)

        self.server_thread = threading.Thread(target=serve)
        self.server_thread.daemon = True

    def start(self):
        self.server_thread.start()

    def stop(self):
        #self.server.stop()
        pass

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, type, value, traceback):
        self.stop()
