"""Check the 1.2.3 shared release with the unchanged public Apple silicon runtime.
The candidate exists only in this disposable job. No keys, signing, or uploads.
"""
import hashlib, json, os, platform, shutil, sys
from pathlib import Path
assert __debug__ and platform.system()=="Darwin" and platform.machine()=="arm64"
temp=Path(os.environ["RUNNER_TEMP"]).resolve()
assert os.environ["GITHUB_ACTIONS"]=="true" and temp==Path.cwd()
common=temp/"program"
resources=temp/"Applications/Silver Bullet.app/Contents/Resources"
original=resources/"program"
def checked(root,version,expected,n):
    m=json.loads((root/"app-files.json").read_bytes())
    assert m["version"]==version and len(m["files"])==n+2
    files={}
    for key,sha in m["files"].items():
        p=root/key
        assert p.resolve().is_relative_to(root) and not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==sha
        if not key.startswith("tools/inspo-runtime/"):
            files[key]=sha
    assert len(files)==n
    assert hashlib.sha256(json.dumps(dict(files=files,version=version),sort_keys=True).encode()).hexdigest()==expected
    print("Verified",version,n,"shared files and two platform-specific files.",flush=True)
    return m,files
prev,_=checked(original,"1.1.5","4378e87fc03398e1780c77b175023149f7cdc12cd1261ce5b570ea67a5dda6d4",551)
import zipfile, io
assert not os.environ.get("GH_TOKEN") and not os.environ.get("GITHUB_TOKEN")
bundle=temp/"MacTest"
program=bundle/"program"
program.mkdir(parents=True)
for child in resources.iterdir():
    if child.name!="program":
        (bundle/child.name).symlink_to(child)
for key in prev["files"]:
    (program/key).parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(original/key,program/key)
with zipfile.ZipFile(temp/"kit.zip") as build:
    delta=build.read("program.zip")
assert hashlib.sha256(delta).hexdigest()=="296885aed9387c980df9983552d042861e11fb8f254bc99f050216a230debe19"
files=dict(prev["files"])
with zipfile.ZipFile(io.BytesIO(delta)) as update:
    assert len(set(update.namelist()))==len(update.namelist())==93
    for key in update.namelist():
        assert not key.startswith("tools/inspo-runtime/") and key not in ("desktop/home.py","app-files.json")
        dst=program/key
        assert dst.resolve()==dst and dst.is_relative_to(program) and not dst.is_symlink()
        dst.parent.mkdir(parents=True,exist_ok=True)
        data=update.read(key)
        files[key]=hashlib.sha256(data).hexdigest()
        dst.write_bytes(data)
(program/"app-files.json").write_text(json.dumps(dict(prev,version="1.2.3",files=files)))
checked(program,"1.2.3","f0ac41962eb4b17199039a49414d12f47f8169cdb5d7d4c25ab967c81e7b1919",622)
print("Staged the verified 624-file desktop program on the unchanged, signed runtime.",flush=True)
