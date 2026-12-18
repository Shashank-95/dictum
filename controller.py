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
import transcribe

ERRORS = {
    "offline": "Offline - saved, retry from the menu",
    "limit":   "Daily free limit reached - saved for retry",
    "auth":    "API key rejected - open Set up Dictum",
    "mic":     "No microphone access - open Set up Dictum",
    "error":   "Couldn't transcribe - saved, retry from the menu",
}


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
        text = config.last_text()
        if text:
            self.inject.copy_text(text)
            self.pill.show_message("Copied last dictation", warn=False)
        else:
            self.pill.show_message("No dictation yet")

    def last_text(self):
        text = config.last_text()
        if not text:
            self.pill.show_message("No dictation yet")
        return text

    def retry_last(self):
        if self.working or self.machine.recording:
            return
        try:
            with wave.open(config.LAST_AUDIO) as w:
                pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        except Exception:
            self.pill.show_message("No recording to retry")
            return
        self._target_app = ""
        self._submit(pcm, save_audio=False)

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
        self._submit(pcm, save_audio=True)

    def _submit(self, pcm, save_audio):
        self._seq += 1
        threading.Thread(target=self._process, args=(pcm, self._seq, save_audio),
                         daemon=True).start()
        self._flush()

    # -- background work ----------------------------------------------------------------

    def _process(self, pcm, seq, save_audio):
        t0 = time.time()
        result = ("fail", ERRORS["error"])
        try:
            if save_audio:
                try:
                    with open(config.LAST_AUDIO, "wb") as f:
                        f.write(transcribe.to_wav(pcm))
                    os.chmod(config.LAST_AUDIO, 0o600)
                except Exception as e:
                    self.log(f"could not save recording: {e}")
            raw, engine, seconds, alt = transcribe.transcribe(pcm, self.log)
            t1 = time.time()
            text = cleanup.cleanup(raw, self._target_app, self.log, alt)
            self.log(f"done: {seconds:.1f}s speech, stt {t1 - t0:.2f}s, "
                     f"cleanup {time.time() - t1:.2f}s, {len(text.split())} words via {engine}")
            config.add_history(text, raw, engine, seconds)
            if not config.get("mic_ok"):
                config.put("mic_ok", True)
            result = ("text", text)
        except transcribe.NoSpeech:
            self.log("no speech heard")
            result = ("fail", "Didn't catch that")
        except transcribe.TranscribeError as e:
            self.log(f"transcription failed: {e.kind}")
            result = ("fail", ERRORS.get(e.kind, ERRORS["error"]))
        except Exception as e:
            self.log(f"error: {e}")
            traceback.print_exc()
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
