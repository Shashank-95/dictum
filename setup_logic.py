"""
What the setup window does, shared by the Mac and Windows apps.

The window itself (a WKWebView on the Mac, WebView2 on Windows) belongs to
the platform; everything behind it lives here: the step the person is on,
picking up an API key the moment it is copied, checking it live with the
provider, explaining a bad paste, saving the key, and the microphone probe.

While a key step is on screen, the clipboard is looked at once a second. Only
text that is exactly an API key is ever used; nothing else is read further,
kept or logged.

A platform subclass provides:
  _js(code)                run JavaScript in the page
  _call_main(fn, *args)    run fn on the window's UI thread
  _clipboard()             (change counter, text or None)
  _open(url)               open a link or a settings page
  _close()                 close the window
  _focus()                 give the page keyboard focus
  _ax_trusted()            Accessibility granted (the Mac); True elsewhere
  _ask_ax()                ask for Accessibility (the Mac)
"""

import json
import threading
import time

import numpy as np
import requests

import config
import keys


def test_key(service, key):
    """Ask the provider whether the key works. Returns 'ok', 'bad' or 'offline'."""
    try:
        if service == "groq":
            r = requests.get("https://api.groq.com/openai/v1/models",
                             headers={"Authorization": f"Bearer {key}"}, timeout=(5, 10))
        else:
            r = requests.get("https://api.deepgram.com/v1/projects",
                             headers={"Authorization": f"Token {key}"}, timeout=(5, 10))
    except Exception:
        return "offline"
    if r.status_code == 200:
        return "ok"
    return "bad" if r.status_code in (400, 401, 403) else "offline"


def microphone_hears():
    """True once the system lets this app hear the microphone (on a Mac, opening it asks)."""
    import sounddevice as sd
    try:
        with sd.InputStream(samplerate=16000, channels=1, dtype="int16") as stream:
            data, _ = stream.read(int(16000 * 0.4))
        return bool(np.any(data))
    except Exception:
        return False


class SetupLogic:
    def __init__(self, steps, links, on_change=None, log=print):
        self.steps = steps
        self.links = links
        self._key_steps = {steps["groq"]: "groq", steps["deepgram"]: "deepgram"}
        self._on_change = on_change or (lambda: None)
        self._log = log
        self._step = 0
        self._clip_seen = None                  # clipboard change counter last looked at
        self._checking = set()                  # keys being verified right now
        self._probing = False

    # -- state pushed to the page --------------------------------------------------------

    def _state(self):
        return {
            "mic": bool(config.get("mic_ok")),
            "ax": self._ax_trusted(),
            "groq": bool(config.get_key("groq")),
            "deepgram": bool(config.get_key("deepgram")),
        }

    def _push(self, **extra):
        state = self._state()
        state.update(extra)
        self._js(f"dictum.update({json.dumps(state)})")

    def _ignore_current_clipboard(self):
        self._clip_seen = self._clipboard()[0]

    # -- keys ---------------------------------------------------------------------------------

    def _watch_clipboard(self):
        """On a key step, pick up a key the moment it is copied."""
        if self._step not in self._key_steps:
            return
        count, text = self._clipboard()
        if count == self._clip_seen:
            return
        self._clip_seen = count
        hit = keys.find(str(text)) if text else None
        if hit:
            service, key = hit
            if config.get_key(service) != key:
                self._verify(service, key, auto=True)
        elif text and keys.looks_masked(str(text)):
            service = self._key_steps[self._step]
            self._push(note={"service": service, "kind": "masked", "text": keys.diagnose(service, str(text))[1]})

    def _paste(self, service, text):
        """A key typed or pasted into a box by hand."""
        kind, message = keys.diagnose(service, text)
        hit = keys.find(text)
        if hit:
            self._verify(hit[0], hit[1], auto=False, typed_into=service)
        else:
            self._push(note={"service": service, "kind": kind, "text": message})

    def _verify(self, service, key, auto, typed_into=None):
        if key in self._checking:
            return
        self._checking.add(key)
        self._push(checking=service)

        def work():
            result = test_key(service, key)
            if result == "ok":
                try:
                    config.set_key(service, key)
                    self._log(f"{service} key verified and saved")
                except Exception as e:
                    self._log(f"could not store {service} key: {e}")
                    result = "store"
            self._call_main(self._key_result, service, key, result, auto, typed_into)

        threading.Thread(target=work, daemon=True).start()

    def _key_result(self, service, key, result, auto, typed_into):
        self._checking.discard(key)
        self._push(tested={"service": service, "result": result, "auto": auto,
                           "moved": bool(typed_into and typed_into != service)})
        self._on_change()

    # -- messages from the page ------------------------------------------------------------

    def _on_message(self, action, data):
        if action == "open":
            url = self.links.get(str(data.get("what")))
            if url:
                self._open(url)
        elif action == "step":
            self._step = int(data.get("step", 0))
            self._ignore_current_clipboard()
        elif action == "mic":
            self._probe_microphone()
        elif action == "ax":
            self._ask_ax()
        elif action == "key":
            service = str(data.get("service"))
            if service in ("groq", "deepgram"):
                self._paste(service, str(data.get("key", "")))
        elif action == "forget":
            service = str(data.get("service"))
            if service in ("groq", "deepgram"):
                config.set_key(service, None)
                self._push()
                self._on_change()
        elif action == "focus":
            self._focus()
        elif action == "done":
            self._close()

    # -- microphone ------------------------------------------------------------------------

    def _probe_microphone(self):
        if self._probing:
            return
        self._probing = True

        def work():
            deadline = time.time() + 90
            heard = False
            while self._probing and time.time() < deadline:
                heard = microphone_hears()
                if heard:
                    break
                time.sleep(1.0)
            self._call_main(self._mic_result, heard)

        threading.Thread(target=work, daemon=True).start()

    def _mic_result(self, heard):
        self._probing = False
        if heard:
            config.put("mic_ok", True)
        self._push(mic_checked=True)

    # -- defaults for platforms that need no Accessibility step ---------------------------

    def _ax_trusted(self):
        return True

    def _ask_ax(self):
        pass
