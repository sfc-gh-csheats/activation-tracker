"""REFRESH preparation in one call: everything before the readers, run in parallel where it is safe.

  python3 refresh_prep.py -c <conn> -o <scratch_dir> [--run-id <uuid>] [--today YYYY-MM-DD]

Phase A (parallel): onboard.py identity, onboard.py detect.
Phase B (only if new accounts): onboard.py prepare (kickoff/edition/journey seed, needed before the work list).
Phase C (parallel): diff_sources.py -> worklist.json, housekeeping.py consumption + healthy,
                    save_snapshot.py start, insights_scan.py -> scan.json, live_cache.py (warms the app's stored live reads).
Writes <scratch_dir>/prep.json (run_id, new accounts, counts, to_read, per-step status and output tail) and prints a
compact summary. Each step is the same bundled script a human would run, so behaviour is unchanged; only the waiting is.
A failed step is reported (never hidden) and the others still finish; the caller decides whether that blocks the run.
"""
import argparse
import json
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(name, args):
    p = subprocess.run([sys.executable, str(HERE / args[0])] + args[1:], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    out = (p.stdout or "") + (("\n" + p.stderr) if p.returncode and p.stderr else "")
    return name, {"ok": p.returncode == 0, "code": p.returncode, "tail": out.strip()[-1500:]}


def parallel(jobs):
    with ThreadPoolExecutor(max_workers=len(jobs)) as ex:
        return dict(ex.map(lambda j: run(*j), jobs))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--connection", required=True)
    ap.add_argument("-o", "--out", required=True, help="scratch folder")
    ap.add_argument("--run-id", default=str(uuid.uuid4()))
    ap.add_argument("--today", help="owner's local date YYYY-MM-DD (pass it in cloud runs: the sandbox clock is UTC)")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    c = ["-c", a.connection]
    steps = parallel([("identity", ["onboard.py"] + c + ["identity"]),
                      ("detect", ["onboard.py"] + c + ["detect"])])
    new = 0
    try:
        new = json.loads(steps["detect"]["tail"].splitlines()[0])["new_accounts"]
    except (ValueError, KeyError, IndexError):
        pass
    if new:
        steps.update(parallel([("prepare", ["onboard.py"] + c + ["prepare"])]))
    steps.update(parallel([
        ("worklist", ["diff_sources.py"] + c + ["-o", str(out / "worklist.json")]),
        ("consumption", ["housekeeping.py"] + c + ["consumption"] + (["--today", a.today] if a.today else [])),
        ("healthy", ["housekeeping.py"] + c + ["healthy"]),
        ("snapshot_start", ["save_snapshot.py"] + c + ["start", "--run-id", a.run_id]),
        ("scan", ["insights_scan.py"] + c + ["-o", str(out / "scan.json")] + (["--as-of-date", a.today] if a.today else [])),
        ("live_cache", ["live_cache.py"] + c),
    ]))
    to_read = None
    if (out / "worklist.json").exists():
        w = json.load(open(out / "worklist.json"))
        to_read = w.get("to_read")
    prep = {"run_id": a.run_id, "new_accounts": new, "to_read": to_read,
            "failed": [k for k, v in steps.items() if not v["ok"]], "steps": steps}
    json.dump(prep, open(out / "prep.json", "w"), indent=1)
    print(json.dumps({"run_id": a.run_id, "new_accounts": new, "to_read": to_read, "failed": prep["failed"]}))
    for k in ("detect", "prepare", "worklist"):
        if k in steps:
            print(f"--- {k}\n{steps[k]['tail'][-1200:]}")
    sys.exit(1 if prep["failed"] else 0)


if __name__ == "__main__":
    main()
