"""Exercise the app's shipped web engine and real editor on isolated synthetic video."""

import base64
import sys
from pathlib import Path
from threading import Event
from urllib.parse import urlsplit

CAROUSEL = r"""
(async () => {
  let phase = 'card';
  const wait = async (f, seconds=25) => {
    const until = Date.now() + 1000*seconds;
    while (Date.now() < until) {
      if (f()) return;
      await new Promise(r => setTimeout(r, 40));
    }
    throw Error();
  };
  const card = () => document.querySelector('#films [data-code="xSeries0001"]');
  const button = label => [...card().querySelectorAll('button')].find(b => b.textContent.trim()===label && !b.disabled);
  const choose = index => {
    const picker=card().querySelector('.carousel select');
    picker.value=String(index);
    picker.dispatchEvent(new Event('change',{bubbles:true}));
  };
  try {
    await wait(()=>card() && button('Make carousel') && card().querySelector('video').readyState>=1,45);
    const video = card().querySelector('video');
    video.muted=true;
    video.currentTime=1.25;
    await wait(()=>!video.seeking && Math.abs(video.currentTime-1.25)<.05);
    phase='open';
    button('Make carousel').click();
    await wait(()=>card().querySelectorAll('.carousel option').length===3);
    if (card().querySelector('.carousel select').value!=='1') throw Error();
    phase='preview';
    let max=0;
    const observe=()=>{if(!video.paused && !video.seeking) max=Math.max(max,video.currentTime)};
    const clock=setInterval(observe,12);
    button('Play slide').click();
    await wait(()=>max>1.15 && video.paused && !video.seeking && Math.abs(video.currentTime-1.5)<.05 && button('Play slide'));
    clearInterval(clock);
    if (max>2.15) throw Error();
    phase='choices';
    choose(0); button('Photo').click();
    choose(2); button('Photo').click();
    const summary=()=>card().querySelector('.carousel [role="status"]').textContent;
    if (!summary().includes('2 photos') || !summary().includes('1 video')) throw Error();
    phase='save';
    button('Save slides').click();
    await wait(()=>summary().includes('3 slides saved') || card().querySelector('.carousel [role="alert"]:not([hidden])'),70);
    if (!summary().includes('3 slides saved')) {
      const msg=card().querySelector('.carousel [role="alert"]').textContent;
      const terms=['Make room','shot times','newer version','saved. Try','match the finished','didn’t line','was moved','didn’t keep','didn’t answer','choose the slides','Couldn’t save','Couldn’t verify','already being'];
      phase='save-'+terms.findIndex(t=>msg.includes(t));
      throw Error();
    }
    phase='return';
    button('Done').click();
    await wait(()=>!card().querySelector('.carousel') && video.controls && video.loop && !video.seeking && Math.abs(video.currentTime-1.25)<.05);
    window.pywebview.api.result({ok:true, end:max});
  } catch (_) { window.pywebview.api.result(phase); }
})();
"""

TRIAL = r"""
(() => {
  const by = id => document.getElementById(id);
  let done = false;
  const report = state => {
    if (!done) {
      done = true;
      window.pywebview.api.result(state);
    }
  };
  const visible = id => by(id) && by(id).getClientRects().length;
  const waitFor = (id, run) => {
    const transition = () => {
      if (visible("problem")) return report("editor-error");
      if (visible("unsupported")) return report("no-encoder");
      if (!visible(id)) return;
      observer.disconnect();
      try { run(); } catch { report("action-failed"); }
    };
    const observer = new MutationObserver(transition);
    observer.observe(document.body,{childList:true,subtree:true,attributes:true});
    transition();
  };
  waitFor("browse", () => {
    const input=by("reference"), drops=new DataTransfer();
    const bytes=Uint8Array.from(atob("MOVIE_BASE64"),ch=>ch.charCodeAt(0));
    drops.items.add(new File([bytes],"Test.mp4",{type:"video/mp4"}));
    input.files=drops.files;
    input.dispatchEvent(new Event("change",{bubbles:true}));
    waitFor("direct", () => {
      by("direct").click();
      waitFor("ready", () => {
        const v=by("result"), save=by("save");
        if (Math.abs(v.duration-15)>.025 || v.duration<14.95 ||
            !v.currentSrc.startsWith("blob:") || v.currentSrc!==save.href ||
            !save.download.endsWith(".mp4")) return report("incomplete-video");
        const inspect = red => {
          const canvas=document.createElement("canvas");
          canvas.width=canvas.height=4;
          const ctx=canvas.getContext("2d");
          ctx.drawImage(v,0,0,4,4);
          const [r,g,b]=ctx.getImageData(2,2,1,1).data;
          return red ? r>145 && b<105 : b>140 && r<105;
        };
        v.muted=true;
        // A seek can complete before the newly decoded frame is painted.
        // Inspect during playback, including frames rendered past the cut.
        let blue=false,red=false;
        v.ontimeupdate=()=>{
          if (v.seeking) return;
          if (!blue && v.currentTime>.25 && v.currentTime<3 && inspect(false)) {
            blue=true;
            v.currentTime=13.5;
          }
          if (blue && v.currentTime>14 && inspect(true)) red=true;
        };
        v.onended=()=>{
          if (!blue) return report("start-pixel");
          if (!red && !inspect(true)) return report("last-pixel");
          report(v.currentTime>14.94?"passed":"too-short");
        };
        v.currentTime=0;
        v.play().catch(()=>report("playback"));
      });
    });
  });
})();
"""


def source(ffmpeg, target):
    import subprocess

    subprocess.run(
        [
            str(ffmpeg), "-nostdin", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=0x1945d2:s=240x160:r=12:d=13",
            "-f", "lavfi", "-i", "color=c=0xd92c1f:s=240x160:r=12:d=2",
            "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(target),
        ],
        check=True, timeout=45,
    )


# Runs inside the installed app's embedded browser with synthetic clips only.
REVIEW = r"""
(async () => {
    const get = q => document.querySelector(q);
    let done = false;
    const finish = result => {
        if (done) return;
        done = true;
        window.pywebview.api.result(result);
    };
    let stage = "make";
    const require = flag => { if (!flag) throw Error(stage); };
    const wait = test => new Promise((resolve, reject) => {
        if (test()) return resolve();
        const observer = new MutationObserver(() => {
            if (test()) { observer.disconnect(); clearTimeout(timer); resolve(); }
        });
        const timer = setTimeout(() => { observer.disconnect(); reject(Error(stage)); }, 20000);
        observer.observe(document.body, {childList:true,attributes:true,subtree:true,characterData:true});
    });
    try {
        await wait(() => get("#match-open") && get("#match-open").getClientRects().length);
        get("#match-open").click();
        stage = "review-entry";
        await wait(() => get('#match input[accept=".html"]'));
        const input = get('#match input[accept=".html"]');
        require(Array.from(document.querySelectorAll("#match button")).some(b =>
            b.textContent === "Open blind review" && b.getClientRects().length));
        const file = new File(["REVIEW_PACKET"], "Review.html", {type:"text/html"});
        const transfer = new DataTransfer();
        transfer.items.add(file);
        input.files = transfer.files;
        stage = "open-packet";
        input.dispatchEvent(new Event("change",{bubbles:true}));
        await wait(() => get(".blind video") && get(".br-play"));
        const film = get(".blind video");
        const choices = () => Array.from(document.querySelectorAll(".br-options button"));
        require(get(".blind select").options.length === 10);
        require(choices().length === 4 && choices().every(b => b.disabled));
        const order = [], quality = [];
        film.muted = true;
        film.addEventListener("ended", () => {
            order.push(film.getAttribute("aria-label").split(" ")[0]);
            const q = film.getVideoPlaybackQuality?.();
            quality.push([film.playbackRate,film.currentTime,film.played.length,
                          film.played.length ? film.played.end(0)-film.played.start(0) : 0,
                          q?.totalVideoFrames ?? null,q?.droppedVideoFrames ?? null]);
        },true);
        stage = "normal-speed";
        get(".br-play").click();
        await wait(() => order.length === 3 || get(".br-status")?.textContent.length);
        require(order.join(",") === "Reference,A,B");
        require(quality.every(q => q[0] === 1 && q[1] > 1.9 && q[2] === 1 && q[3] > 1.9));
        stage = "review-gate";
        require(choices().every(b => !b.disabled && b.getAttribute("aria-pressed") === "false"));
        require(get(".blind").innerText.includes("All three played at 1×"));
        finish({result:"passed",quality});
    } catch (e) { finish(stage); }
})();
"""


def packet(ffmpeg):
    import json, hashlib, subprocess
    movies = {}
    for i, label in enumerate(("Reference", "A", "B")):
        target = Path.cwd()/("review-"+str(i)+".mp4")
        subprocess.run([
            str(ffmpeg), "-nostdin", "-loglevel", "error", "-f", "lavfi",
            "-i", "testsrc2=size=216x384:rate=12:duration=2",
            "-vf", "hue=h=" + str(60*i), "-an", "-c:v", "libx264", "-threads", "1",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(target)
        ], check=True, timeout=30)
        data = target.read_bytes()
        movies[label] = (hashlib.sha256(data).hexdigest(), base64.b64encode(data).decode("ascii"))
    assert len(set(d for d,b in movies.values())) == 3
    deck = {"schema":1,"kind":"synthetic","rounds":[]}
    media = {}
    for i in range(1,11):
        row = {}
        for label in sorted(movies):
            key = f"{i:02d}-{label}.mp4"
            digest, media[key] = movies[label]
            row[label] = {"file":key,"ms":2000,"sha256":digest}
        deck["rounds"].append(row)
    def compact(x):
        return json.dumps(x,separators=(",",":"))
    identity = hashlib.sha256(compact(deck).encode()).hexdigest()
    record = dict(deck=deck,lengths=list(map(len,media.values())),media=media,packet_id=identity)
    return '<script type="application/json" id="blind-data">'+compact(record)+'</script>'


def check(base, clip, review=False):
    if sys.platform != "darwin":
        import webview
    if sys.platform == "win32":
        import ctypes
        loader = Path(webview.__file__).parent / "lib/runtimes/win-x64/native/WebView2Loader.dll"
        ctypes.WinDLL(str(loader))
        from webview.platforms import winforms
        assert winforms.renderer == "edgechromium"

    assert urlsplit(base).hostname == "127.0.0.1"
    result = []
    finished = Event()
    if review:
        import json
        from urllib.parse import quote
        entry = sys.stdin.readline().strip()
        assert entry and "\n" not in entry
        url = base + "/make#entry=" + quote(entry, safe="")
        script = CAROUSEL if sys.argv[3:]==["carousel"] else REVIEW.replace('"REVIEW_PACKET"', json.dumps(packet(sys.argv[2])))
    else:
        url = base + "/static/subject-editor.html"
        script = TRIAL.replace("MOVIE_BASE64", base64.b64encode(clip.read_bytes()).decode("ascii"))

    if sys.platform == "darwin":
        import json, subprocess
        native = Path(__file__).with_name("mac-window")
        payload = json.dumps(dict(url=url,script=script)).encode("utf-8")
        response = subprocess.run([str(native)],input=payload,stdout=subprocess.PIPE,timeout=175,check=True)
        result = json.loads(response.stdout)
    else:
        class Verdict:
            def result(self, state):
                result.append(state)
                finished.set()

        def loaded():
            win.run_js("window.sbReport = async value => { await window.pywebview.api.result(value); window.sbReported = true; };\n" +
                           script.replace("window.pywebview.api.result(", "window.sbReport("))

        def finish():
            import time
            if finished.wait(145):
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

        webview.settings["ALLOW_FILE_URLS"] = False
        webview.settings["ALLOW_DOWNLOADS"] = True
        win = webview.create_window(
            "Silver Bullet editor check", url,
            js_api=Verdict(), width=700, height=740,
        )
        win.events.loaded += loaded
        webview.start(finish, private_mode=True)
    if sys.argv[3:]==["carousel"]:
        if len(result)!=1 or not isinstance(result[0],dict):
            allowed = ("card","open","preview","choices","save","return")+tuple("save-"+str(i) for i in range(-1,14))
            raise RuntimeError("Carousel failed at "+(result[0] if result and result[0] in allowed else "bridge"))
        assert result[0]["ok"] and 1.15 < result[0]["end"] <= 2.15
        print("Make carousel opened at the current shot, previewed it, saved photo-video-photo and restored 1.25 s.", flush=True)
        return
    if review:
        if len(result) != 1 or not isinstance(result[0],dict):
            safe = {"make","review-entry","open-packet","normal-speed","review-gate"}
            raise RuntimeError("Blind review failed at "+(result[0] if result and isinstance(result[0],str) and result[0] in safe else "bridge"))
        assert result[0].get("result") == "passed"
        rows = result[0]["quality"]
        assert len(rows) == 3 and all(len(r)==6 and r[0]==1 and 1.9<=r[3]<=2.1 for r in rows)
        print("Installed Make played Reference, A and B at 1x. No vote. Rate, time, ranges, coverage, total frames, drops",rows,flush=True)
        return
    if result != ["passed"]:
        safe = {"start-pixel", "last-pixel", "incomplete-video", "too-short", "editor-error",
                "action-failed", "playback", "no-encoder"}
        raise RuntimeError("Editor check failed at "+(result[0] if result and result[0] in safe else "bridge"))
    print("Native editor rendered 15s. Verified opening pixels, changed pixels after 13s and playback to end.", flush=True)


if __name__ == "__main__":
    filename=Path.cwd()/"Editor-source.mp4"
    review = sys.argv[3:] in (["review"],["carousel"])
    if not review:
        source(sys.argv[2], filename)
    check(sys.argv[1], filename, review)
