"""Install an authenticated, generated-data test kit in the disposable runner only."""
import os
from pathlib import Path
import subprocess
import sys
import zipfile


def run():
    if set(os.environ).intersection({"GH_TOKEN", "GITHUB_TOKEN", "CHECK_KEY"}):
        raise SystemExit("FAIL · test isolation")
    temp = Path(os.environ["RUNNER_TEMP"])
    bundle = temp / "checks.zip"
    root = temp / "trial"
    root.mkdir(mode=0o700)
    with zipfile.ZipFile(bundle) as files:
        names = files.namelist()
        if len(set(names)) != len(names) or sum(z.file_size for z in files.infolist()) > 160 * 1024**2:
            raise SystemExit("FAIL · package manifest")
        for item in files.infolist():
            path = Path(item.filename)
            if path.is_absolute() or ".." in path.parts or item.is_dir() or path == Path("."):
                raise SystemExit("FAIL · package paths")
            dest = Path(files.extract(item, path=root))
            dest.chmod(0o700 if item.external_attr >> 16 & 0o111 else 0o600)
    bundle.unlink()
    # The test process gets no Actions variables, event files, outputs or credentials.
    allowed = {"HOME", "PATH", "USER", "LANG", "TMPDIR", "SHELL", "DEVELOPER_DIR"}
    if os.name == "nt":
        allowed |= {"TEMP", "TMP", "LOCALAPPDATA", "USERPROFILE", "PROGRAMFILES", "PROGRAMFILES(X86)",
                    "PROGRAMDATA", "COMMONPROGRAMFILES", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE",
                    "COMSPEC", "APPDATA", "PATHEXT", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS",
                    "COMPUTERNAME", "USERNAME", "ALLUSERSPROFILE", "HOMEPATH", "HOMEDRIVE"}
    env = {k: v for k, v in os.environ.items() if k in allowed}
    result = subprocess.run([sys.executable, "-B", "check.py"], cwd=root, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2100)
    if result.returncode or not (root / "result.json").is_file():
        raise SystemExit("FAIL · private checks")
    print("PASS · private checks")


if __name__ == "__main__":
    run()
