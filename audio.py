"""Microphone capture using sounddevice (ships its own PortAudio)."""

import threading
from collections import deque

import numpy as np
import sounddevice as sd

RATE      = 16000
_CHANNELS = 1
_BLOCK    = 512          # 32 ms blocks: smooth level meter, low start latency


class AudioCapture:
    def __init__(self):
        self._stream  = None
        self._frames  = []
        self._lock    = threading.Lock()
        self._active  = False
        self._pending = deque(maxlen=64)   # levels not yet drawn by the pill
        self.dropped  = 0                  # input overflows in this recording
        self.error    = None

    def take_levels(self):
        """Loudness values captured since the last call (for the waveform)."""
        out = []
        while True:
            try:
                out.append(self._pending.popleft())
            except IndexError:
                return out

    def start(self):
        """Begin recording. Returns False if the microphone cannot be opened."""
        self._frames = []
        self._pending.clear()
        self.dropped = 0
        self.error = None
        for attempt in (0, 1):
            try:
                self._stream = sd.InputStream(
                    samplerate=RATE,
                    channels=_CHANNELS,
                    dtype="int16",
                    blocksize=_BLOCK,
                    latency="low",
                    callback=self._cb,
                )
                self._active = True
                self._stream.start()
                return True
            except Exception as e:
                self._active = False
                self._stream = None
                self.error = str(e)
                if attempt == 0:
                    # Headphones were plugged in or removed since the device
                    # list was read: read it again and try once more.
                    try:
                        sd._terminate()
                        sd._initialize()
                    except Exception:
                        pass
        return False

    def _cb(self, indata, _frames, _time, status):
        if not self._active:
            return
        if status and status.input_overflow:
            self.dropped += 1
        with self._lock:
            self._frames.append(indata.copy())
        rms = float(np.sqrt(np.mean(indata.astype(np.float32) ** 2)))
        # Map roughly -50 dBFS..-12 dBFS onto 0..1 so quiet speech still moves.
        db = 20.0 * np.log10(max(rms, 1.0) / 32768.0)
        self._pending.append(min(1.0, max(0.0, (db + 50.0) / 38.0)))

    def stop(self):
        """Stop and return the recording as a 1-D int16 array (or None)."""
        self._active = False
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass
        with self._lock:
            frames, self._frames = self._frames, []
        if not frames:
            return None
        return np.concatenate(frames, axis=0).reshape(-1)
