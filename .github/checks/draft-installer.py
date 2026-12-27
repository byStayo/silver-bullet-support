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
    "mac1227": ("review.dmg", 1314043857, "02570faba5bbbb50b44b894a1143e65cf9a55edef156d5f07af5289874234d81"),
    "win1227": ("setup.exe", 1471214724, "7f605925e8bdf900c03c512e343ed119d66b7e9ae961ab7f50d8fa4ae445882b"),
    "check-w": ("input.sealed", 9860678, "a130d8423f95026cf8274186c63c29afb1285e07872710331399babb7b8dd370"),
    "mac117": ("desktop.dmg", 1311641766, "54b82c6b6fb0b218fb903154cae60a6aab15e97011001fe9197fc533f2565fb2"),
    "check-i": ("input.sealed", 11860459, "12cb3de458cd0f2bab41cb8f52b4ea8e067c0a27731ff2ce014c550c3d79b523"),
    "check-p": ("input.sealed", 6293441, "7693464e06820adb9beb41501eb706ece81f9fc0a2fb9cdd6250cbc22261cfcd"),
    "win": ("original.exe", 1471246684, "dc4e7862b89324eef56230013659b76a9f15c9fc50dabe4410a464b890b8d165"),
    "mac": ("test.dmg", 1316557024, "4cc57052a77d6df08d96dbcef0fec6d422a5c33751a699cff49cea46fdeacbf2"),
}


ALIASES = {"check-p": "check-p32", "check-i": "check-i48", "check-w": "check-w6"}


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
    kind = sys.argv[1]
    download(kind)
    # Only the desktop export check needs the second verified installer.
    if kind == "check-i" and ALIASES[kind] in ("check-i30", "check-i43", "check-i45"):
        download("mac117")
    if kind == "check-i" and ALIASES[kind] == "check-i45":
        download("mac1227")
