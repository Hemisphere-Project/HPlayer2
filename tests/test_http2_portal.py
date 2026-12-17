"""http2 as the hotspot's captive portal: a phone's connectivity probe gets 302 → the page (#t-118).

With Pi-tools' `hotspot_portal = yes`, the hotspot's DNS answers every name with 10.0.0.1, so
each OS's probe reaches http2 on port 80 asking for a name that is not the player's. A 302 to
http://10.0.0.1/ is never the answer the probe expects (204, « Success », a fixed body), so the
OS calls the network a portal and opens its sign-in window on the player page.

One test per OS probe URL; then everything that must NOT redirect: an IP literal, the player's
own names, a show-LAN client (incl. the kmini 10.0.x.x/16 scheme), a server that cannot tell its
local address, a profile on 8080. Last, the real eventlet server, to prove the gate's one
assumption: SERVER_NAME is the address the connection arrived on, not the 0.0.0.0 it binds.
"""
import http.client
import socket
import time

import pytest

import core.interfaces.http2 as http2
from core.module import EventEmitterX

NAME = 'player-000'
HOTSPOT = {'SERVER_NAME': '10.0.0.1', 'REMOTE_ADDR': '10.0.0.42'}

# (OS, probe URL) — the plain-http probe each one sends on joining a Wi-Fi
PROBES = [
    ('android',         'http://connectivitycheck.gstatic.com/generate_204'),
    ('android-aosp',    'http://connectivitycheck.android.com/generate_204'),
    ('android-fallback', 'http://www.google.com/gen_204'),
    ('android-legacy',  'http://clients3.google.com/generate_204'),
    ('ios-macos',       'http://captive.apple.com/hotspot-detect.html'),
    ('ios-legacy',      'http://www.apple.com/library/test/success.html'),
    ('windows',         'http://www.msftconnecttest.com/connecttest.txt'),
    ('windows-legacy',  'http://www.msftncsi.com/ncsi.txt'),
    ('firefox',         'http://detectportal.firefox.com/canonical.html'),
    ('firefox-success', 'http://detectportal.firefox.com/success.txt'),
    ('gnome-nm',        'http://nmcheck.gnome.org/check_network_status.txt'),
]


class HPlayer(EventEmitterX):
    class files:
        root_paths = ['/tmp']

    def __init__(self):
        super().__init__(wildcard=True, delimiter='.')

    def players(self):
        return []


class Http2Stub(EventEmitterX):
    def __init__(self):
        super().__init__(wildcard=True, delimiter='.')
        self.hplayer = HPlayer()
        self.conf = {'page': 'full'}

    def config(self):
        return {'name': NAME, 'page': 'full'}

    def log(self, *args):
        pass


@pytest.fixture(autouse=True)
def hostname(monkeypatch):
    monkeypatch.setattr(http2, 'get_hostname', lambda: NAME)


def client(port=80):
    return http2.ThreadedHTTPServer(Http2Stub(), port).app.test_client()


def get(c, url, environ=HOTSPOT):
    return c.get(url, environ_overrides=dict(environ))


@pytest.mark.parametrize('os_name,url', PROBES, ids=[p[0] for p in PROBES])
def test_each_os_probe_gets_the_portal(os_name, url):
    r = get(client(), url)
    assert r.status_code == 302, os_name
    assert r.headers['Location'] == 'http://10.0.0.1/'
    assert r.headers['Cache-Control'] == 'no-store'


def test_any_method_and_a_host_with_its_port_redirect():
    c = client()
    assert c.head('http://example.org/', environ_overrides=HOTSPOT).status_code == 302
    assert get(c, 'http://neverssl.com:80/').status_code == 302


@pytest.mark.parametrize('url', ['http://10.0.0.1/', 'http://10.0.0.1:80/', 'http://[fe80::1]/'])
def test_an_ip_literal_is_served_as_always(url):
    r = get(client(), url)
    assert r.status_code == 303 and r.headers['Location'].endswith('/full')   # index → the page


@pytest.mark.parametrize('host', [NAME, NAME + '.local', 'PLAYER-000.LOCAL.', NAME + '.lan:80',
                                  'localhost'])
def test_the_players_own_names_are_served_as_always(host):
    r = get(client(), 'http://%s/' % host)
    assert r.status_code == 303 and r.headers['Location'].endswith('/full')


@pytest.mark.parametrize('environ', [
    {'SERVER_NAME': '10.1.0.1', 'REMOTE_ADDR': '10.1.0.5'},       # sync AP master's network
    {'SERVER_NAME': '10.0.10.102', 'REMOTE_ADDR': '10.0.10.5'},   # kmini show LAN, 10.0.x.x/16
    {'SERVER_NAME': '192.168.1.20', 'REMOTE_ADDR': '192.168.1.7'},
    {'SERVER_NAME': '10.0.0.1', 'REMOTE_ADDR': '10.1.0.5'},       # routed in from elsewhere
    {'SERVER_NAME': '0.0.0.0', 'REMOTE_ADDR': '10.0.0.42'},       # server cannot tell: inert
    {'SERVER_NAME': 'localhost', 'REMOTE_ADDR': '10.0.0.42'},
], ids=['sync-ap', 'kmini-lan', 'venue-lan', 'not-a-hotspot-client', 'bind-addr', 'a-name'])
def test_never_off_the_hotspot(environ):
    r = get(client(), 'http://connectivitycheck.gstatic.com/generate_204', environ)
    assert r.status_code == 404                                       # today's answer


def test_a_profile_on_8080_never_redirects():
    r = get(client(8080), 'http://captive.apple.com/hotspot-detect.html')
    assert r.status_code == 404


def test_no_host_header_is_served_as_always():
    assert http2.portal_redirect(dict(HOTSPOT), NAME) is None
    assert http2.portal_redirect(dict(HOTSPOT, HTTP_HOST='captive.apple.com'), NAME) == \
        'http://10.0.0.1/'


#
# The real eventlet server: SERVER_NAME is the connection's local address
#
def freePort():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def raw_get(port, host, path, timeout=10.0):
    deadline = time.monotonic() + timeout
    while True:
        try:
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
            conn.request('GET', path, headers={'Host': host})
            r = conn.getresponse()
            r.read()
            conn.close()
            return r.status, r.getheader('Location')
        except ConnectionError:
            if time.monotonic() > deadline:      # server thread still binding
                raise
            time.sleep(0.05)


def test_the_real_server_sees_the_address_a_request_arrived_on(monkeypatch):
    # loopback stands in for the hotspot: the server binds 0.0.0.0, the connection arrives on
    # 127.0.0.1 — only a per-connection SERVER_NAME can match it
    port = freePort()
    monkeypatch.setattr(http2, 'PORTAL_ADDR', '127.0.0.1')
    monkeypatch.setattr(http2, 'PORTAL_NET', http2.ipaddress.ip_network('127.0.0.0/8'))
    monkeypatch.setattr(http2, 'PORTAL_PORT', port)
    monkeypatch.setattr(http2, 'PORTAL_URL', 'http://127.0.0.1/')
    http2.ThreadedHTTPServer(Http2Stub(), port).start()

    assert raw_get(port, 'connectivitycheck.gstatic.com', '/generate_204') == \
        (302, 'http://127.0.0.1/')
    status, location = raw_get(port, '127.0.0.1:%d' % port, '/')
    assert status == 303 and location.endswith('/full')
