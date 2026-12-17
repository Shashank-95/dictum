"""End-to-end check on wav files: python tests/run_pipeline.py a.wav [b.wav ...]"""
import sys, os, time, wave
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, transcribe, cleanup
for path in sys.argv[1:]:
    w = wave.open(path); pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16); w.close()
    logs = []
    t0 = time.time()
    try:
        raw, engine, secs, alt = transcribe.transcribe(pcm, logs.append)
    except Exception as e:
        print(f"\n## {os.path.basename(path)}: {type(e).__name__} {e} | {logs}"); continue
    t1 = time.time(); out = cleanup.cleanup(raw, "", logs.append, alt); t2 = time.time()
    print(f"\n## {os.path.basename(path)} ({len(pcm)/16000:.0f}s audio, {secs:.0f}s speech) stt {t1-t0:.2f}s + cleanup {t2-t1:.2f}s = {t2-t0:.2f}s via {engine}")
    print("   log:", " | ".join(logs))
    print(f"   raw   ({len(raw.split())}w): {raw if len(raw)<500 else raw[:200]+' ... '+raw[-260:]}")
    print(f"   final ({len(out.split())}w): {out if len(out)<700 else out[:300]+' ... '+out[-420:]}")
