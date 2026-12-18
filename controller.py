"""
The dictation lifecycle, shared by the Mac and Windows apps.

The platform layer tells the controller when the hotkey goes down or up, when
another key, Esc or the mouse is pressed, and calls frame() on every pill
frame. The controller records, transcribes and cleans up on worker threads,
and types the results in the order they were spoken, never into the middle
of a recording.

All public methods must be called on the UI thread. Work finished on a worker
thread comes back through `on_main`, which the platform supplies.
"""

import os
import threading
import time
import traceback
import wave

import numpy as np

import cleanup
import config
import hotkey
import library
import transcribe

ERRORS = {
    "offline": "Offline - saved in History to retry",
    "limit":   "Daily free limit reached - saved in History",
    "auth":    "API key rejected - open Set up Dictum",
    "mic":     "No microphone access - open Set up Dictum",
    "error":   "Couldn't transcribe - saved in History to retry",
}

# How a failure reads in History, where the recording can be retried.
REASONS = {
    "offline": "No connection",
    "limit":   "Daily free limit reached",
    "auth":    "API key rejected",
    "error":   "Couldn't transcribe",
}


def read_wav(path):
    with wave.open(path) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


def redo(entry_id, log=lambda m: None, app_id=""):
    """
    Transcribe a kept recording again and store the result on its dictation.
    Returns ("ok", text) or ("fail", reason). Safe on any thread.
    """
    path = library.audio_path(entry_id)
    try:
        pcm = read_wav(path)
    except Exception:
        return "fail", "The recording is no longer kept"
    try:
        raw, engine, seconds, alt = transcribe.transcribe(pcm, log)
        text = cleanup.cleanup(raw, app_id, log, alt)
    except transcribe.NoSpeech:
        library.update(entry_id, status="failed", error="No speech heard")
        return "fail", "No speech heard"
    except transcribe.TranscribeError as e:
        reason = REASONS.get(e.kind, REASONS["error"])
        library.update(entry_id, status="failed", error=reason)
        return "fail", reason
    except Exception as e:
        log(f"retry error: {e}")
        return "fail", REASONS["error"]
    library.update(entry_id, status="ok", error=None, text=text, raw=raw, engine=engine,
                   seconds=round(seconds, 1), retried=int(time.time()))
    return "ok", text


class Controller:
    """
    pill      show_recording / show_locked / show_processing / show_message(text,
              seconds, warn) / hide / push_levels(levels)
    audio     audio.AudioCapture
    inject    insert(text) -> method or None, copy_text(text), frontmost_app()
    on_main   on_main(fn, *args): run fn on the UI thread
    paste_key what the user presses to paste, for the fallback message
    """

    def __init__(self, pill, audio, inject, on_main, log, paste_key):
        self.pill = pill
        self.audio = audio
        self.inject = inject
        self.on_main = on_main
        self.log = log
        self.paste_key = paste_key
        self.machine = hotkey.HotkeyMachine()
        self._key_down = False
        self._target_app = ""
        # Dictations are typed strictly in the order they were spoken, and never
        # into the middle of a recording: finished ones wait in _ready.
        self._seq = 0              # number of the latest dictation handed to a worker
        self._next = 1             # number of the next dictation to deliver
        self._ready = {}           # number -> ("text", text) or ("fail", message)
        self._unsaved_text = None  # the last text when History is turned off

    # -- input from the platform ----------------------------------------------------

    def hotkey(self, is_down):
        """The hotkey's current state, on every change of modifier keys."""
        down = is_down and not self._key_down
        if is_down == self._key_down and not down:
            return                 # another modifier changed; ours did not
        self._key_down = is_down
        now = time.time()
        self.act(self.machine.key_down(now) if down else self.machine.key_up(now))

    def other_key(self):
        self.act(self.machine.other_key(time.time()))

    def escape(self):
        self.act(self.machine.escape(time.time()))

    def mouse(self):
        self.act(self.machine.other_key(time.time()))

    def frame(self):
        if self.machine.recording:
            self.pill.push_levels(self.audio.take_levels())
            self.act(self.machine.tick(time.time()))

    def act(self, action):
        if action == hotkey.START:
            self._begin()
        elif action == hotkey.LOCK:
            self.log("locked")
            self.pill.show_locked()
        elif action == hotkey.FINISH:
            self._finish()
        elif action == hotkey.CANCEL:
            self.log("cancelled")
            self.abort()

    # -- menu actions -------------------------------------------------------------------

    def copy_last(self):
        text = self._last_text()
        if text:
            self.inject.copy_text(text)
            self.pill.show_message("Copied last dictation", warn=False)
        else:
            self.pill.show_message("No dictation yet")

    def _last_text(self):
        return library.last_text() if config.get("history") else self._unsaved_text

    def last_text(self):
        text = self._last_text()
        if not text:
            self.pill.show_message("No dictation yet")
        return text

    def retry_last(self):
        if self.working or self.machine.recording:
            return
        self._target_app, self._target_name = "", ""
        if config.get("history"):
            last = library.latest()
            if last is None or not last.get("audio"):
                self.pill.show_message("No recording to retry")
                return
            self._submit(None, retry_id=last["id"])
            return
        try:
            pcm = read_wav(config.LAST_AUDIO)
        except Exception:
            self.pill.show_message("No recording to retry")
            return
        self._submit(pcm, retry_id="last.wav")

    # -- recording lifecycle ---------------------------------------------------------

    @property
    def working(self):
        """Dictations handed to a worker and not yet delivered."""
        return self._seq - self._next + 1

    @property
    def recording(self):
        return self.machine.recording

    def _begin(self):
        self._target_app = self.inject.frontmost_app()
        try:
            self._target_name = self.inject.frontmost_app_name()
        except Exception:
            self._target_name = ""
        t0 = time.time()
        if not self.audio.start():
            self.log(f"microphone error: {self.audio.error}")
            self.machine.reset()
            self.pill.show_message("Microphone unavailable")
            return
        self.log(f"mic open in {(time.time() - t0) * 1000:.0f} ms")
        transcribe.warm()
        self.pill.show_recording()

    def abort(self):
        self.machine.reset()
        self.audio.stop()
        self._flush()

    def _finish(self):
        pcm = self.audio.stop()
        if self.audio.dropped:
            self.log(f"audio overflowed {self.audio.dropped} times")
        if pcm is None or len(pcm) < transcribe.RATE * 0.3:
            self.log("too short to transcribe")
            self._flush()
            return
        self._submit(pcm)

    def _submit(self, pcm, retry_id=None):
        self._seq += 1
        threading.Thread(target=self._process,
                         args=(pcm, self._seq, retry_id, self._target_app, getattr(self, "_target_name", "")),
                         daemon=True).start()
        self._flush()

    # -- background work ----------------------------------------------------------------

    def _process(self, pcm, seq, retry_id, app_id, app_name):
        if retry_id and retry_id != "last.wav":
            kind, value = redo(retry_id, self.log, app_id)
            self.log("retried a recording" if kind == "ok" else f"retry failed: {value}")
            self.on_main(self._done, seq, ("text", value) if kind == "ok" else ("fail", value))
            return
        t0 = time.time()
        result = ("fail", ERRORS["error"])
        keep = config.get("history") and not retry_id
        entry_id = library.new_id(t0) if keep else None
        base = {"id": entry_id, "t": round(t0, 3), "app": app_name or "", "app_id": app_id or ""}
        saved = False
        try:
            if not retry_id:
                try:
                    wav = transcribe.to_wav(pcm)
                    base["audio_seconds"] = round(len(pcm) / transcribe.RATE, 2)
                    if keep:
                        saved = library.save_audio(entry_id, wav)
                    else:
                        with open(config.LAST_AUDIO, "wb") as f:
                            f.write(wav)
                        os.chmod(config.LAST_AUDIO, 0o600)
                except Exception as e:
                    self.log(f"could not save recording: {e}")
            raw, engine, seconds, alt = transcribe.transcribe(pcm, self.log)
            t1 = time.time()
            text = cleanup.cleanup(raw, app_id, self.log, alt)
            self.log(f"done: {seconds:.1f}s speech, stt {t1 - t0:.2f}s, "
                     f"cleanup {time.time() - t1:.2f}s, {len(text.split())} words via {engine}")
            if keep:
                library.add(dict(base, status="ok", text=text, raw=raw, engine=engine,
                                 seconds=round(seconds, 1)))
            else:
                self._unsaved_text = text
            if not config.get("mic_ok"):
                config.put("mic_ok", True)
            result = ("text", text)
        except transcribe.NoSpeech:
            self.log("no speech heard")
            if saved:
                library.delete([entry_id])           # nothing was said: keep no empty entry
            result = ("fail", "Didn't catch that")
        except transcribe.TranscribeError as e:
            self.log(f"transcription failed: {e.kind}")
            result = ("fail", ERRORS.get(e.kind, ERRORS["error"]))
            if saved:
                library.add(dict(base, status="failed", error=REASONS.get(e.kind, REASONS["error"]),
                                 text="", raw="", engine="", seconds=0))
        except Exception as e:
            self.log(f"error: {e}")
            traceback.print_exc()
            if saved:
                library.add(dict(base, status="failed", error=REASONS["error"], text="", raw="",
                                 engine="", seconds=0))
        self.on_main(self._done, seq, result)

    # -- delivery (UI thread) -----------------------------------------------------------

    def _done(self, seq, result):
        self._ready[seq] = result
        self._flush()

    def _flush(self):
        """Deliver every finished dictation that is next in line, then set the pill."""
        if self.machine.recording:
            return                          # never type into the middle of a recording
        texts, message = [], None
        while self._next in self._ready:
            kind, value = self._ready.pop(self._next)
            self._next += 1
            if kind == "text":
                texts.append(value)
            else:
                message = value
        if texts and self.inject.insert(" ".join(texts)) is None:
            message = f"Copied - press {self.paste_key} to paste"
        if self.working:
            self.pill.show_processing()
        elif message:
            self.pill.show_message(message, seconds=3.0)
        else:
            self.pill.hide()
