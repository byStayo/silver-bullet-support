"""UI check on an isolated desktop origin. No footage, tokens or profile data go into logs."""
import json
import subprocess
import sys
from pathlib import Path
from threading import Event
from urllib.parse import quote, urlsplit

TOUR = r"""
(async () => {
 const phase = () => sessionStorage.getItem("qa-step") || "make";
 const next = step => sessionStorage.setItem("qa-step",step);
 const finish = value => window.pywebview.api.result(value);
 const pause = ms => new Promise(resolve=>setTimeout(resolve,ms));
 const visible = el => !!(el && el.offsetWidth && el.offsetHeight && !el.disabled);
 const button = label => Array.from(document.querySelectorAll('button')).find(el=>visible(el)&&el.innerText.trim()===label);
 async function wait(f, seconds=35){
    const deadline = performance.now() + seconds*1000;
    while(performance.now() < deadline){
      const found=f();if(found)return found;
      await pause(130);
    }
    throw Error('timeout')
 }
 async function click(q,step){
    const element=await wait(()=>{const e=typeof q==='string'?document.querySelector(q):q();return visible(e)&&e});
    element.scrollIntoView({block:"center"});
    next(step);element.click();
 }
 if (window._sbLibraryCheck) return;
 window._sbLibraryCheck=true;
 try {
  if(phase()==="make"){
   await wait(()=>location.pathname==='/make'&&!location.hash.includes("entry=")&&document.body.dataset.ready!==undefined);
   if(!document.getElementById("match-open")||!document.querySelector('a[href="/static/subject-editor.html"]'))throw Error("make");
   return await click('a[href="/#library"]','library');
  }
  if(phase()==='library'){
   await click(()=>button('Footage'),'footage');
   await wait(()=>document.querySelectorAll('.fs-clips .fs-matches .fs-tile').length>=1,40);
   const tab=document.querySelector('.fs-title [data-go="library/footage"]');
   if(!tab||tab.offsetHeight<44)throw Error("target");
   return await click('a[href="/make#footage"]','settings');
  }
  if(phase()==="settings"){
    await wait(()=>document.querySelector("#setup-title")?.textContent==="Settings"&&button("Done")&&button("Add a folder"));
    const list=document.querySelector('#setup ol > li');
    if(!list || !list.contains(button("Add a folder")))throw Error("order");
    return await click(()=>button("Done"),"return");
  }
  if (phase()==="return"){
    await wait(()=>location.hash==="#library/footage"&&document.querySelectorAll(".fs-matches .fs-tile").length>0);
    const area=document.querySelector(".fs-clips");
    if (document.documentElement.scrollWidth>innerWidth+1 || area.scrollWidth>area.clientWidth+2) throw Error("overflow");
    const card=await wait(()=>document.querySelector('.fs-matches button[data-footage="clip"]'));
    card.click();
    await wait(()=>card.getAttribute("aria-pressed")==="true"||document.querySelector('.fs-matches button[aria-pressed="true"]'));
    await click('[data-footage="clear"]','cleared');
    await wait(()=>!document.querySelector('.fs-matches button[aria-pressed="true"]'));
    return finish({ok:true,back:true,select:true,width:innerWidth,clips:document.querySelectorAll(".fs-matches .fs-tile").length});
  }
  throw Error("page");
 }catch(e){
  const reason=["page","overflow","target","order","timeout","make"].includes(e.message)?e.message:"unavailable";
  return finish({ok:false,step:phase(),reason});
 }
})()
"""
def open_window(base, entry, script=TOUR, timeout=180):
    parsed=urlsplit(base)
    assert parsed.scheme=="http" and parsed.hostname=="127.0.0.1" and parsed.port and not parsed.path
    assert entry and "\n" not in entry
    url=base+"/make#entry="+quote(entry,safe="")
    if sys.platform=="darwin":
        native=Path(__file__).with_name("mac-window")
        result=json.loads(subprocess.check_output([str(native)],input=json.dumps(dict(url=url,script=script)).encode(),timeout=timeout))
    else:
        assert sys.platform=="win32"
        import webview, ctypes
        loader=Path(webview.__file__).parent / "lib/runtimes/win-x64/native/WebView2Loader.dll"
        ctypes.WinDLL(str(loader))
        from webview.platforms import winforms
        assert winforms.renderer=="edgechromium"
        result=[];done=Event()
        class Verdict:
            def screenshot(self, name):
                import os,io
                from System import Action
                from System.IO import MemoryStream
                from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat
                from PIL import Image
                if name not in ('01-topics','02-coastline','03-film','04-editor','05-watch','06-search','07-restored'):
                    raise ValueError('Unknown stage')
                stage='native'
                try:
                    folder=Path(os.environ['LOCALAPPDATA'])/'SBProof'
                    assert folder.is_dir() and folder.parent.is_dir()
                    form=win.native
                    assert form.InvokeRequired
                    tasks=[]
                    stream=MemoryStream()
                    def snap():
                        def children(control):
                            for view in control.Controls:
                                if view.GetType().FullName=='Microsoft.Web.WebView2.WinForms.WebView2':
                                    yield view
                                elif view.HasChildren:
                                    yield from children(view)
                        views=list(children(form))
                        if len(views)!=1:return
                        core=views[0].CoreWebView2
                        address=urlsplit(str(core.Source))
                        if address.scheme!='http' or address.netloc!=parsed.netloc or 'entry=' in address.fragment:return
                        tasks.append(core.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,stream))
                    stage='invoke'
                    form.Invoke(Action(snap))
                    stage='capture'
                    if len(tasks)!=1 or not tasks[0].Wait(12000):raise RuntimeError('No capture')
                    data=bytes(stream.ToArray())
                    stream.Dispose()
                    stage='pixels'
                    assert 9000<len(data)<8500000 and data.startswith(b'\x89PNG\r\n\x1a\n')
                    with Image.open(io.BytesIO(data)) as opened:
                        assert opened.width>=820 and opened.height>=470
                        limits=opened.convert('L').getextrema()
                        assert limits[1]-limits[0]>60
                    with (folder/(name+'.png')).open('xb') as out:out.write(data)
                    print('Window evidence',name,len(data),flush=True)
                    return True
                except Exception as exc:
                    print('Window issue',name,stage,type(exc).__name__,flush=True)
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
        if phase not in ("make","library","footage","settings","return","cleared","group","pick","render","replay1","replay2","preview","across","resumed","edit","review","select","watch"):phase="other"
        if status not in ("page","overflow","target","order","timeout","make","playback","unavailable","group","render"):status="other"
        raise RuntimeError("Library window stopped at "+phase+" ("+status+")")
    return outcome

if __name__=="__main__":
    result=open_window(sys.argv[1],sys.stdin.readline().strip())
    assert result["select"] and result["back"] and result["clips"]>=1
    print("Native Library window opened Footage, managed the folder, returned with Done and selected and cleared a clip. Width",int(result["width"]),flush=True)
