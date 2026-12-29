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
    assert len(matches)==1
    r=matches[0]
    if kind=="prepare":
        assert r["target_commitish"]=="75c9032e87a57725e1f7cd7cc9d04b2e9def83cf" and r["id"]==501770416
        a,=r["assets"]
        assert a["id"]==962317180 and a["name"]==win and a["size"]==1471539226
        assert a["digest"]=="sha256:a29d117953bf00a699a64c3bdd77cb3a0ea8d5702121c774ad9be7dfbcabc9ce"
    else:
        assert r["target_commitish"]==os.environ["GITHUB_SHA"]
    return matches[0]
def draft_file(asset,out):
    with out.open("xb") as f:
        subprocess.run(["gh","api","-H","Accept: application/octet-stream","repos/"+repo+"/releases/assets/"+str(asset["id"])],stdout=f,check=True,timeout=560)
    assert out.stat().st_size==asset["size"] and "sha256:"+digest(out)==asset["digest"]
win="Silver-Bullet-Setup-1.2.2-Windows-x64.exe"
mac="Silver-Bullet-1.2.2-macOS-arm64.dmg"
if kind=="prepare":
    release=candidate()
    ready=[a for a in release["assets"] if a["name"]==win]
    if ready:
        assert len(ready)==1 and ready[0]["state"]=="uploaded"
        draft_file(ready[0],temp/"setup.exe")
        print("Reusing the exact installer from the private release.",flush=True)
    else:
        data=json.loads(api("/releases/501763163"))
        assert data["draft"] and data["tag_name"]=="installer-kit-122-9e673952"
        asset,=data["assets"]
        assert asset["id"]==962260197 and asset["name"]=="desktop-build.zip"
        assert asset["digest"]=="sha256:9e6739528ba718206683b680b1d9c8d8ed7597a5c9ef52821dc4309bbc532708"
        draft_file(asset,temp/"kit.zip")
        with Path(os.environ["GITHUB_OUTPUT"]).open("a",encoding="utf-8") as out:print("build=yes",file=out)
        print("Verified private installer build input.",flush=True)
elif kind=="stage":
    file=temp/"setup.exe"
    exe=temp/win
    assert file.is_file() and 1000000000<file.stat().st_size<2**31
    assert not any(a["name"]==win for a in candidate()["assets"])
    os.link(file,exe)
    subprocess.run(["gh","release","upload","v1.2.2","--repo",repo,str(exe)],check=True,timeout=640)
    asset,=[a for a in candidate()["assets"] if a["name"]==win]
    assert asset["state"]=="uploaded" and asset["digest"]=="sha256:"+digest(file) and asset["size"]==file.stat().st_size
    print("Read back the exact Windows installer in the unpublished release.",flush=True)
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
