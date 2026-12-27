"""Fetch only an exact private QA package. Never write to a release or list download links."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

REPO = "byStayo/silver-bullet-support"
STAGE = 499709534
FILES = {
    "check-i": ("input.sealed", 10127270, "118f36535de3c489af6ece71b705790efb6ed4ca41e0c41df4576903bb58615f"),
    "check-p": ("input.sealed", 21410164, "b071050baceabf7fa4081a771a748b95883a75eaf0af687616b89ff48db52876"),
    "win": ("setup.exe", 1471246684, "dc4e7862b89324eef56230013659b76a9f15c9fc50dabe4410a464b890b8d165"),
    "mac": ("test.dmg", 1316557024, "4cc57052a77d6df08d96dbcef0fec6d422a5c33751a699cff49cea46fdeacbf2"),
}


ALIASES = {"check-p": "check-p4", "check-i": "check-i2"}


def read(path, binary=False):
    cmd = ["gh", "api", "--method", "GET", f"repos/{REPO}/releases/{path}"]
    if binary:
        cmd.extend(["--header", "Accept: application/octet-stream"])
    options = {}
    if binary and sys.platform == 'darwin':
        # Pass the ephemeral repository credential by stdin. curl removes
        # Authorization on the redirect to the asset storage host.
        cmd = ["/usr/bin/curl", "-q", "--fail", "--silent", "--show-error", "--location",
               "--max-redirs", "1", "--proto", "=https", "--proto-redir", "=https",
               "--config", "-", "--header", "Accept: application/octet-stream",
               f"https://api.github.com/repos/{REPO}/releases/{path}"]
        options["input"] = ('header = "Authorization: Bearer ' + os.environ["GH_TOKEN"] + '"\n').encode()
    # GET only. Do not replay a denied or missing draft or let gh print a
    # redirect to a private asset. Recheck every part before use.
    for attempt in range(3):
        try:
            data = subprocess.run(cmd, capture_output=True, timeout=120, **options)
        except subprocess.TimeoutExpired:
            status = "timeout"
        else:
            if data.returncode == 0:
                return data.stdout if binary else json.loads(data.stdout)
            status = next((code for code in ("401", "403", "404", "429", "500", "502", "503", "504")
                           if ("HTTP " + code).encode() in data.stderr or
                           ("returned error: " + code).encode() in data.stderr), f"transport {data.returncode}")
            if status in ("401", "403", "404"):
                break
        if attempt < 2:
            time.sleep(2 ** attempt)
    raise RuntimeError("Draft access " + status)


def draft():
    stage = read(STAGE)
    if not stage["draft"] or stage["published_at"] or stage["id"] != STAGE:
        raise RuntimeError("Expected an unpublished QA draft")
    return {asset["name"]: asset for asset in stage["assets"]}


def download(kind):
    destination, size, expected = FILES[kind]
    target = Path(os.environ["RUNNER_TEMP"]) / destination
    assets = draft()
    kind = ALIASES.get(kind, kind)
    total = hashlib.sha256()
    with target.open("xb") as out:
        sequence = 0
        while out.tell() < size:
            asset = assets.get(f"{kind}-{sequence:03d}.dat")
            if not asset or asset["state"] != "uploaded" or not 0 < asset["size"] <= 80 * 1024 * 1024:
                raise RuntimeError("Missing test package segment")
            part = read(f"assets/{int(asset['id'])}", binary=True)
            if len(part) != asset["size"] or "sha256:" + hashlib.sha256(part).hexdigest() != asset["digest"]:
                raise RuntimeError("Test package segment check failed")
            total.update(part)
            out.write(part)
            sequence += 1
    if target.stat().st_size != size or total.hexdigest() != expected:
        target.unlink()
        raise RuntimeError("Installer check failed")
    draft()
    print("PASS · private package and prescribed checksum")


if __name__ == "__main__":
    if os.environ.get("GITHUB_REPOSITORY") != REPO or os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch":
        raise SystemExit("Manual support checks only")
    download(sys.argv[1])
