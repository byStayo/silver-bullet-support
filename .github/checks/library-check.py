import sqlite3, contextlib, hashlib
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
assert hashlib.sha256(json.dumps(dict(files=common,version="1.2.3"),sort_keys=True).encode()).hexdigest()=="76e53ea3395df1e019fce92eca0377159fd485bb5b3ccbc63fa43e61243ee117"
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
            states=status.execute("SELECT state,updated,message,result IS NOT NULL FROM studio_cut_jobs WHERE kind='create'").fetchall()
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
