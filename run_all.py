"""Run the whole analysis with one command:

    python run_all.py              # real data, results in outputs/
    python run_all.py --simulated  # made-up data, to check the setup works; results in simulated/

Notebook 01 builds the database first; the other five only read it, so they run at the same time.
"""
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SIM = "--simulated" in sys.argv


def run(nb):
    t = time.time()
    # simulated runs are saved elsewhere, so they never end up inside the real notebooks
    target = ["--output-dir", str(ROOT / "simulated" / "notebooks")] if SIM else ["--inplace"]
    r = subprocess.run([sys.executable, "-m", "jupyter", "nbconvert", "--to", "notebook", "--execute", *target, nb.name],
                       cwd=nb.parent, capture_output=True, text=True, env={**os.environ, "PROMO_SIMULATED": "1" if SIM else "0"})
    print(f"{'done  ' if r.returncode == 0 else 'FAILED'} {nb.name} ({time.time() - t:.0f}s)", flush=True)
    if r.returncode:
        print(r.stderr[-2500:])
    return r.returncode == 0


if __name__ == "__main__":
    if not SIM and not list((ROOT / "data/raw/dunnhumby").glob("*.xlsx")):
        sys.exit("No workbook found. Follow data/raw/dunnhumby/README.md, or try: python run_all.py --simulated")
    first, *rest = sorted((ROOT / "notebooks").glob("0*.ipynb"))
    ok = run(first)
    if ok:
        with ThreadPoolExecutor(3) as pool:
            ok = all(list(pool.map(run, rest)))
    sys.exit(0 if ok else 1)
