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
    assert len(matches)==1 and matches[0]['target_commitish']==os.environ["GITHUB_SHA"]
    return matches[0]
def draft_file(asset,out):
    with out.open("xb") as f:
        subprocess.run(["gh","api","-H","Accept: application/octet-stream","repos/"+repo+"/releases/assets/"+str(asset["id"])],stdout=f,check=True,timeout=560)
    assert out.stat().st_size==asset["size"] and "sha256:"+digest(out)==asset["digest"]
win="Silver-Bullet-Setup-1.2.3-Windows-x64.exe"
mac="Silver-Bullet-1.2.3-macOS-arm64.dmg"
assert kind=="library" and os.environ["GITHUB_REF_NAME"].startswith("library-final-view-123-")
release=json.loads(api("/releases/501889317"))
assert release["draft"] and release["tag_name"]=="installer-kit-123-175f0552"
asset,=release["assets"]
assert asset["id"]==962912597 and asset["name"]=="desktop-build.zip" and asset["size"]==2143679
assert asset["digest"]=="sha256:175f055228f7b957fe6e34015ff9484a7f79e264526977122761a7c973101271"
draft_file(asset,temp/"kit.zip")
print("Validated the unpublished installer input.")
