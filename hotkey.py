"""
Hotkey logic as a pure state machine (no AppKit here, so it is unit-testable).

  Hold the key            push-to-talk: speak, release to finish
  Double-tap the key      lock: speak hands-free, tap once to finish
  Esc                     cancel
  Key + any other key     it was a shortcut (e.g. Option+Arrow): cancel quietly
  Single quick tap        ignored (no accidental dictations)

Feed it events with timestamps; it returns one of the actions below.
"""

# name -> (label, key code, modifier flag)
KEYS = {
    "left_option":   ("Left Option",   58, 1 << 19),
    "right_option":  ("Right Option",  61, 1 << 19),
    "right_command": ("Right Command", 54, 1 << 20),
    "left_control":  ("Left Control",  59, 1 << 18),
    "fn":            ("Fn / Globe",    63, 1 << 23),
}

IDLE, HOLD, TAP_WAIT, LOCKED = "idle", "hold", "tap_wait", "locked"

START, FINISH, CANCEL, LOCK = "start", "finish", "cancel", "lock"

TAP_MAX      = 0.30    # a press shorter than this is a tap, not a hold
DOUBLE_GAP   = 0.40    # second tap must begin within this after the first ends
MAX_SECONDS  = 20 * 60 # safety stop for a forgotten locked recording


class HotkeyMachine:
    def __init__(self):
        self.state = IDLE
        self._t_down = 0.0
        self._t_up = 0.0
        self._t_start = 0.0

    @property
    def recording(self):
        return self.state != IDLE

    def key_down(self, t):
        if self.state == IDLE:
            self.state = HOLD
            self._t_down = self._t_start = t
            return START
        if self.state == TAP_WAIT:
            self.state = LOCKED
            return LOCK
        if self.state == LOCKED:
            self.state = IDLE
            return FINISH
        return None

    def key_up(self, t):
        if self.state == HOLD:
            if t - self._t_down < TAP_MAX:
                self.state = TAP_WAIT
                self._t_up = t
                return None
            self.state = IDLE
            return FINISH
        return None

    def other_key(self, t):
        """Any non-modifier key or mouse click while the hotkey is down."""
        if self.state in (HOLD, TAP_WAIT):
            self.state = IDLE
            return CANCEL
        return None

    def escape(self, t):
        if self.state != IDLE:
            self.state = IDLE
            return CANCEL
        return None

    def tick(self, t):
        if self.state == TAP_WAIT and t - self._t_up > DOUBLE_GAP:
            self.state = IDLE
            return CANCEL                    # lone tap: discard silently
        if self.state in (HOLD, LOCKED) and t - self._t_start > MAX_SECONDS:
            self.state = IDLE
            return FINISH
        return None

    def reset(self):
        self.state = IDLE
