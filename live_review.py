"""Launch the live run with credentials entered privately in the terminal."""
from datetime import datetime, timezone
from getpass import getpass
import os
from pathlib import Path
import subprocess
import sys

def main():
    base = Path(__file__).resolve().parent
    env = os.environ.copy()
    for name in ("APIFY_TOKEN", "EXA_API_KEY"):
        if not env.get(name):
            if not sys.stdin.isatty():
                raise SystemExit("Open an interactive terminal to enter the two keys privately.")
            env[name] = getpass(f"Enter {name} (input hidden): ").strip()
            if not env[name]:
                raise SystemExit(f"{name} is required.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = base / "runs" / stamp
    result = subprocess.run([sys.executable, "agent.py", "live", "--out", str(out)], cwd=base, env=env)
    if (out / "report.html").exists():
        print("Report:", out / "report.html")
    return result.returncode

if __name__ == "__main__":
    sys.exit(main())
