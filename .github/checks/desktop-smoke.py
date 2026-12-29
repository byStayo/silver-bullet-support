"""Exercise a clean desktop installation using the bundled Python and a synthetic clip."""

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

win = os.name == "nt"
install = Path(sys.argv[1]).resolve()
version = sys.argv[2]
bundle = install if win else install / "Contents/Resources"
executable = (
    install / "Silver Bullet.exe" if win else install / "Contents/MacOS/Silver Bullet"
)
ffmpeg = bundle / "bin" / ("ffmpeg.exe" if win else "ffmpeg")
assert executable.is_file() and ffmpeg.is_file()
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


def start():
    return subprocess.Popen([str(executable)], env=env, cwd=work)


def quit_app():
    if proc.poll() is None:
        done = subprocess.run(
            [str(executable), "--quit"], check=False, env=env, cwd=work, timeout=65
        )
        assert done.returncode == 0, "Could not request shutdown"
        assert proc.wait(timeout=35) == 0, "Did not quit cleanly"


def window_status():
    import ctypes

    import psutil

    windows = []

    def visit(hwnd, unused):
        pid = ctypes.c_ulong()
        ctypes.windll.user32.GetWindowThreadProcessId(
            ctypes.c_void_p(hwnd), ctypes.byref(pid)
        )
        if pid.value == proc.pid and ctypes.windll.user32.IsWindowVisible(
            ctypes.c_void_p(hwnd)
        ):
            title = ctypes.create_unicode_buffer(256)
            ctypes.windll.user32.GetWindowTextW(
                ctypes.c_void_p(hwnd), title, len(title)
            )
            if title.value == "Silver Bullet":
                windows.append(hwnd)
        return True

    callback = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(visit)
    ctypes.windll.user32.EnumWindows(callback, 0)
    has_webview = any(
        p.name().lower() == "msedgewebview2.exe"
        for p in psutil.Process(proc.pid).children(recursive=True)
    )
    print(
        "Visible Silver Bullet window:", bool(windows), "WebView2 process:", has_webview
    )

    if windows and has_webview:
        # Check only this app's own public setup labels. Never log field values.
        probe = r"""
import os, sys
from pathlib import Path
import clr
dotnet = Path(os.environ["SystemRoot"]) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "WPF"
for library in ("WindowsBase", "UIAutomationTypes", "UIAutomationClient"):
    dll = dotnet / (library + ".dll")
    clr.AddReference(str(dll) if dll.is_file() else library)
from System import Array, IntPtr
from System.Windows.Automation import AutomationElement, Condition, OrCondition, PropertyCondition, TreeScope
root = AutomationElement.FromHandle(IntPtr(int(os.environ["SB_WINDOW"])))
assert root is not None and root.Current.ProcessId == int(os.environ["SB_PID"])
labels = ("Add a folder", "Your footage", "Connect my iPhone", "Show a code")
terms = Array[Condition]([PropertyCondition(AutomationElement.NameProperty, title) for title in labels])
matched = root.FindAll(TreeScope.Descendants, OrCondition(terms))
names = {item.Current.Name for item in matched}
print(", ".join(label for label in labels if label in names))
"""
        detected = subprocess.run(
            [sys.executable, "-B", "-c", probe],
            check=True,
            env={**env, "SB_WINDOW": str(windows[0]), "SB_PID": str(proc.pid)},
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            text=True, timeout=35,
        )
        print("Accessible setup controls:", detected.stdout.strip() or "unavailable")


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


def check_editor():
    if version != "1.2.3":
        return
    assert len(manifest["files"]) == 624
    common = {k:v for k,v in manifest["files"].items() if not k.startswith("tools/inspo-runtime/")}
    assert len(common) == 622
    shared = hashlib.sha256(json.dumps(dict(files=common, version=version), sort_keys=True).encode()).hexdigest()
    assert shared == "34abf2da87d837a8361cb78417347cd7085343a36830d95695552df980599780"
    page = c.get(base + "/make", timeout=15)
    assert page.status_code == 200 and page.text.count('href="/static/subject-editor.html"') == 1
    assert 'id="match-open"' in page.text and '/static/match-review.js' in page.text
    entry = base + "/api/desktop/match"
    anon = requests.Session()
    anon.trust_env = False
    assert anon.get(entry, timeout=15).status_code in (401,403)
    assert c.get(entry, timeout=20).json()["projects"] == []
    new = c.post(entry, json={"action": "new", "title": "Local video check"}, timeout=20)
    assert new.status_code == 201
    key = new.json()["project"]
    loaded = c.get(entry, params={"project":key}, timeout=20).json()
    assert loaded["project"] == key and not loaded["history"]
    assert anon.get(entry, params={"project":key}, timeout=15).status_code in (401,403)
    print("Make opened and reopened a local Match project, denied an unpaired session.", flush=True)
    for name in ("subject-editor.html", "subject-editor.html?browser", "subject-editor.js",
                 "match.js", "match-review.js", "match-review.css", "match-02.js",
                 "match-09.js", "match-06.js", "match-06-capture.js", "match-13.js"):
        response = c.get(base+"/static/"+name,timeout=15)
        path = "web/" + name.split("?")[0]
        assert response.status_code == 200 and hashlib.sha256(response.content).hexdigest() == common[path]
        assert "script-src 'self'" in response.headers["Content-Security-Policy"]
    print("Verified Make, Subject, Sound, timeline, pickup and blind review from the installed server.", flush=True)
    if not win:
        import plistlib
        info = plistlib.loads((install / "Contents/Info.plist").read_bytes())
        assert info["NSMicrophoneUsageDescription"] == "Silver Bullet records narration when you choose Start recording in Sound."
        flags = plistlib.loads(subprocess.check_output(["codesign", "-d", "--entitlements", "-", "--xml", str(install)],stderr=subprocess.DEVNULL))
        assert flags["com.apple.security.device.audio-input"]
    if mode in ("clean","upgrade"):
        script = Path(__file__).with_name("desktop-editor.py")
        raw = script.read_bytes()
        valid = {"37012b29fdb5564a0ba1e5e499cd696ff61f3ec5961896dfc046b5ffce933eee"}
        if win:
            valid.add("b11e88a6bb60dcd2726697c1d0ae4a4a7e6be1388ae5da85dbf50a69fd7ffd2e")
        assert hashlib.sha256(raw).hexdigest() in valid, "Unexpected playback script"
        command = [sys.executable,"-B","-u",str(script),base,str(ffmpeg)]
        if mode == "clean":
            subprocess.run(command,env=env,cwd=work,timeout=240,check=True)
        # Start a fresh, ordinary app window against this disposable test profile.
        port = urllib.parse.urlsplit(base).port
        entry = subprocess.check_output(
            [sys.executable, "-B", "-m", "desktop.entry", str(port)],
            cwd=studio, env={**env, "SILVER_BULLET_APP":"1","SILVER_BULLET_BUNDLE":str(bundle)},
            timeout=45)
        subprocess.run(command+["review"],input=entry,env=env,cwd=work,timeout=200,check=True)
    else:
        print("The updated installation serves the same full-video editor.", flush=True)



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
    assert hashlib.sha256(script.read_bytes()).hexdigest() in ({"190fc3969a28375599c01df4b28f17d2a1eea4c7af45db570362d92c15dd2610"} | ({"a23a0e11e89e2e38a6a91ca1ec625f7993e3d7cae6da845be1d422f399e75a28"} if win else set()))
    child = {**env, "SILVER_BULLET_APP":"1","SILVER_BULLET_BUNDLE":str(bundle)}
    ticket = subprocess.check_output([sys.executable,"-B","-m","desktop.entry",str(urllib.parse.urlsplit(base).port)],cwd=studio,env=child,timeout=45)
    subprocess.run([sys.executable,"-B","-u",str(script),base],input=ticket,env=env,cwd=work,timeout=195,check=True)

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

mode = sys.argv[3] if len(sys.argv) == 4 else "clean"
assert mode in {"clean", "seed", "upgrade"}
if mode == "clean":
    profile = isolated_home(prefix="Silver Bullet QA ")
else:
    # Only the disposable public runner owns this generated customer library.
    assert os.environ.get("GITHUB_ACTIONS") == "true"
    # Explorer can still be showing the exported files. Never move a prior profile.
    previous = os.environ.pop("SB_QA_SOURCE","1.1.5")
    assert previous in ("1.1.5","1.2.0","1.2.1","1.2.2")
    saved = Path(os.environ["RUNNER_TEMP"]) / ("Silver Bullet Upgrade QA "+previous)
    if mode == "seed":
        assert version == previous
        saved.mkdir()
    else:
        assert version == "1.2.3" and saved.is_dir()
    profile = contextlib.nullcontext(saved)

with profile as tmp:
    work = Path(tmp)
    data = work / "App data"
    studio = data / "Studio"
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(
            (
                "SILVER_BULLET",
                "STUDIO_",
                "GH_",
                "GITHUB_",
                "PYTHON",
                "OPENAI",
                "CLAUDE",
                "CODEX",
                "ANTHROPIC",
                "TYPESAFE",
                "ACTIONS_",
            )
        )
    }
    env["SILVER_BULLET_DATA"] = str(data)
    if not win:
        env.update(HOME=str(work), PATH="/usr/bin:/bin:/usr/sbin:/sbin")
    source = work / "Camera A"
    movie = source / "Sunrise 01.mp4"
    sha_file = work / "previous-source.sha256"
    if mode != "upgrade":
        source.mkdir()
        subprocess.run(
            [
                str(ffmpeg),
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=320x480:rate=24:duration=2",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(movie),
            ],
            check=True,
            timeout=35,
        )
    else:
        before = json.loads((studio / "app-files.json").read_bytes())
        assert before["version"] == previous
        assert before["files"]["web/mark.svg"] == manifest["files"]["web/mark.svg"]
        assert sha_file.read_text() == hashlib.sha256(movie.read_bytes()).hexdigest()
    contents = movie.read_bytes()
    proc = start()
    try:
        base, c, act, info = session()
        setup = info()
        check_appearance()
        check_editor()
        if mode == "upgrade":
            assert setup["version"] == version and setup["named"]
            assert setup["name"] == "Example" and len(setup["footage"]["folders"]) == 1

            def saved_rows():
                found = c.get(base + "/api/footage?view=sources", timeout=10)
                rows = found.json()["rows"]
                return rows if len(rows) == 2 else None

            retained = until(saved_rows, 120, "retained footage")
            for row in retained:
                response = c.get(base + row["url"], headers={"Range": "bytes=8-33"}, timeout=20)
                assert response.status_code == 206 and response.content == contents[8:34]
            until(running, 105, "all eight jobs after upgrade")
            if win:
                window_status()
            slides_result = check_carousel()
            quit_app()
            proc = start()
            base, c, act, info = session()
            check_saved_slides(slides_result)
            library_readback()
            quit_app()
            assert movie.read_bytes() == contents
            print("Upgrade retained the profile, folder, both clips and seeking", flush=True)
            sys.exit(0)
        assert setup["version"] == version and not setup["named"]
        print("First launch and protected setup passed on", setup["system"], flush=True)
        act("name", name="Example", studio="Sample")
        act("add-folder", path=str(source))

        def rows():
            return c.get(base + "/api/footage?view=sources", timeout=10).json()["rows"]

        clips = until(rows, 120, "first enrolled clip")
        assert len(clips) == 1
        clip = clips[0]["url"]
        assert c.get(base + clip, timeout=25).content == contents
        r = c.get(base + clip, headers={"Range": "bytes=8-33"}, timeout=10)
        assert r.status_code == 206 and r.content == contents[8:34]
        assert movie.read_bytes() == contents
        print(
            "Solo import, original bytes, seeking and non-destructive access passed",
            flush=True,
        )
        until(running, 105, "all eight jobs")
        cert = studio / "data/mobile/studio-identity.pem"
        until(cert.exists, 35, "phone certificate")
        pair = c.post(base + "/api/phone-pair", json={}, timeout=30).json()
        code = urllib.parse.parse_qs(urllib.parse.urlsplit(pair["url"]).query)["code"][
            0
        ]
        mobile = requests.Session()
        mobile.trust_env = False
        mobile.verify = str(cert)
        gateway = "https://127.0.0.1:48732"

        def pair_once():
            result = mobile.post(gateway + "/v1/pair", json={"code": code}, timeout=20)
            result.raise_for_status()
            return result.json()["token"]

        token = pair_once()
        assert mobile.get(gateway + clip, timeout=10).status_code in (401, 403)
        mobile.headers.update(Authorization="Bearer " + token)
        assert mobile.get(gateway + clip, timeout=10).content == contents
        result = mobile.post(
            gateway + "/api/upload?cut_room=1&brand=california&name=ExamplePhone.mp4",
            data=contents,
            headers={"Content-Type": "application/octet-stream"},
            timeout=35,
        )
        assert result.ok, result.status_code
        until(lambda: len(rows()) == 2, 120, "phone upload")
        print("All eight jobs, HTTPS pairing, playback and upload passed", flush=True)
        assert running()
        if win:
            window_status()
        slides_result = check_carousel()
        quit_app()
        proc = start()
        base, c, act, info = session()
        state = info()
        assert (
            state["named"]
            and state["name"] == "Example"
            and len(state["footage"]["folders"]) == 1
        )
        until(lambda: len(rows()) == 2, 90, "saved media")
        check_saved_slides(slides_result)
        library_readback()
        quit_app()
        assert movie.read_bytes() == contents
        if mode == "seed":
            sha_file.write_text(hashlib.sha256(contents).hexdigest())
        print("Restart, saved setup, retained media and clean quit passed", flush=True)
    finally:
        safe_diagnostics()
        if proc.poll() is None:
            quit_app()
