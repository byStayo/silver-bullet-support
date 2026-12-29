"""Time input to loaded thumbnails in two verified public Windows builds on the same host.
Only the disposable profile and ten generated scenes are used. No real footage is read.
"""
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
def create_views(folder,ffmpeg):
    folder.mkdir()
    for i in range(10):
        frame=scene(i,folder.parent)
        target=folder/f"Camera-{i:02d}.mp4"
        filt="crop=588:444:x='8+19*t/4':y='8+6*sin(t)',scale=640:480:flags=bicubic,format=yuv420p"
        subprocess.run([str(ffmpeg),"-v","error","-nostdin","-threads","1","-filter_threads","1","-framerate","30","-loop","1","-i",str(frame),"-vf",filt,"-an","-t","4","-c:v","libx264","-threads","2","-crf","16","-g","30","-color_primaries","bt709","-color_trc","bt709","-colorspace","bt709","-movflags","+faststart",str(target)],check=True,timeout=35)


import hashlib, json, os, sys, runpy, time, subprocess, tempfile, urllib.parse, re, traceback
from pathlib import Path
import requests
assert __debug__ and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY","").lower()=="bystayo/silver-bullet-support"
assert os.environ["GITHUB_ACTOR"].lower()==os.environ["GITHUB_TRIGGERING_ACTOR"].lower()=="bystayo"
assert not os.environ.get("GH_TOKEN")
base_dir=Path(__file__).parent
win=os.name=="nt"
install=Path(sys.argv[1]).resolve()
assert win and install==Path(os.environ['ProgramFiles'])/"Silver Bullet"
assert os.environ["GITHUB_REF"]=="refs/heads/qa/windows-search-124"
bundle=install
command=[str(bundle/"Silver Bullet.exe")]
version=sys.argv[2]
updated=version=="1.2.4"
expect={"1.2.3":(622,"34abf2da87d837a8361cb78417347cd7085343a36830d95695552df980599780"),
        "1.2.4":(628,"b37eef6764af2e93bd0483d561e62496d8ac23f3a4d67ed0695ac457723b0de3")}
count,approved=expect[version]
program=bundle/"program"
ffmpeg=bundle/"bin"/("ffmpeg.exe" if win else "ffmpeg")
probe=ffmpeg.with_name("ffprobe.exe" if win else "ffprobe")
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
manifest=json.loads((program/"app-files.json").read_bytes())
common={k:v for k,v in manifest["files"].items() if not k.startswith("tools/inspo-runtime/")}
assert len(common)==count and len(manifest["files"])==count+2 and manifest["version"]==version
assert hashlib.sha256(json.dumps(dict(files=common,version=version),sort_keys=True).encode()).hexdigest()==approved
assert all(digest(program/n)==v for n,v in manifest["files"].items())
print('Verified',version,'and',count+2,'installed files.',flush=True)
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
    return subprocess.Popen(command,env=env,cwd=work)
def shutdown():
    if proc.poll() is None:
        subprocess.run(command+["--quit"],env=env,cwd=work,timeout=60,check=True)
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
    assert c.get(base+"/api/desktop",timeout=20).json()["version"]==version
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
from threading import Event
from urllib.parse import quote, urlsplit

def open_window(base, entry, script, timeout=180):
    parsed=urlsplit(base)
    assert parsed.scheme=="http" and parsed.hostname=="127.0.0.1" and parsed.port and not parsed.path
    assert entry and "\n" not in entry
    url=base+"/make#entry="+quote(entry,safe="")
    if sys.platform=="win32":
        assert sys.platform=="win32"
        import webview, ctypes
        loader=Path(webview.__file__).parent / "lib/runtimes/win-x64/native/WebView2Loader.dll"
        ctypes.WinDLL(str(loader))
        from webview.platforms import winforms
        assert winforms.renderer=="edgechromium"
        result=[];done=Event()
        class Verdict:
            def picture(self,name):
                # Only the installed app's generated test page, never an OS window.
                expected={"make":"/make","library":"/","footage":"/footage","resumed":"/"}
                try:
                    from System import Action
                    from System.IO import MemoryStream
                    from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat
                    import io
                    assert updated and name in expected
                    url=urlsplit(win.get_current_url())
                    assert url.netloc==parsed.netloc and url.path==expected[name] and "entry=" not in url.fragment
                    target=evidence/(name+".png")
                    assert not target.exists()
                    with contextlib.closing(io.BytesIO()) as raw:
                        stream=MemoryStream()
                        try:
                            pending=[]
                            def capture():
                                control=win.native.webview.CoreWebView2
                                pending.append(control.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, stream))
                            win.native.Invoke(Action(capture))
                            assert pending[0].Wait(10000)
                            raw.write(bytes(stream.ToArray()))
                        finally:
                            stream.Dispose()
                        raw.seek(0)
                        im=Image.open(raw)
                        assert im.format=="PNG" and 640<=im.width<=2400 and 380<=im.height<=1680
                        assert max(end-start for start,end in im.getextrema()[:3])>100
                        b=raw.getvalue()
                        assert 9000<len(b)<5000000
                        with target.open("xb") as f:f.write(b)
                    return True
                except Exception as e:
                    print("Capture step",name if name in expected else "unknown",type(e).__name__,traceback.extract_tb(e.__traceback__)[-1].lineno,flush=True)
                    return False
            def result(self, state):
                result.append(state)
                done.set()
        def loaded():
            if urlsplit(win.get_current_url()).netloc==parsed.netloc:
                win.run_js("window.sbReport = async value => { await window.pywebview.api.result(value); window.sbReported = true; };\n" +
                           script.replace("window.pywebview.api.result(", "window.sbReport("))
        def finish():
            import time
            if done.wait(timeout-10):
                # The native callback fires just before the WebView2 promise resolves.
                # Keep the view alive until that final response reaches the page.
                end=time.monotonic()+3
                while time.monotonic()<end:
                    if win.evaluate_js("window.sbReported === true"):
                        break
                    time.sleep(.05)
                else:
                    result.clear()
            win.destroy()
        webview.settings["ALLOW_FILE_URLS"]=False
        win=webview.create_window("Library check",url,js_api=Verdict(),width=1160,height=800)
        win.events.loaded+=loaded
        webview.start(finish,private_mode=True)
    assert len(result)==1 and isinstance(result[0],dict),"Missing Library window result"
    outcome=result[0]
    if not outcome.get("ok"):
        phase=outcome.get("step")
        status=outcome.get("reason")
        if phase not in ("make","library","footage","settings","return","cleared","group","pick","render","replay1","replay2","preview","initial","whole","letter","select","search","seek","resumed"):phase="other"
        if status not in ("page","overflow","target","order","timeout","make","playback","unavailable","group","render","picture","screen","selection","stage"):status="other"
        raise RuntimeError("Library window stopped at "+phase+" ("+status+")")
    return outcome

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


import statistics
evidence=Path(os.environ['RUNNER_TEMP'])/'screen-proof'
if not updated:evidence.mkdir()
assert evidence.is_dir() and not evidence.is_symlink()
with isolated_home(prefix='Desktop Library QA ') as place:
    work=Path(place)
    data=work/"App data";studio=data/"Studio"
    env={k:v for k,v in os.environ.items() if not k.startswith(("SILVER_BULLET","STUDIO_","GITHUB","GH_","PYTHON","OPENAI","CLAUDE","CODEX","ANTHROPIC","ACTIONS_","REEL_"))}
    env.update(SILVER_BULLET_DATA=str(data),SILVER_BULLET_BUNDLE=str(bundle),HF_HUB_OFFLINE='1')
    if not win:env.update(HOME=str(work),PATH="/usr/bin:/bin:/usr/sbin:/sbin",TMPDIR=str(work))
    camera=work/"Camera B"
    create_views(camera,ffmpeg)
    for i,title in enumerate(["Beacon1 - Sunrise", "Beacon2 - Low tide", "Beacon3 - Dusk"]):
        (camera/f"Camera-{i:02d}.mp4").rename(camera/(title+".mp4"))
    originals={f:digest(f) for f in camera.glob("*.mp4")}
    assert len(originals)==10
    sample=hashlib.sha256(json.dumps({k.name:v for k,v in originals.items()},sort_keys=True).encode()).hexdigest()
    if updated:assert json.loads((evidence/'1.2.3.json').read_text())['sample']==sample
    proc=launch()
    try:
        base,c,port=session()
        call("name",name="Example",studio="Sample")
        call("add-folder",path=str(camera))
        board=wait(catalog,240,"camera index and ten posters")
        assert len(board["rows"])==10
        print('Indexed ten generated videos',sample,flush=True)
        js=(base_dir/"compare-search.js").read_text().replace("NEW_BUILD",json.dumps(updated))
        output=open_window(base,entry(port),js,220)
        assert output['ok'] and output['restored']==updated and abs(output['batch']['seek']-1.5)<.11
        timings={}
        for mode in ("whole","letter"):
            values=output["batch"][mode]
            seq=values['warm']
            assert len(seq)==7 and all(isinstance(v,(int,float)) and 0<v<15000 for v in seq+[values['first']])
            timings[mode]=dict(first_ms=values['first'],warm_ms=seq,median_ms=statistics.median(seq))
        record=dict(version=version,engine="WebView2",view=[int(output['width']),int(output['height'])],
                    sample=sample,clips=10,timings=timings,seek_seconds=output['batch']['seek'],return_checked=updated)
        print("Observed result",json.dumps(record,sort_keys=True),flush=True)
        assert originals=={f:digest(f) for f in camera.glob("*.mp4")}
        with (evidence/(version+'.json')).open('x') as fp:json.dump(record,fp,indent=2)
        if updated:
            assert sorted(f.name for f in evidence.iterdir())==['1.2.3.json','1.2.4.json','footage.png','library.png','make.png','resumed.png']
    finally:shutdown()
