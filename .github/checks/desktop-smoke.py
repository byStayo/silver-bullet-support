from pathlib import Path
import sys,os,hashlib,json,zipfile,io,tempfile,subprocess,shutil,unittest,wave
from unittest.mock import Mock
assert __debug__ and sys.platform=="win32" and os.environ.get("GITHUB_ACTIONS")=="true" and not os.environ.get("GH_TOKEN")
root=Path(os.environ["ProgramFiles"])/"Silver Bullet"
p=root/"program"
def sha(b):return hashlib.sha256(b).hexdigest()
manifest=p/"app-files.json"
r=json.loads(manifest.read_bytes())
def verify(before):
    assert len(r["files"])==624 and r["version"]=="1.2.3"
    assert all(sha((p/k).read_bytes())==v for k,v in r["files"].items())
    common={k:v for k,v in r["files"].items() if not k.startswith("tools/inspo-runtime/")}
    assert sha(json.dumps(dict(version="1.2.3",files=common),sort_keys=True).encode())==before
verify("f0ac41962eb4b17199039a49414d12f47f8169cdb5d7d4c25ab967c81e7b1919")
kit=Path(os.environ['RUNNER_TEMP'])/'update.zip'
assert sha(kit.read_bytes())=='175f055228f7b957fe6e34015ff9484a7f79e264526977122761a7c973101271'
k="tools/cut_room_story.py"
with zipfile.ZipFile(kit) as data,zipfile.ZipFile(io.BytesIO(data.read("program.zip"))) as payload:patch=payload.read(k)
assert sha(patch)=="05c2adb72f0bfb0a76cf06ffbafa5a416d6c36ca9c0133504bb4e21020fe46ce"
(p/k).write_bytes(patch)
r["files"][k]=sha(patch)
manifest.write_text(json.dumps(r))
verify("b39f50eeff162ea92f7ebf157d421a747dbaf0941c3d0c724d827f21dc79ff59")
print("One-file candidate on disposable installed runtime. Rechecked every file.",flush=True)
