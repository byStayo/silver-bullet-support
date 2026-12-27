"""Do not expose private application output, dumps, or source in public test logs."""
import os
from pathlib import Path
import re
import subprocess
import sys


def run():
    check, app = sys.argv[1], Path(sys.argv[2])
    if check not in {"desktop-smoke", "shared-library", "desktop-render"}:
        raise SystemExit("Unknown check")
    if {"GH_TOKEN", "GITHUB_TOKEN"}.intersection(os.environ):
        raise SystemExit("Do not pass repository credentials to the installed application")
    exe = app / ("python/python.exe" if os.name == "nt" else "Contents/Resources/python/bin/python3")
    cmd = [exe, "-B", "-u", Path(__file__).with_name(check + ".py"), app]
    if check == "desktop-smoke":
        cmd.append("1.1.7.1227" if os.name == "nt" else "1.1.5")
    result = subprocess.run(cmd, cwd=os.environ["RUNNER_TEMP"], stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, timeout=480)
    if result.returncode:
        # Report only a line number in this public test, never program
        # output, generated input, a traceback or any internal path.
        frames = re.findall(re.escape(check + '.py') + r'".*?line (\d{1,5})\b',
                            result.stderr.decode('utf-8', 'replace'))
        at = (" check line " + frames[-1]) if frames else ""
        raise SystemExit("FAIL · " + check + at)
    print("PASS · " + check)


if __name__ == "__main__":
    run()
