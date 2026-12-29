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
assert os.environ["GITHUB_REF_NAME"].startswith("library-audio-b-123-")
release=json.loads(api("/releases/501872035"))
assert release["draft"] and release["tag_name"]=="v1.2.3" and release["target_commitish"]=="885b2975cb5b0c851099054bf7bbc7382954a1ba"
a,=[a for a in release["assets"] if a["name"]=="Silver-Bullet-Setup-1.2.3-Windows-x64.exe"]
assert a["id"]==962847001 and a["size"]==1471554132 and a["state"]=="uploaded" and a["digest"]=="sha256:85c8162c237c63351886046e2ec167a941aa7e72441acc59c14fb46981e5114a"
draft_file(a,temp/'setup.exe')
print("Read back the verified desktop installer.")

kit=json.loads(api('/releases/501889317'))
assert kit["draft"] and kit["tag_name"]=="installer-kit-123-175f0552"
a,=kit["assets"]
assert a["state"]=="uploaded" and a["name"]=="desktop-build.zip" and a["id"]==962912597 and a["digest"]=="sha256:175f055228f7b957fe6e34015ff9484a7f79e264526977122761a7c973101271"
draft_file(a,temp/"update.zip")
