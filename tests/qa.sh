#!/bin/bash
# Full offline QA: no API calls, nothing typed, your ~/.voicetype untouched.
#   bash tests/qa.sh          about 12 minutes
#   bash tests/qa.sh quick    about 3 minutes
# Real-service accuracy is separate (it spends free quota): python tests/corpus.py run
cd "$(dirname "$0")/.."
PY=.venv/bin/python
fail=0
run() { echo; echo "== $1"; shift; "$@" || fail=1; }
run "unit checks"            $PY tests/test_units.py
run "hotkey behaviour"       $PY tests/test_hotkey.py
run "key recognition"        $PY tests/test_keys.py
run "setup window"           $PY tests/test_setup_window.py
run "hotkey fuzz"            $PY tests/fuzz_hotkey.py $([ "$1" = quick ] && echo 100000)
run "app soak"               $PY tests/soak_app.py $([ "$1" = quick ] && echo 40 || echo 150)
run "history and dictionary" $PY tests/test_home.py $1
run "network stress"         $PY tests/stress_sim.py $1
echo; [ $fail = 0 ] && echo "QA PASSED" || echo "QA FAILED"
exit $fail
