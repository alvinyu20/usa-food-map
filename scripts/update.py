"""Rebuild the site after any change, in the right order, and say what changed.

Usage: python scripts/update.py           (everything that needs it; only maps that changed are rebuilt)
       python scripts/update.py look      (after editing a rule: which restaurants it adds and removes. Builds no maps)
Then read the report, and commit if it looks right. To bring in new restaurant or Census data first, see the README.
"""
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEPS = ["matches", "build_scores", "test_scores", "build_cities", "build_extras", "build_stories", "rank_cities", "build_site"]
QUIET = {"test_scores", "build_extras", "build_stories"}  # their notes are only worth reading when they fail


def run(step, *args, quiet=False):
    t = time.time()
    r = subprocess.run([sys.executable, str(HERE / f"{step}.py"), *args], cwd=HERE.parent, capture_output=quiet, text=True)
    if r.returncode:
        raise SystemExit((r.stdout + r.stderr if quiet else "") + f"\n{step}.py stopped. Nothing after it was run, so don't publish.")
    print(f"-- {step}: {time.time() - t:.0f} seconds", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["look"]:
        run("matches")
        run("report", "rules")
    else:
        for s in STEPS:
            run(s, quiet=s in QUIET)
        run("report")
