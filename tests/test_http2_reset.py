"""http2's Reset Player button: back to freshly burned, from the player's page (hplayer2#t-120).

The work is Pi-tools' `player-reset`; here a stand-in with the same contract is on the PATH (no
argument = the list, the card's number = started, anything else = exit 2 and a reason on stderr) and
writes down every call. The REAL http2 interface and server answer, and the page's half runs in a
headless Chromium, as in test_http2_page_smoke.py.

What must hold: nothing but a typed number ever reaches the command, and the button is absent where
the command is.
"""
import json
import os
import time
import urllib.error
import urllib.request

import pytest

import core.interfaces.http2 as http2
from test_http2_page_smoke import HPlayer, Tab, browser, freePort, waitHttp    # noqa: F401 (fixture)

STAND_IN = r"""#!/bin/bash
printf '%s\n' "[$*]" >> "$(dirname "$0")/calls"
[ -e "$(dirname "$0")/no-number" ] && { echo "[player-reset] refused, nothing changed: this card has no number" >&2; exit 2; }
echo "player 012, back to freshly burned:"
echo "  goes: the name Lacroix3, back to player-012"
echo "  goes: 2 media (1.2G): 01_film.mp4, <b>02</b>.mp4"
echo "  stays: 0_mire.mp4, which plays alone"
[ $# = 0 ] && exit 0
[ "$1" = 012 ] || [ "$1" = 12 ] || { echo "[player-reset] refused, nothing changed: this player's number is not $1" >&2; exit 2; }
echo "started: the player reboots when it is done"
"""


@pytest.fixture
def box(tmp_path, monkeypatch):
    """(base url, the stand-in's folder, the interface) on a player that has `player-reset`."""
    bin_ = tmp_path / 'bin'
    bin_.mkdir()
    cmd = bin_ / 'player-reset'
    cmd.write_text(STAND_IN)
    cmd.chmod(0o755)
    monkeypatch.setenv('PATH', str(bin_) + os.pathsep + os.environ['PATH'])
    media = tmp_path / 'media'
    media.mkdir()
    iface = http2.Http2Interface(HPlayer(str(media)), 0)
    port = freePort()
    http2.ThreadedHTTPServer(iface, port).start()
    base = 'http://127.0.0.1:%d' % port
    waitHttp(base + '/style.css', time.monotonic() + 10)
    return base, bin_, iface


def calls(bin_):
    f = bin_ / 'calls'
    return f.read_text().splitlines() if f.exists() else []


def ask(base, body=None, ctype='application/json'):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    req = urllib.request.Request(base + '/reset', data=data, headers={'Content-Type': ctype} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_the_list_changes_nothing(box):
    base, bin_, _ = box
    status, msg = ask(base)
    assert status == 200 and msg['ok'] is True and msg['error'] is None
    assert [i['what'] for i in msg['items']] == ['goes', 'goes', 'stays']
    assert msg['items'][1]['text'] == '2 media (1.2G): 01_film.mp4, <b>02</b>.mp4'
    assert calls(bin_) == ['[]']


def test_the_number_starts_it(box):
    base, bin_, _ = box
    status, msg = ask(base, {'number': ' 012 '})
    assert status == 200 and msg['ok'] is True
    assert calls(bin_) == ['[012]']


def test_another_number_is_refused_by_the_card(box):
    base, bin_, _ = box
    status, msg = ask(base, {'number': '13'})
    assert status == 409 and msg['ok'] is False
    assert msg['error'] == "refused, nothing changed: this player's number is not 13"


@pytest.mark.parametrize('body', [
    {}, {'number': ''}, {'number': None}, {'number': '--run'}, {'number': '012 --no-reboot'}, {'number': '1234'},
    {'number': ['012']}, {'number': '012\n'}, {'number': '٠١٢'}, ['012'], b'number=012', b'{'])
def test_only_digits_reach_the_command(box, body):
    base, bin_, _ = box
    status, msg = ask(base, body)
    if body == {'number': '012\n'}:         # a trailing newline is stripped, as a typed space is
        assert status == 200 and calls(bin_) == ['[012]']
        return
    assert status == 409 and msg['ok'] is False
    assert calls(bin_) == []


def test_a_form_from_another_page_cannot_start_it(box):
    # a plain cross-site form can only post these types; JSON asks the browser for a preflight first
    base, bin_, _ = box
    status, _ = ask(base, b'{"number": "012"}', ctype='text/plain')
    assert status == 409 and calls(bin_) == []


def test_no_command_no_button(box, monkeypatch, tmp_path):
    base, bin_, iface = box
    assert iface.config()['reset'] is True
    (bin_ / 'player-reset').unlink()
    assert iface.config()['reset'] is False
    status, msg = ask(base)
    assert status == 404 and 'Pi-tools' in msg['error']
    iface.conf['reset'] = True              # a profile may still force it, either way
    assert iface.config()['reset'] is True


#
# The page
#
def until(tab, expression, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = tab.evaluate(expression)
        if value:
            return value
        tab.pump(0.1)
    raise AssertionError('never true on the page: %s\n%s' % (expression, tab.errors()))


SHOWN = "$('%s').is(':visible')"


@pytest.fixture
def page(box, browser):                     # noqa: F811
    tab = Tab(browser)
    for domain in ('Runtime', 'Log', 'Page'):
        tab.call(domain + '.enable')
    tab.call('Page.navigate', url=box[0] + '/full')
    until(tab, "typeof window.dmxEdit == 'function' && $('#playerName').text() != ''")
    yield tab
    tab.close()


def test_the_page_lists_asks_the_number_and_starts(box, page):
    _, bin_, _ = box
    until(page, SHOWN % '#reset_btn')
    assert not page.evaluate(SHOWN % '#resetModal')
    page.evaluate("$('#reset_btn').click()")
    until(page, SHOWN % '#reset_number')
    assert page.evaluate("$('#reset_list li').length") == 3
    assert page.evaluate("$('#reset_list b').length") == 0          # a file name is text, never HTML
    assert calls(bin_) == ['[]']

    # no number, no reset: the red button is dead, Enter included
    assert page.evaluate("$('#reset_go').prop('disabled')") is True
    page.evaluate("$('#reset_number').val('oui').trigger('input')")
    assert page.evaluate("$('#reset_go').prop('disabled')") is True

    # another player's number: the card refuses, the page says so and stays open for another try
    page.evaluate("$('#reset_number').val('13').trigger('input'); $('#reset_go').click()")
    until(page, "$('#reset_msg').text().includes('number is not 13')")
    assert page.evaluate("$('#reset_go').prop('disabled')") is False

    page.evaluate("$('#reset_number').val('12').trigger('input'); $('#reset_go').click()")
    until(page, "$('#reset_msg').text().includes('Reset started') && $('#reset_msg').text().includes('player-012')")
    assert page.evaluate("$('#reset_go').prop('disabled')") is True
    assert calls(bin_) == ['[]', '[13]', '[12]']


def test_a_card_without_a_number_gets_the_reason_and_no_field(box, page):
    _, bin_, _ = box
    (bin_ / 'no-number').touch()
    until(page, SHOWN % '#reset_btn')
    page.evaluate("$('#reset_btn').click()")
    until(page, "$('#reset_msg').text().includes('this card has no number')")
    assert not page.evaluate(SHOWN % '#reset_number')
    assert page.evaluate("$('#reset_go').prop('disabled')") is True


def test_the_button_is_hidden_without_the_command(box, page):
    base, bin_, _ = box
    (bin_ / 'player-reset').unlink()
    page.call('Page.navigate', url=base + '/full?again')
    until(page, "location.search == '?again' && typeof window.dmxEdit == 'function' && $('#playerName').text() != ''")
    assert not page.evaluate(SHOWN % '#reset_btn')
