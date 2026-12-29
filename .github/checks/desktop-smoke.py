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
assert sha(kit.read_bytes())=='1c7eb27eca30751221f4be33e77cbb05060d4d15afe48398593719e9e53cba48'
k="tools/cut_room_story.py"
with zipfile.ZipFile(kit) as data,zipfile.ZipFile(io.BytesIO(data.read("program.zip"))) as payload:patch=payload.read(k)
assert sha(patch)=="05c2adb72f0bfb0a76cf06ffbafa5a416d6c36ca9c0133504bb4e21020fe46ce"
(p/k).write_bytes(patch)
r["files"][k]=sha(patch)
k="web/film-timeline.css"
with zipfile.ZipFile(kit) as data,zipfile.ZipFile(io.BytesIO(data.read("program.zip"))) as payload:patch=payload.read(k)
assert sha(patch)=="b9a6c6097e7ba97a4bad6c2f04428c755ccfbaa1c4c23a679fe4c0689034fc72"
(p/k).write_bytes(patch)
r["files"][k]=sha(patch)
manifest.write_text(json.dumps(r))
verify("76e53ea3395df1e019fce92eca0377159fd485bb5b3ccbc63fa43e61243ee117")
print("Two-file candidate on disposable installed runtime. Rechecked every file.",flush=True)
