"""Return only the encrypted private receipt. Never attach artifacts to a public run."""
import json
import os
from pathlib import Path
import subprocess
import hashlib

REPO = "byStayo/silver-bullet-support"
STAGE = 499709534
RUN = str(int(os.environ["GITHUB_RUN_ID"]))
FILE = Path(os.environ["RUNNER_TEMP"]) / ("checks-" + RUN + ".sealed")


def state():
    response = subprocess.run(["gh", "api", f"repos/{REPO}/releases/{STAGE}"],
                              check=True, capture_output=True)
    obj = json.loads(response.stdout)
    if not obj["draft"] or obj["published_at"] or obj["id"] != STAGE:
        raise SystemExit("FAIL · unpublished result destination")
    return obj


def verify(obj):
    return any(a["name"] == FILE.name and a["state"] == "uploaded"
               and a["digest"] == "sha256:" + hashlib.sha256(FILE.read_bytes()).hexdigest()
               for a in obj["assets"])


def return_result():
    if not FILE.is_file() or not 28 < FILE.stat().st_size <= 4 * 1024**2:
        raise SystemExit("FAIL · private receipt")
    draft = state()
    if not verify(draft):
        subprocess.run(["gh", "release", "upload", draft["tag_name"], str(FILE), "-R", REPO],
                       capture_output=True, timeout=60)
        if not verify(state()):
            raise SystemExit("FAIL · private receipt delivery")
    print("PASS · private receipt")


if __name__ == "__main__":
    return_result()
