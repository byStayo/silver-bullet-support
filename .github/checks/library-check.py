"""Ten views for offline QA from the National Park Service, each marked Public domain:Full Granting Rights.
Original credits and record: https://npgallery.nps.gov/AssetDetail/{id}
The app gets only silent MP4 files. Metadata and names do not enter the test.
"""
from pathlib import Path
import subprocess,hashlib,re,contextlib
import requests
from PIL import Image
import numpy as np
import sqlite3,collections
VIEWS=[
    ("66b4306d-1dd8-b71b-0bf1-9cd1903e31f7","251c69985448d13a7a6574fe83be8ec12aec3a51b541377c76377659bd49468b"),  # NPS Photo
    ("40024ae7-5f9b-4e92-b8b8-bd3ca0375767","40dcfc799d7f63ad44b118b7912cbbf3839cdca7392d504e90a04dbb8a2fe14a"),  # NPS / Brittni Connell
    ("cefdc897-899a-4776-93c2-56c580553332","35a6337acabef2fa027283c2343bd0b8a797760de606474f764fad92e5efe8ef"),  # NPS Photo / Anela Ramos Kopshever
    ("4283dda6-1dd8-b71b-0bb4-6b26cd6566ed","aeacab5e27e819c20aaa5332065fa8509d7b8efb660fbeaaa2b2aca7c9ecfd99"),  # NPS
    ("3d0a37ab-9b32-4644-931c-7d145c90b995","55b6802b9957344600b2f19a03542da5e4d75c40babec55144a8b4f7085f1952"),  # NPS Photo
    ("7fb465bb-b94b-4d90-83c0-6b224d6319bc","e3ecb41a3957975075dc45ff6a1345dd14d76d37739144c0fd3623c64810f00f"),  # NPSPhoto
    ("8fc76911-1dd8-b71b-0b0c-44001ad49d55","9dce27992378a23316f2f91cda5de813fc19a149dc91bb9be0a7813518edfbfc"),  # NPS / Matthew Lambert
    ("5fe39c25-1dd8-b71b-0be1-44fd956faf7b","6dc323f99eb39d4fb7582f7a6f0df1c3eb6c89d08b62bd49120e1da574f6f4d6"),  # NPS
    ("be6a9b38-3ef4-475a-9d1c-265bcb8ab675","2ac349ccebbec88c5c8a7d3ffeb580406ba6089a1553e72f331d4b581866cd76"),  # National Park Service photograph by Kirke Wrench (Golden Gate National Recreation Area,
    ("0f1b28b5-3225-4483-b6ff-35d290fb34de","569c881527e7fd9ed3215374c425bdfc3a53dd21bd8a30fd240a6acea9dc78a3"),  # NPS
]
def make(folder,ffmpeg):
    folder.mkdir()
    for i,(asset,expected) in enumerate(VIEWS):
        assert re.fullmatch("[0-9a-f-]{36}",asset)
        url="https://npgallery.nps.gov/GetAsset/"+asset+"/proxymdres.jpg"
        frame=folder.parent/f"view-{i:02d}.jpg"
        response=requests.get(url,timeout=16,allow_redirects=False)
        assert response.status_code==200 and hashlib.sha256(response.content).hexdigest()==expected,("public fixture",i,response.status_code)
        frame.write_bytes(response.content)
        with Image.open(frame) as image:
            assert image.format=="JPEG" and max(image.size)<=2000
        target=folder/f"Camera-{i:02d}.mp4"
        filt="scale=864:648:force_original_aspect_ratio=increase,crop=800:600:x='(iw-ow)/2-20+10*t':y='(ih-oh)/2',format=yuv420p"
        subprocess.run([str(ffmpeg),"-v","error","-nostdin","-threads","1","-filter_threads","1","-framerate","30","-loop","1","-i",str(frame),"-vf",filt,"-an","-t","4","-c:v","libx264","-threads","2","-crf","16","-g","30","-map_metadata","-1","-color_primaries","bt709","-color_trc","bt709","-colorspace","bt709","-movflags","+faststart",str(target)],check=True,timeout=35)

def measure(index,board):
    matches=collections.Counter()
    for row in board["rows"]:
        matches.update(q.get('subject') for q in row.get("matches",[]))
    print("Observed scene categories",dict(matches),flush=True)
    vectors=[np.load(p,allow_pickle=False) for p in (index/"vectors").glob("*.npy")]
    print("Feature rows",sorted(len(x) for x in vectors),"distinct",len(set(hashlib.sha256(x.tobytes()).digest() for x in vectors)),flush=True)
    with contextlib.closing(sqlite3.connect((index/"subjects-v1.sqlite").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        marks=[m for raw, in db.execute("SELECT summary FROM clips") for m in json.loads(raw)]
    print("Saved subjects",dict(collections.Counter(str(m["subject"]) for m in marks)),"posters",len(set(m["picture"] for m in marks)),flush=True)
    coast=[m for m in marks if m["subject"]=="coast"]
    print("Different scene pairs",[(int(a["sketch"])^int(b["sketch"])).bit_count() for i,a in enumerate(coast) for b in coast[:i]][:15],flush=True)

"""Use a newly installed program with a disposable profile. Fixtures and all output stay on this runner."""
import hashlib, json, os, sys, runpy, time, subprocess, tempfile, urllib.parse, re, traceback
from pathlib import Path
import requests
assert __debug__ and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY","").lower()=="bystayo/silver-bullet-support"
assert os.environ["GITHUB_ACTOR"].lower()==os.environ["GITHUB_TRIGGERING_ACTOR"].lower()=="bystayo"
assert not os.environ.get("GH_TOKEN")
base_dir=Path(__file__).parent
win=os.name=="nt"
install=Path(sys.argv[1]).resolve()
if win:
    assert install==Path(os.environ['ProgramFiles'])/"Silver Bullet"
    bundle=install
    command=[str(bundle/"Silver Bullet.exe")]
elif sys.argv[2]=='runtime':
    assert sys.platform=="darwin" and install==Path(os.environ["RUNNER_TEMP"]).resolve()/"MacTest"
    bundle=install
    command=[sys.executable,"-B","-m","desktop"]
else:
    assert sys.platform=="darwin" and install==Path(os.environ["RUNNER_TEMP"]).resolve()/"Applications"/"Silver Bullet.app"
    bundle=install/"Contents/Resources"
    command=[str(install/"Contents/MacOS/Silver Bullet")]
program=bundle/"program"
ffmpeg=bundle/"bin"/("ffmpeg.exe" if win else "ffmpeg")
probe=ffmpeg.with_name("ffprobe.exe" if win else "ffprobe")
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
manifest=json.loads((program/"app-files.json").read_bytes())
common={k:v for k,v in manifest["files"].items() if not k.startswith("tools/inspo-runtime/")}
assert len(common)==622 and len(manifest["files"])==624 and manifest["version"]=="1.2.3"
assert hashlib.sha256(json.dumps(dict(files=common,version="1.2.3"),sort_keys=True).encode()).hexdigest()=="34abf2da87d837a8361cb78417347cd7085343a36830d95695552df980599780"
assert all(digest(program/n)==v for n,v in manifest["files"].items())
print('Verified the 624 program files of 1.2.3, including the 622 common files.',flush=True)
def wait(fn,t,what):
    end=time.monotonic()+t
    while time.monotonic()<end:
        assert proc.poll() is None, "The installed application exited"
        try:
            ans=fn()
            if ans:return ans
        except (ValueError,KeyError,PermissionError,FileNotFoundError,requests.RequestException):
            pass
        time.sleep(.8)
    raise TimeoutError("Unavailable: "+what)
def launch():
    return subprocess.Popen(command,env=env,cwd=program if sys.argv[2]=='runtime' else work)
def shutdown():
    if proc.poll() is None:
        subprocess.run(command+["--quit"],env=env,cwd=program if sys.argv[2]=='runtime' else work,timeout=60,check=True)
        assert proc.wait(timeout=35)==0
def entry(port):
    return subprocess.check_output([sys.executable,"-B","-m","desktop.entry",str(port)],cwd=studio,
              env=dict(env,SILVER_BULLET_APP="1",SILVER_BULLET_BUNDLE=str(bundle)),text=True,timeout=40).strip()
def session():
    port=wait(lambda:json.loads((data/"port.json").read_text())["port"],100,"app port")
    base="http://127.0.0.1:"+str(port)
    c=requests.Session();c.trust_env=False;c.headers.update(Origin=base)
    wait(lambda:c.get(base+"/health",timeout=2).json().get("service")=="silver-bullet",120,"Studio")
    assert c.get(base+"/api/desktop",timeout=12).status_code in (401,403)
    assert c.post(base+"/api/session",json=dict(entry=entry(port)),timeout=15).ok
    assert c.get(base+"/api/desktop",timeout=20).json()["version"]=="1.2.3"
    return base,c,port
def call(action,**props):
    res=c.post(base+"/api/desktop",json=dict(action=action,**props),timeout=45)
    assert res.ok,(action,res.status_code)
def read(**params):
    resp=c.get(base+"/api/cut-room",params=dict(brand="california",segments=1,**params),timeout=18)
    resp.raise_for_status()
    return resp.json()
def catalog():
    opts=read(workflow="footage",folders=1,subjects=1)["folders"]
    key=next((f["id"] for f in opts if f.get("online") and f["label"]=="Camera B"),None)
    if not key:return
    board=read(workflow="footage",folder=key,subjects=1)
    if len(board["rows"])==len(originals) and not board.get("indexing") and all(r.get("poster") for r in board["rows"]):return board
def inspect_movie(result):
    assert re.fullmatch('[0-9a-f]{18}',result["id"]) and re.fullmatch('[0-9a-f]{18}',result["job"])
    d=read(job=result["job"],status=1)["job"]
    assert d["state"]=="done" and d["kind"]=="create" and d["result"]==result["id"] and d["id"]==result["job"]
    path="/media/cut-room/"+result["id"]+"/movie.mp4"
    r=c.get(base+path,timeout=30)
    assert r.ok and len(r.content)>1600 and r.headers.get("Content-Type","").startswith("video/")
    assert denied.get(base+path,timeout=10).status_code in (401,403)
    seek=c.get(base+path,headers={"Range":"bytes=21-55"},timeout=15)
    assert seek.status_code==206 and seek.content==r.content[21:56]
    return r.content
def log_diagnostics():
    try:
        movies=[p for p in data.rglob("movie.mp4") if p.is_file() and p.parent.name and re.fullmatch('[0-9a-f]{18}',p.parent.name)]
        for p in movies[:2]:
            info=json.loads(subprocess.check_output([str(probe),"-v","error","-count_frames","-show_entries","stream=codec_name,pix_fmt,profile,level,width,height,nb_read_frames","-of","json",str(p)],timeout=30))
            print("Verified output streams",info['streams'],p.stat().st_size,flush=True)
            path="/media/cut-room/"+p.parent.name+"/movie.mp4"
            r=c.get(base+path,timeout=25)
            print("Rendered movie retrieval",r.status_code,r.headers.get("Content-Type"),r.content==p.read_bytes(),flush=True)
    except Exception as e:print('Output check unavailable',type(e).__name__,flush=True)
    try:
        db=studio/"data/studio.sqlite"
        with contextlib.closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True)) as status:
            states=status.execute("SELECT state,updated,message,result IS NOT NULL FROM studio_cut_jobs").fetchall()
            for state,updated,msg,ready in states:
                kind=next((p for p in ("Reviewing","Making","Checking","Rendering","Preparing","Verifying","Finding","Saved","Recording","Waiting","Building","Reading","Done","Opening") if str(msg).startswith(p)),"other")
                print("Render status",state,"stage",kind,"has result",bool(ready),"updated",updated,flush=True)
        movies=[p for p in (studio/"data"/"cut-room").rglob("movie.mp4") if p.is_file()]
        print("Generated movie count",len(movies),"byte lengths",[m.stat().st_size for m in movies[:3]],flush=True)
    except Exception as error:print("Status unavailable",type(error).__name__,flush=True)
    frames=set()
    for p in (data/"Logs").glob("*.log"):
        for line in p.read_text(errors='replace').splitlines()[-100:]:
            where=re.search(r'File ".*[/\\]([a-zA-Z0-9_-]+\.py)", line (\d+)',line)
            if where:frames.add(where.groups())
            err=re.match('([A-Za-z]{2,40}(?:Error|Exception)):',line)
            if err:frames.add((err.group(1),''))
    print("Diagnostic code locations",sorted(frames)[:11],flush=True)
    if (data/"jobs.json").exists():
        print("Running workers",sum(bool(v.get("running")) for v in json.loads((data/"jobs.json").read_text()).values()),flush=True)
    try:
        index=data/"Reel Remake"/"library"
        print('Camera files indexed',len(json.loads((index/"clips.json").read_bytes())),'vectors',len(list((index/"vectors").glob("*.npy"))),'subject index present',(index/"subjects-v1.sqlite").exists(),flush=True)
    except Exception:pass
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

if sys.argv[-1]=='probe':
    import sqlite3
    with isolated_home(prefix='Desktop Library QA ') as place:
        work=Path(place)
        data=work/"App data";studio=data/"Studio"
        env={k:v for k,v in os.environ.items() if not k.startswith(("SILVER_BULLET","STUDIO_","GITHUB","GH_","PYTHON","OPENAI","CLAUDE","CODEX","ANTHROPIC","ACTIONS_","REEL_"))}
        env.update(SILVER_BULLET_DATA=str(data),SILVER_BULLET_BUNDLE=str(bundle),HF_HUB_OFFLINE='1')
        if not win:env.update(HOME=str(work),PATH="/usr/bin:/bin:/usr/sbin:/sbin",TMPDIR=str(work))

        denied=requests.Session();denied.trust_env=False
        proc=launch()
        try:
            base,c,port=session()
            call("name",name="Example",studio="Sample")
            folders=read(workflow="footage",folders=1,subjects=1)
            def compare(f):
                with f.open('rb') as stream:
                    path,opened=f.stat(),os.fstat(stream.fileno())
                    attributes=('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns')
                    print('File measurement',f==f.resolve(),[a for a in attributes if getattr(path,a)!=getattr(opened,a)],'has file ID',bool(opened.st_ino),flush=True)
            compare(program/'app-files.json')
            dbpath=studio/'data/studio.sqlite'
            assert dbpath.is_file()
            print('Database folder',dbpath==dbpath.resolve(),flush=True)
            key='ca032034bab11c1234'
            root=dbpath.resolve().parent/'cut-room'/'california'/key
            assert root.is_relative_to(Path(place).resolve()) and root.resolve()==root
            root.mkdir(parents=True)
            movie=root/'movie.mp4'
            subprocess.run([str(ffmpeg),'-hide_banner','-loglevel','error','-nostdin','-f','lavfi','-i','testsrc2=size=320x240:rate=30','-t','1','-an','-c:v','libx264','-pix_fmt','yuv420p','-movflags','+faststart',str(movie)],check=True,timeout=25)
            compare(movie)
            url='/media/cut-room/'+key+'/movie.mp4'
            original=movie.read_bytes()
            stamp=digest(movie)
            card=dict(id=key,video=url,sha256=stamp)
            body=dict(family=key,files={'movie.mp4':stamp})
            with contextlib.closing(sqlite3.connect(dbpath)) as db:
                db.execute('INSERT INTO studio_cut_versions (brand,id,family,saved,created,card,body) VALUES (?,?,?,?,?,?,?)',('california',key,key,1,int(time.time()),json.dumps(card),json.dumps(body)))
                db.commit()
            def serve(headers=None):
                r=c.get(base+url,headers=headers,timeout=20)
                messages=['Draft media unavailable','Video changed while verifying playback','This exact video version is no longer available','File unavailable','Unknown draft media','That cut is no longer in this workspace.','The private opening media has changed.','Unknown route','Media size changed']
                status=None
                if r.status_code==404:
                    msg=r.json().get('error')
                    status=msg if msg in messages else 'other'
                print('Playback check',r.status_code,status,r.headers.get('Content-Type'),'same',r.content==(original[21:56] if headers else original),flush=True)
                return r
            assert denied.get(base+url,timeout=10).status_code in (401,403)
            full=serve()
            fragment=serve({'Range':'bytes=21-55'})
            assert full.content==original and full.status_code==200 and fragment.status_code==206 and fragment.content==original[21:56]
            movie.write_bytes(bytes([original[0]^1])+original[1:])
            assert serve().status_code==404
            print('Refused changed bytes, passed private media check.')
        finally:shutdown()

    sys.exit(0)

with isolated_home(prefix='Desktop Library QA ') as place:
    work=Path(place)
    data=work/"App data";studio=data/"Studio"
    env={k:v for k,v in os.environ.items() if not k.startswith(("SILVER_BULLET","STUDIO_","GITHUB","GH_","PYTHON","OPENAI","CLAUDE","CODEX","ANTHROPIC","ACTIONS_","REEL_"))}
    env.update(SILVER_BULLET_DATA=str(data),SILVER_BULLET_BUNDLE=str(bundle),HF_HUB_OFFLINE='1')
    if not win:env.update(HOME=str(work),PATH="/usr/bin:/bin:/usr/sbin:/sbin",TMPDIR=str(work))
    camera=work/"Camera B"
    make(camera,ffmpeg)
    originals={f:digest(f) for f in camera.glob("*.mp4")}
    assert len(originals)==10
    denied=requests.Session();denied.trust_env=False
    proc=launch()
    try:
        base,c,port=session()
        call("name",name="Example",studio="Sample")
        t=time.monotonic()
        call("add-folder",path=str(camera))
        board=wait(catalog,240,"subject indexing and generated posters")
        print("Scanned",len(board["rows"]),"generated camera files in",round(time.monotonic()-t,2),"s.",flush=True)
        measure(data/"Reel Remake"/"library",board)
        print("Automatic subjects",[(g['id'],len(g['clips']),g['picks']) for g in board['subjects']],flush=True)
        assert board["subjects"],"The automatic scanner did not find a three-view subject."
        group=next(g for g in board["subjects"] if g["id"]=="coast")
        assert 3<=group["picks"]<=len(group["clips"])<=len(originals)
        assert re.fullmatch("[a-z]+",group["id"])
        for clip in group["clips"]:
            url=clip["poster"]
            assert url.startswith("/media/cut-room/footage/") and denied.get(base+url,timeout=20).status_code in (401,403)
            p=c.get(base+url,timeout=20)
            assert p.ok and p.content[:2]==bytes([255,216])
        tour=(base_dir/"library-check.js").read_text().replace('SUBJECT',group["id"])
        implementation=runpy.run_path(str(base_dir/"desktop-library.py"))
        result=implementation['open_window'](base,entry(port),tour,640)
        print("View reached, state at return",result.get("stateInfo"),flush=True)
        assert result["count"]==group["picks"] and result["tiles"]==len(group["clips"])
        movie=inspect_movie(result)
        target=work/"private-edit.mp4";target.write_bytes(movie)
        video=json.loads(subprocess.check_output([str(probe),"-v","error","-select_streams","v:0","-count_frames","-show_streams","-of","json",str(target)],timeout=30))["streams"][0]
        frames=int(video['nb_read_frames'])
        seconds=float(video['duration'])
        print("First group ms",result["found"],"time to open edit ms",result["elapsed"],"shots offered",result["count"],"control height",result["ctah"],"px",flush=True)
        print("Private result",frames,"decoded frames,",seconds,"s, bytes",len(movie),"two replays",json.dumps(result["plays"]),flush=True)
        assert len(result["plays"])==2 and all(abs(v["end"]-seconds)<.07 and v['width']==video['width'] and v['height']==video['height'] and v["last"]>seconds-.14 and v["first"]<.22 for v in result["plays"])
        assert all(digest(f)==ident for f,ident in originals.items())
        shutdown()
        proc=launch()
        base,c,port=session()
        assert inspect_movie(result)==movie
        assert all(digest(f)==ident for f,ident in originals.items())
        print("Exact job and rendered bytes reopened after restart, seeking worked, unpaired access denied, all originals unchanged.",flush=True)
    except Exception:
        log_diagnostics()
        raise
    finally:shutdown()
