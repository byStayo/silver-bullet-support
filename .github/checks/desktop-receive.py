"""Read a pinned desktop artifact in an owner-dispatched installer check."""
import hashlib,json,os,sys,subprocess
from pathlib import Path
from urllib.request import urlopen

repo="byStayo/silver-bullet-support"
temp=Path(os.environ["RUNNER_TEMP"]).resolve()
assert __debug__ and os.environ["GITHUB_REPOSITORY"].lower()==repo.lower()
assert os.environ["GITHUB_ACTOR"].lower()==os.environ["GITHUB_TRIGGERING_ACTOR"].lower()=="bystayo"
kind=sys.argv[1]
tag='v1.2.3-mac' if kind in ('mac','published-mac') else 'v1.2.3'
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):h.update(chunk)
    return h.hexdigest()
def api(path,**options):
    return subprocess.check_output(["gh","api","repos/"+repo+path],**options)
def candidate():
    drafts=json.loads(api("/releases?per_page=100"))
    matches=[r for r in drafts if r["tag_name"]==tag and r["draft"] and r["prerelease"]]
    assert len(matches)==1
    if kind=="prepare":
        assert matches[0]['target_commitish']=="885b2975cb5b0c851099054bf7bbc7382954a1ba" and matches[0]['id']==501872035
    else:
        assert matches[0]['target_commitish']==os.environ["GITHUB_SHA"]
    return matches[0]
def draft_file(asset,out):
    with out.open("xb") as f:
        subprocess.run(["gh","api","-H","Accept: application/octet-stream","repos/"+repo+"/releases/assets/"+str(asset["id"])],stdout=f,check=True,timeout=560)
    assert out.stat().st_size==asset["size"] and "sha256:"+digest(out)==asset["digest"]
win="Silver-Bullet-Setup-1.2.3-Windows-x64.exe"
mac="Silver-Bullet-1.2.3-macOS-arm64.dmg"
if kind=="prepare":
    release=candidate()
    a,=[a for a in release["assets"] if a["name"]==win]
    assert a["state"]=="uploaded" and a["id"]==962847001 and a["size"]==1471554132 and a["digest"]=="sha256:85c8162c237c63351886046e2ec167a941aa7e72441acc59c14fb46981e5114a"
    draft_file(a,temp/"setup.exe")
    print("Verified the unchanged draft installer from the first build.",flush=True)
elif kind=="mac":
    asset,=[a for a in candidate()["assets"] if a["name"]==mac]
    assert asset["state"]=="uploaded"
    draft_file(asset,temp/mac)
    print("Checked the unpublished Mac disk image.",flush=True)
elif kind in ("published-win","published-mac"):
    name=win if kind=="published-win" else mac
    dest=temp/("setup.exe" if name==win else name)
    prefix="https://github.com/"+repo+"/releases/download/"+tag+"/"
    with urlopen(prefix+"SHA256SUMS.txt",timeout=45) as stream:
        checks={file:sha for sha,file in (line.split() for line in stream.read(2048).decode().strip().splitlines())}
    subprocess.run(["curl","--fail","--silent","--show-error","--location","--retry","2","--output",str(dest),prefix+name],check=True,timeout=580)
    assert digest(dest)==checks[name]
    print("Verified anonymous release download",name,digest(dest),flush=True)
else:
    raise ValueError("Unknown release check.")
