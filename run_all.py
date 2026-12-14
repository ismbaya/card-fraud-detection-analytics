"""
run_all.py - rebuild everything in order: clean -> SQL -> model -> Excel -> Power BI.
Run from the repo root:  python run_all.py
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
steps = sorted(p for p in (ROOT / "python").glob("[0-9][0-9]_*.py"))
for step in steps:
    print(f"\n=== {step.name}")
    subprocess.run([sys.executable, str(step)], cwd=ROOT, check=True)
print("\nDone.")
