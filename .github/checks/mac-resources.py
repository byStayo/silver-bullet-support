"""Check the 1.2.2 shared release with the unchanged public Apple silicon runtime.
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
_,shared=checked(common,"1.2.2","9529f397efc9ecc5a5a4e90afd881dc84cf559051146dfe631a895e99e1141be",619)
bundle=temp/"MacTest"
program=bundle/"program"
program.mkdir(parents=True)
for child in resources.iterdir():
    if child.name!="program":
        (bundle/child.name).symlink_to(child)
native={k:v for k,v in prev["files"].items() if k.startswith("tools/inspo-runtime/")}
assert len(native)==2
for src,contents in [(common,shared),(original,native)]:
    for key in contents:
        (program/key).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(src/key,program/key)
(program/"app-files.json").write_text(json.dumps(dict(prev,version="1.2.2",files={**shared,**native}),sort_keys=True))
checked(program,"1.2.2","9529f397efc9ecc5a5a4e90afd881dc84cf559051146dfe631a895e99e1141be",619)
print("Staged 621 files outside the signed application. This checks the program only.",flush=True)
