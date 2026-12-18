# Dictum

Voice dictation for Mac and Windows. Hold a key, talk, let go: Dictum types what
you meant, without the ums, the restarts and the second thoughts, wherever your
cursor is.

Download: https://saydictum.vercel.app

## How it works

- **Hold** left Option (Mac) or left Alt (Windows) and speak; let go to type.
  **Double-tap** to dictate hands-free, tap once to finish. **Esc** cancels.
- Two speech engines hear every dictation at once: Groq Whisper (preferred) and
  Deepgram (backup). A stalled connection to one costs nothing.
- An LLM on Groq turns what was heard into what you meant: fillers and stutters
  removed, self-corrections applied ("Tuesday, no, Wednesday" becomes
  "Wednesday"), spoken lists become lists, and your own vocabulary is spelled right.
- The text is pasted into the focused app and your clipboard is put back.
- **Hinglish**: set Language to Hinglish and speak Hindi, English or a mix.
  Dictum writes it in English letters the way you would type it in chat,
  keeping your own words ("Kal ki meeting cancel kar do, hum Friday ko sync karenge").

## The Dictum window

Open it from the menu bar (Mac) or system tray (Windows).

- **History**: every dictation by day, with its recording. Search by word or
  pick a day on the calendar; play, copy, transcribe again or delete. Failed
  dictations keep their recording for retry.
- **Dictionary**: names and terms Dictum should always spell your way. Add a
  word, or switch on "Correct a misspelling" for something it keeps getting
  wrong. Edit, delete, search, or import a .csv.
- **Settings**: hotkey, language, clean-up, clipboard, start at login, how long
  recordings are kept, speech keys.

## Privacy

Dictum has no server of its own. Audio goes from your computer straight to Groq
and Deepgram under **your own** free API keys, which are kept in the macOS
Keychain or Windows Credential Manager. Your dictation history stays on your
computer: recordings are kept for 30 days unless you choose otherwise, and the
text until you delete it. The website only asks for a Google sign-in to download.

## Layout

| Path | What it is |
|---|---|
| `transcribe.py`, `cleanup.py`, `keys.py`, `config.py`, `keychain.py` | speech, clean-up, keys, settings (shared) |
| `controller.py`, `hotkey.py`, `pill_model.py` | the dictation lifecycle, the hotkey gestures, the pill's motion (shared) |
| `setup_page.py`, `setup_logic.py` | the first-run setup window (shared) |
| `home_page.py`, `home_logic.py`, `library.py`, `dictionary.py` | the Dictum window: History, Dictionary, Settings, and their storage (shared) |
| `hinglish.py` | Hindi script to English letters when no clean-up model can be reached (shared) |
| `home_window.py` | the Dictum window on the Mac (`win/home_win.py` on Windows) |
| `app.py`, `indicator.py`, `inject.py`, `onboarding.py` | the Mac app |
| `win/` | the Windows app |
| `packaging/` | Mac app bundle, Windows installer, signed updates |
| `site/` | the website (static pages + Google sign-in + gated download on Vercel) |
| `tests/` | unit, fuzz, soak, network-failure, history and dictionary tests; `tests/hinglish_corpus.py` grades Hinglish output; `tests/windows/` runs on Windows |

## Building

**Mac** (Apple Silicon, macOS 14+): `bash packaging/build.sh` makes
`dist/Dictum.app` and `dist/Dictum.dmg`. Offline QA: `bash tests/qa.sh`.

**Windows** (10 and 11, x64): built and tested on GitHub Actions
(`.github/workflows/windows.yml`), which produces `Dictum-Setup.exe`. Locally:
install `packaging/windows/requirements-*.txt` and Inno Setup 6, then run
`packaging\windows\build.ps1`.

Installed copies update themselves with code packages signed by the publisher's
key; `packaging/update_key.pem` is the public half that checks them.

## License

MIT
