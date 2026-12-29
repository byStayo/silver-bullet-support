import contextlib
"""Generate an offline validation set of animated coastal scenes. Each is original test input."""
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np
from math import sin,cos,pi
import subprocess,random

def scene(i,folder):
    r=random.Random(7913+i)
    W,H=640,480
    y,x=np.indices((H,W),dtype=np.float32)
    dusk=i%4==1
    horizon=r.randrange(142,301)
    depth=np.clip((y-horizon)/(H-horizon),0,1)
    sky=np.clip(y/horizon,0,1)
    def mix(a,b,v):
        return np.array(a)+(np.array(b)-np.array(a))*v[:,:,None]
    top=[(7,86,156),(67,46,119),(0,143,195),(70,116,150)][i%4]
    bottom=[(220,240,255),(255,160,77),(182,235,245),(190,207,210)][i%4]
    waterA=[(16,107,165),(130,80,95),(15,174,177),(54,109,130)][i%4]
    waterB=[(5,38,85),(29,31,63),(7,68,122),(17,45,59)][i%4]
    rgb=mix(top,bottom,sky)
    sunx=r.randint(40,590)
    suny=horizon-r.randint(16,77)
    light=np.exp(-((x-sunx)**2+(y-suny)**2)/(8700 if dusk else 6300))
    rgb+=light[:,:,None]*(83 if dusk else 23)
    sea=mix(waterA,waterB,depth)
    noise=np.random.default_rng(4500+i)
    chop=(np.sin(y*1.42+np.sin(x*.048+y*.032)*1.5)+np.sin(y*.3+x*.013)+2.2*np.sin(y*2.74+x*.02)+noise.normal(size=x.shape)*.37)
    sea+=np.maximum(0,chop-1.7)[:,:,None]*(9+9*depth[:,:,None])
    sea+=np.exp(-((x-sunx)/(20+depth*74))**2)[:,:,None]*np.maximum(chop,0)[:,:,None]*(34 if dusk else 14)
    rgb=np.where(y[:,:,None]<horizon,rgb,sea)
    im=Image.fromarray(np.uint8(np.clip(rgb,0,255)))
    d=ImageDraw.Draw(im)
    if dusk:d.ellipse((sunx-21,suny-21,sunx+21,suny+21),fill=(255,241,143))
    for j in range(r.randint(4,11)):
        a=r.randint(-50,W); b=r.randint(24,horizon-48)
        for k in range(10):
            px=a+r.randint(-30,34);h=r.randint(4,12)
            d.ellipse((px-22,b-h,px+22,b+h//3),fill=(251,202,149) if dusk else (235,242,246))
    flip=i%2==1
    base=r.randint(horizon+42,419)
    cx=[139,318,473,87,405,242][i%6]
    for k in range(3):
        sl=r.uniform(.25,1.02)
        u=r.uniform(.04,.15)
        ridge=[(a,base-9+int((a-cx)*sl)+int(10*sin(a*u)+8*sin(a*.009))+r.randint(0,9)+k*24) for a in range(0,660,7)]
        d.polygon(ridge+[(660,H),(0,H)],fill=[(87,112,56),(97,86,77),(48,53,56)][k] if not dusk else [(68,50,63),(41,33,58),(26,25,42)][k])
    scale=r.uniform(.69,1.23)
    height=min(base-39,int((158+35*(i%3))*scale))
    width=int(height*.116)
    up=base-height
    alabaster=(248,245,224) if not dusk else (211,170,132)
    red=(190,40,25) if not dusk else (113,37,33)
    rail=(38,45,55)
    def w(t):return int(width*(.62+.52*t))
    for row in range(9):
        lo,hi=row/9,(row+1)/9
        y0=round(up+height*lo);y1=round(up+height*hi)
        color=red if (row in ((2,3,6,7) if i%3==0 else (3,4)) and i%5!=0) else alabaster
        d.polygon([(cx-w(lo),y0),(cx+w(lo),y0),(cx+w(hi),y1),(cx-w(hi),y1)],fill=color)
        d.polygon([(cx+w(lo)//2,y0),(cx+w(lo),y0),(cx+w(hi),y1),(cx+w(hi)//2,y1)],fill=tuple(int(v*.74) for v in color))
    for j in [1,4,7]:
        a=up+height*j//9
        d.rectangle((cx-3,a,cx+3,a+9),fill=rail)
    d.rectangle((cx-6,base-23,cx+6,base),fill=rail)
    d.rectangle((cx-width,up-6,cx+width,up),fill=rail)
    t=max(10,int(width*.68))
    d.rectangle((cx-t,up-t-9,cx+t,up-7),fill=(255,231,154),outline=rail,width=3)
    for j in [-1,0,1]:
        a=cx+j*t//2; d.line((a,up-t-9,a,up-7),fill=rail,width=2)
    d.polygon([(cx-t-5,up-t-9),(cx+t+5,up-t-9),(cx,up-2*t-12)],fill=red)
    d.line((cx,up-2*t-19,cx,up-2*t-10),fill=rail,width=2)
    if i%3:
        dx=max(38,cx-width-47)
        d.rectangle((dx-32,base-36,dx+32,base),fill=alabaster)
        d.polygon([(dx-40,base-36),(dx+39,base-36),(dx+18,base-53),(dx-20,base-53)],fill=red)
        for b in [-20,-4,12]:d.rectangle((dx+b,base-25,dx+b+8,base-12),fill=rail)
    if flip:im=im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    file=folder/f"fixture-{i:02d}.png";im.save(file)
    return file
def make(folder,ffmpeg):
    folder.mkdir()
    for i in range(10):
        frame=scene(i,folder.parent)
        target=folder/f"Camera-{i:02d}.mp4"
        filt="crop=588:444:x='8+19*t/4':y='8+6*sin(t)',scale=640:480:flags=bicubic,format=yuv420p"
        subprocess.run([str(ffmpeg),"-v","error","-nostdin","-threads","1","-filter_threads","1","-framerate","30","-loop","1","-i",str(frame),"-vf",filt,"-an","-t","4","-c:v","libx264","-threads","2","-crf","16","-g","30","-color_primaries","bt709","-color_trc","bt709","-colorspace","bt709","-movflags","+faststart",str(target)],check=True,timeout=35)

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
        assert result["count"]==group["picks"] and result["tiles"]==len(group["clips"])
        assert result["speakerGap"]>=4 and result["listenWidth"]>100
        print("Listen control gap",result["speakerGap"],"width",result["listenWidth"],flush=True)
        movie=inspect_movie(result)
        target=work/"private-edit.mp4";target.write_bytes(movie)
        video=json.loads(subprocess.check_output([str(probe),"-v","error","-select_streams","v:0","-count_frames","-show_streams","-of","json",str(target)],timeout=30))["streams"][0]
        frames=int(video['nb_read_frames'])
        seconds=float(video['duration'])
        print('Private cut SHA256',digest(target),flush=True)
        print("First group ms",result["found"],"time to open edit ms",result["elapsed"],"shots offered",result["count"],"control height",result["ctah"],"px",flush=True)
        print("Private result",frames,"decoded frames,",seconds,"s, bytes",len(movie),"two replays",json.dumps(result["plays"]),flush=True)
        assert len(result["plays"])==2 and all(abs(v["end"]-seconds)<.07 and v['width']==video['width'] and v['height']==video['height'] and v["last"]>seconds-.14 and v["first"]<.22 for v in result["plays"])
        assert all(digest(f)==ident for f,ident in originals.items())
        shutdown()
        proc=launch()
        base,c,port=session()
        assert inspect_movie(result)==movie
        assert all(digest(f)==ident for f,ident in originals.items())
        with (Path(os.environ["RUNNER_TEMP"])/"generated-cut.mp4").open("xb") as generated:generated.write(movie)
        print("Exact job and rendered bytes reopened after restart, seeking worked, unpaired access denied, all originals unchanged.",flush=True)
    except Exception:
        log_diagnostics()
        raise
    finally:shutdown()
