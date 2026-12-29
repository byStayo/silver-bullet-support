"""Read a pinned desktop artifact in an owner-dispatched installer check."""
import hashlib,json,os,sys,subprocess
from pathlib import Path
from urllib.request import urlopen

repo="byStayo/silver-bullet-support"
temp=Path(os.environ["RUNNER_TEMP"]).resolve()
assert __debug__ and os.environ["GITHUB_REPOSITORY"].lower()==repo.lower()
assert os.environ["GITHUB_ACTOR"].lower()==os.environ["GITHUB_TRIGGERING_ACTOR"].lower()=="bystayo"
kind=sys.argv[1]
tag='v1.2.2-mac' if kind in ('mac','published-mac') else 'v1.2.2'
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
    assert len(matches)==1 and matches[0]['target_commitish']=="75c9032e87a57725e1f7cd7cc9d04b2e9def83cf"
    return matches[0]
def draft_file(asset,out):
    with out.open("xb") as f:
        subprocess.run(["gh","api","-H","Accept: application/octet-stream","repos/"+repo+"/releases/assets/"+str(asset["id"])],stdout=f,check=True,timeout=560)
    assert out.stat().st_size==asset["size"] and "sha256:"+digest(out)==asset["digest"]
win="Silver-Bullet-Setup-1.2.2-Windows-x64.exe"
mac="Silver-Bullet-1.2.2-macOS-arm64.dmg"
assert kind=="prepare" and os.environ["GITHUB_REF"].startswith("refs/tags/carousel-input-122-")
r=candidate()
assert r['id']==501770416
a,=r['assets']
assert a["id"]==962317180 and a["size"]==1471539226 and a["name"]==win and a["state"]=="uploaded"
assert a["digest"]=="sha256:a29d117953bf00a699a64c3bdd77cb3a0ea8d5702121c774ad9be7dfbcabc9ce"
draft_file(a,temp/"setup.exe")
print("Verified the retained installer.",flush=True)
