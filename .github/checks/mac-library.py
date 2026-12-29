"""Exercise the Mac program outside the signed application on a disposable public runner."""

import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

import requests

assert __debug__ and sys.platform == "darwin" and os.environ["GITHUB_ACTIONS"]=="true"
assert os.environ["GITHUB_REPOSITORY"].lower()=="bystayo/silver-bullet-support"
win=False
bundle=Path(os.environ["RUNNER_TEMP"]).resolve()/"MacTest"
ffmpeg=bundle/"bin"/"ffmpeg"
version="1.2.3"
editor=Path(__file__).with_name("desktop-editor.py")
assert hashlib.sha256(editor.read_bytes()).hexdigest()=="a68de781525414f05115d4a932d0387001d5a772a2d24159dd8e2fa128a76173"
manifest = json.loads((bundle / "program/app-files.json").read_bytes())
assert manifest["version"] == version
for name, digest in manifest["files"].items():
    assert (
        hashlib.sha256((bundle / "program" / name).read_bytes()).hexdigest() == digest
    ), name
print("Verified", len(manifest["files"]), "packaged program files", flush=True)


def until(get, seconds, what):
    deadline = time.monotonic() + seconds
    while True:
        if proc.poll() is not None:
            raise RuntimeError(f"Launcher exited with {proc.returncode} during {what}")
        try:
            result = get()
            if result:
                return result
        except (
            requests.RequestException,
            FileNotFoundError,
            json.JSONDecodeError,
            KeyError,
            PermissionError,
        ):
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError("Timeout waiting for " + what)
        time.sleep(0.7)


def read(name):
    return json.loads((data / name).read_bytes())


def session():
    port = until(lambda: read("port.json")["port"], 120, "port")
    base = "http://127.0.0.1:" + str(port)
    client = requests.Session()
    client.trust_env = False
    client.headers.update(Origin=base)
    until(
        lambda: (
            client.get(base + "/health", timeout=2).json().get("service")
            == "silver-bullet"
        ),
        150,
        "health",
    )
    assert client.get(base + "/make", timeout=10).ok
    assert client.get(base + "/api/desktop", timeout=10).status_code in (401, 403)
    token = subprocess.check_output(
        [sys.executable, "-B", "-m", "desktop.entry", str(port)],
        cwd=studio,
        env={**env, "SILVER_BULLET_APP": "1", "SILVER_BULLET_BUNDLE": str(bundle)},
        text=True,
        timeout=45,
    ).strip()
    assert client.post(base + "/api/session", json={"entry": token}, timeout=20).ok

    def action(verb, **fields):
        result = client.post(
            base + "/api/desktop", json={"action": verb, **fields}, timeout=60
        )
        assert result.ok, (verb, result.status_code)

    def info():
        res = client.get(base + "/api/desktop", timeout=55)
        if res.status_code != 200:
            raise RuntimeError("Setup failed with HTTP " + str(res.status_code))
        return res.json()

    return base, client, action, info


def running():
    jobs = read("jobs.json")
    return len(jobs) == 8 and all(
        j["running"] and not j["problem"] for j in jobs.values()
    )



def launch(*args):
    return [sys.executable, "-B", "-m", "desktop", *args]

def start():
    return subprocess.Popen(launch(), cwd=bundle/"program", env=env)

def quit_app():
    if proc.poll() is None:
        subprocess.run(launch("--quit"),cwd=bundle/"program",env=env,check=True,timeout=65)
        assert proc.wait(timeout=35)==0

def safe_diagnostics():
    for p in (data / "Logs").glob("*.log"):
        lines = p.read_text(errors="ignore").splitlines()
        codes = [
            line.split(":")[0][:55]
            for line in lines
            if line.split(":")[0].endswith(("Error", "Exception"))
        ]
        print(
            p.name,
            "exceptions",
            codes[-4:],
            "starts",
            sum("--- started" in x for x in lines),
        )
        if p.name == "studio.log":
            frames = []
            aborts = set()
            for line in lines:
                if line.startswith("Traceback"):
                    frames = []
                found = re.search(
                    r'File ".*[\\/]([a-zA-Z0-9_]+[.]py)", line [0-9]+, in ([a-zA-Z0-9_]+)',
                    line,
                )
                if found:
                    frames.append(".".join(found.groups()))
                if line.startswith("ConnectionAbortedError:"):
                    aborts.add(" -> ".join(frames[-4:]))
            for excerpt in sorted(aborts):
                print("Closed client connection:", excerpt)
        if p.name == "app.log":
            print(
                "Window fallback logged:",
                any(
                    "browser" in s.lower() or "could not create the window" in s.lower()
                    for s in lines
                ),
            )
    if (data / "jobs.json").exists():
        print("Workers", {k: v.get("running") for k, v in read("jobs.json").items()})


def check_carousel():
    if version != "1.2.3":
        return
    assert mode in ("clean", "upgrade") and data.parent == work
    code = "xSeries0001"
    root = data / "Reel Starter"
    parent = root / "films" / code
    parent.mkdir(parents=True)
    original = parent / (code + ".mp4")
    build = [str(ffmpeg),"-nostdin","-v","error","-threads","1","-filter_threads","1",
        "-f","lavfi","-i","testsrc2=size=192x320:rate=30",
        "-f","lavfi","-i","sine=frequency=560:sample_rate=48000","-t","3","-c:a","aac",
        "-c:v","libx264","-threads","1","-g","48","-crf","14","-pix_fmt","yuv420p",
        "-color_range","tv","-color_primaries","bt709","-color_trc","bt709","-colorspace","bt709",
        "-movflags","+faststart"]
    probe=ffmpeg.with_name("ffprobe.exe" if win else "ffprobe")
    def inspect_file(path):
        found=json.loads(subprocess.check_output([str(probe),"-v","error","-show_streams","-show_format","-of","json",str(path)],timeout=25))
        video,= [a for a in found["streams"] if a["codec_type"]=="video"]
        spec=[video.get(k) for k in ("avg_frame_rate","nb_frames","color_range","color_primaries","color_transfer","color_space")]
        spec += [found["format"]["start_time"],len(found["streams"])]
        print("Generated movie metadata",spec,flush=True)
        return spec
    first=work/"untagged-source.mp4"
    subprocess.run(build+[str(first)],check=True,timeout=30)
    baseline=inspect_file(first)
    # Use the same frame attributes as the app's finished movie, including the encoder input.
    subprocess.run(build+["-vf","setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709",str(original)],check=True,timeout=30)
    result=inspect_file(original)
    assert result[:6]==["30/1","90","tv","bt709","bt709","bt709"] and float(result[6])==0 and result[7]==2
    assert baseline[:2]==result[:2] and baseline[6:]==result[6:]
    digest = hashlib.sha256(original.read_bytes()).hexdigest()
    shots = [dict(shot=i+1,frames=[i*30+1,(i+1)*30]) for i in range(3)]
    (parent/"manifest.json").write_text(json.dumps(dict(sha256=digest, fps="30",frames=90,shots=shots,status="for review")))
    finished = root/"finished.json"
    old = json.loads(finished.read_bytes()) if finished.is_file() else {}
    assert code not in old
    finished.write_text(json.dumps(old | {code:dict(sha256=digest,title="Three shots",at=time.time())}))
    child = {**env, "SILVER_BULLET_APP":"1","SILVER_BULLET_BUNDLE":str(bundle)}
    # Put one completed synthetic input into the disposable app's normal Make feed.
    subprocess.run([sys.executable,"-B","-c", """
from studio import my_reels, store, testers
with store.transaction() as con:
    result=my_reels.share_video(con, testers.OWNER, 'xSeries0001', name='Three shots')
    assert result['code']=='xSeries0001' and not result['duplicate']
    assert con.execute("UPDATE studio_reel_work SET status='analyzed' WHERE code=? AND fresh=1",('xSeries0001',)).rowcount==1
"""],cwd=studio,env=child,timeout=45,check=True)
    picked = next(row for row in info()["films"] if row["code"]==code)
    assert picked["film"]["sha256"]==digest and picked["film"]["carousel"]
    request = dict(action="carousel",code=code,version=digest)
    denied = requests.Session()
    denied.trust_env = False
    assert denied.post(base+"/api/desktop",json=request,headers={"Origin":base},timeout=20).status_code in (401,403)
    selection = c.post(base+"/api/desktop",json=request,timeout=20).json()
    assert [s["start"] for s in selection["slides"]]==[0,1,2]
    port = urllib.parse.urlsplit(base).port
    ticket = subprocess.check_output([sys.executable,"-B","-m","desktop.entry",str(port)],cwd=studio,env=child,timeout=45)
    script = Path(__file__).with_name("desktop-editor.py")
    def isolate_save():
        # Only disposable generated input, in the installed app's environment.
        print("Drive room GiB", round(__import__('shutil').disk_usage(work).free/2**30,1), flush=True)
        env2={**child, "PATH":str(bundle/"bin")+os.pathsep+child.get("PATH","")}
        subprocess.run([sys.executable,"-B","-u","-c",r"""
import sys,traceback
from pathlib import Path
from desktop import carousel
from studio import render_space
print("Guard level",render_space.memory_level(),flush=True)
code='xSeries0001'
try:
    selected=carousel.choices(code,sys.argv[1])
    movie,rate,ranges,key=carousel.selection(code,sys.argv[1])
    native=carousel.media.read_picture(movie,decode_threads=1)
    print("Installed source",native.rate,native.start,len(native.pts),ranges[-1][1],len(native.audio),[native.spec.get(k) for k in carousel.film_graphics.COLOR_FIELDS],flush=True)
    dest=carousel.export(code,sys.argv[1],selected['selection'],['photo','video','photo'])
    print("Separate diagnostic finished",len(list(dest.iterdir())),"files")
except Exception as e:
    seen=set()
    while e and id(e) not in seen:
        seen.add(id(e))
        print('Diagnostic',type(e).__name__,getattr(e,'errno',None),getattr(e,'winerror',None),getattr(e,'returncode',None))
        for f in traceback.extract_tb(e.__traceback__)[-7:]:
            print('Step', Path(f.filename).name, f.name, f.lineno)
        if isinstance(e,ValueError) and str(e) in (carousel.CLOCK,carousel.STALE): print('Clock or source',str(e))
        e=e.__cause__ or e.__context__
""",digest],cwd=studio,env=env2,timeout=140,check=True)
    try:
        subprocess.run([sys.executable,"-B","-u",str(script),base,str(ffmpeg),"carousel"],
                       input=ticket,env=env,cwd=work,timeout=210,check=True)
    except subprocess.CalledProcessError:
        isolate_save()
        raise
    folder, = [p for p in (root/"Carousels").iterdir() if p.is_dir()]
    slides = folder/"Slides"
    names = ["01.png","02.mp4","03.png"]
    assert sorted(p.name for p in slides.iterdir() if not p.name.startswith("."))==names
    from PIL import Image
    for name,frame in (("01.png",15),("03.png",75)):
        with Image.open(slides/name) as im:
            raw = subprocess.check_output([str(ffmpeg),"-nostdin","-v","error","-threads","1","-filter_threads","1",
                "-i",str(original),"-vf",f"select=eq(n\\,{frame}),format=rgb24","-frames:v","1","-threads","1","-f","rawvideo","-"],timeout=25)
            assert im.size==(192,320) and im.tobytes()==raw
    probe = ffmpeg.with_name("ffprobe.exe" if win else "ffprobe")
    tracks = json.loads(subprocess.check_output([str(probe),"-v","error","-count_frames","-show_streams","-of","json",str(slides/names[1])],timeout=25))["streams"]
    assert [(s["codec_type"],s["codec_name"]) for s in tracks]==[("video","h264"),("audio","aac")]
    assert int(tracks[0]["nb_read_frames"])==30 and all(abs(float(s["duration"])-1)<.001 for s in tracks)
    print("Installed Make verified both photos pixel for pixel and 30 video frames with one second of audio.",flush=True)
    return root,original,digest,selection,request,{p:hashlib.sha256(p.read_bytes()).hexdigest() for p in (slides/n for n in names)}


def check_saved_slides(result):
    if result is None:
        return
    root,original,digest,selection,request,files=result
    assert hashlib.sha256(original.read_bytes()).hexdigest()==digest
    assert c.post(base+"/api/desktop",json=request,timeout=20).json()==selection
    act("save-carousel",code=request["code"],version=digest,selection=selection["selection"],formats=["photo","video","photo"])
    assert len([p for p in (root/"Carousels").iterdir() if p.is_dir()])==1
    assert all(hashlib.sha256(p.read_bytes()).hexdigest()==h for p,h in files.items())
    assert hashlib.sha256(original.read_bytes()).hexdigest()==digest
    print("After quit and reopen, three ordered slides and original preserved, no duplicate on save.",flush=True)


def check_appearance():
    if version != "1.2.3":
        return
    assert json.loads((studio / "app-files.json").read_bytes()) == manifest
    expected = {
        "mark.svg": "5b392c72e2aa97a5daf66d9c17e5b5d552a4779e6014883ce370a7bd9f64b3bd",
        "studio-design.css": "63d50145ad8e8785c358db7ea6ead3302f822979ae8cb74f672039de1d91cdeb",
    }
    page = c.get(base + "/make", timeout=10)
    page.raise_for_status()
    for name, digest in expected.items():
        url = "/static/" + name
        assert url in page.text
        image = c.get(base + url, timeout=10)
        image.raise_for_status()
        assert hashlib.sha256(image.content).hexdigest() == digest, name
    icon = bundle / ("program/desktop/icon.ico" if win else "icon.icns")
    icon_sha = (
        "bac2d4705cf58d32bbf33726dcd67ac6a439514a28e097bf9037b6512f1ea81c"
        if win else "edb29fc56c6ff6ac577297364caa1d67d7863b0a9798cab40d6fd869baca955d"
    )
    assert hashlib.sha256(icon.read_bytes()).hexdigest() == icon_sha
    print("Verified installed icon and live Studio logo and theme", flush=True)


def library_readback():
    if version != "1.2.3": return
    until(running,105,"all jobs on return")
    assets = ("web/film-footage.js","web/film-studio.js","web/film-studio.css","web/cut-room.js")
    entry = c.get(base+"/?brand=california",timeout=20)
    assert entry.ok and "film-footage.js" in entry.text
    for name in assets:
        response = c.get(base+"/static/"+name[4:],timeout=20)
        assert response.ok and hashlib.sha256(response.content).hexdigest()==manifest["files"][name]
    route = base + "/api/cut-room"
    common = dict(workflow="footage",brand="california",segments=1,subjects=1)
    protected = requests.Session()
    protected.trust_env = False
    assert protected.get(route,params=dict(common,folders=1),timeout=12).status_code in (401,403)
    def inventory():
        folders = c.get(route,params=dict(common,folders=1),timeout=14).json().get("folders",[])
        folder = next((f for f in folders if f.get("online") and f["label"]=="Camera A"),None)
        if not folder: return
        board = c.get(route,params=dict(common,folder=folder["id"]),timeout=15)
        if not board.ok: return
        v = board.json()
        if v.get("rows") and v.get("folder")==folder["id"] and "subjects" in v:
            return v
    catalog = until(inventory,115,"registered camera available in Library")
    assert all("path" not in row for row in catalog["rows"])
    assert "Camera A" not in json.dumps([row.get("id") for row in catalog["rows"]])
    print("Installed Library",mode,"shows the retained camera, serves the exact player and denies unpaired access.",flush=True)


    script = Path(__file__).with_name("desktop-library.py")
    assert hashlib.sha256(script.read_bytes()).hexdigest() == "73a775e12844d917717c5fe2c557f44ee6c06858f59a39fd267fff13fdab6171"
    child = {**env, "SILVER_BULLET_APP":"1","SILVER_BULLET_BUNDLE":str(bundle)}
    ticket = subprocess.check_output([sys.executable,"-B","-m","desktop.entry",str(urllib.parse.urlsplit(base).port)],cwd=studio,env=child,timeout=45)
    subprocess.run([sys.executable,"-B","-u",str(script),base],input=ticket,env=env,cwd=work,timeout=195,check=True)


@contextlib.contextmanager
def isolated_home(*args,**kwargs):
    # The isolated WebKit profile can finish its last preferences write after exit.
    import errno
    owner=tempfile.TemporaryDirectory(*args,**kwargs)
    root=Path(owner.name).resolve()
    assert root == Path(owner.name).resolve() and root != Path.home().resolve()
    try:
        yield owner.name
    finally:
        pidfile=root/"App data"/"running.json"
        if pidfile.is_file() and json.loads(pidfile.read_bytes()):
            raise RuntimeError("A worker was still listed after quit.")
        until_closed=time.monotonic()+12
        while True:
            try:
                owner.cleanup()
                if root.exists():
                    # TemporaryDirectory detaches its finalizer on the first attempt.
                    import shutil
                    shutil.rmtree(root)
                assert not root.exists()
                print("Disposable profile fully removed after exit.",flush=True)
                break
            except OSError as error:
                if error.errno not in (errno.ENOTEMPTY,errno.EBUSY,errno.EACCES) or time.monotonic()>=until_closed:raise
                time.sleep(.25)

mode=sys.argv[1]
assert mode in ("upgrade","clean")
if mode=="upgrade":
    saved=Path(os.environ["RUNNER_TEMP"])/"Silver Bullet Upgrade QA 1.1.5"
    assert (saved/"previous-source.sha256").is_file()
    profile=contextlib.nullcontext(saved)
else:
    profile=isolated_home(prefix="Mac Clean Carousel ")
with profile as tmp:
    work=Path(tmp)
    data=work/"App data"
    studio=data/"Studio"
    env=dict(HOME=str(work),PATH="/usr/bin:/bin:/usr/sbin:/sbin",LANG="en_US.UTF-8",TMPDIR=str(work),SILVER_BULLET_DATA=str(data),SILVER_BULLET_BUNDLE=str(bundle))
    original_clip=work/"Camera A/Sunrise 01.mp4"
    proc=start()
    try:
        base,c,act,info=session()
        state=info()
        assert state["version"]==version and state["system"]=="mac" and bool(state["named"])==(mode=="upgrade")
        if mode=="upgrade":
            assert state["name"]=="Example" and len(state["footage"]["folders"])==1
            assert hashlib.sha256(original_clip.read_bytes()).hexdigest()==(work/"previous-source.sha256").read_text().strip()
            rows=c.get(base+"/api/footage?view=sources",timeout=25).json()["rows"]
            assert len(rows)==2
            for row in rows:
                result=c.get(base+row["url"],headers={"Range":"bytes=8-33"},timeout=18)
                assert result.status_code==206 and result.content==original_clip.read_bytes()[8:34]
            print("Upgrade reopened the same folder, both clips and seek positions.",flush=True)
        else:
            assert not state["footage"]["folders"]
            act("name",name="Example",studio="Sample")
            original_clip.parent.mkdir()
            subprocess.run([str(ffmpeg),"-v","error","-f","lavfi","-i","testsrc2=size=320x480:rate=24:duration=3","-c:v","libx264","-pix_fmt","yuv420p",str(original_clip)],check=True,timeout=35)
            act("add-folder",path=str(original_clip.parent))
        until(running,105,"all eight jobs")
        check_appearance()
        print("Running",mode,"Mac program with generated footage and its normal Make UI.",flush=True)
        result=check_carousel()
        quit_app()
        proc=start()
        base,c,act,info=session()
        assert info()["name"]=="Example"
        check_saved_slides(result)
        library_readback()
        quit_app()
        print("PASS",mode,"native Mac program, save and reopen",flush=True)
    finally:
        safe_diagnostics()
        if proc.poll() is None:
            quit_app()
