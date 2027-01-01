"""`python state.py merge` as the workflow's commit step runs it."""
import json
import os
import subprocess
import sys
import time

import config
import state

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOW = time.time()
DAY = 86400


def _write(path, data):
    with open(path, "w") as f:
        json.dump(data, f)


def test_merge_file_prunes_keys_main_still_has(tmp_path):
    # main's seen.json is never pruned in place: the bot prunes its own copy,
    # then the workflow resets to main and merges that copy back in.
    old = int(NOW - (config.SEEN_PRUNE_DAYS + 30) * DAY)
    main = {"old|job|new york": old, "kept|job|new york": int(NOW - DAY),
            "__source__|simplify": old}
    run = state.prune(dict(main), NOW)
    run["new|job|seattle"] = int(NOW)
    run["__source__|simplify"] = int(NOW)
    seen_path, run_path = tmp_path / "seen.json", tmp_path / "run.json"
    _write(seen_path, main)
    _write(run_path, run)

    merged = state.merge_file(str(run_path), str(seen_path), now=NOW)

    assert "old|job|new york" not in merged
    assert set(merged) == {"kept|job|new york", "new|job|seattle", "__source__|simplify"}
    assert merged["__source__|simplify"] == int(NOW)  # newer timestamp wins
    assert json.loads(seen_path.read_text()) == merged


def test_merge_keeps_keys_another_run_added(tmp_path):
    # A run that finished while this one was posting added keys to main.
    main = {"other_run|job|boston": int(NOW)}
    run = {"this_run|job|austin": int(NOW)}
    _write(tmp_path / "seen.json", main)
    _write(tmp_path / "run.json", run)
    merged = state.merge_file(str(tmp_path / "run.json"), str(tmp_path / "seen.json"))
    assert set(merged) == {"other_run|job|boston", "this_run|job|austin"}


def test_merge_cli_prunes(tmp_path):
    old = int(time.time() - (config.SEEN_PRUNE_DAYS + 1) * DAY)
    _write(tmp_path / "seen.json", {"old|job|nyc": old, "fresh|job|nyc": int(time.time())})
    _write(tmp_path / "run.json", {"fresh|job|nyc": int(time.time())})
    subprocess.run([sys.executable, os.path.join(ROOT, "state.py"), "merge", "run.json"],
                   cwd=tmp_path, check=True)
    assert set(json.loads((tmp_path / "seen.json").read_text())) == {"fresh|job|nyc"}
