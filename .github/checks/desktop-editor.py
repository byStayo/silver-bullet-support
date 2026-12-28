"""Exercise the app's shipped web engine and real editor on isolated synthetic video."""

import base64
import sys
from pathlib import Path
from threading import Event
from urllib.parse import urlsplit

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


def check(base, clip):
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
    script = TRIAL.replace("MOVIE_BASE64", base64.b64encode(clip.read_bytes()).decode("ascii"))

    class Verdict:
        def result(self, state):
            result.append(state)
            finished.set()

    def loaded():
        win.run_js(script)

    def finish():
        finished.wait(145)
        win.destroy()

    webview.settings["ALLOW_FILE_URLS"] = False
    webview.settings["ALLOW_DOWNLOADS"] = True
    win = webview.create_window(
        "Silver Bullet editor check", base+"/static/subject-editor.html",
        js_api=Verdict(), width=700, height=740,
    )
    win.events.loaded += loaded
    webview.start(finish, private_mode=True)
    if result != ["passed"]:
        safe = {"start-pixel", "last-pixel", "incomplete-video", "too-short", "editor-error",
                "action-failed", "playback", "no-encoder"}
        raise RuntimeError("Editor check failed at "+(result[0] if result and result[0] in safe else "bridge"))
    print("Native editor rendered 15s. Verified opening pixels, changed pixels after 13s and playback to end.", flush=True)


if __name__ == "__main__":
    filename=Path.cwd()/"Editor-source.mp4"
    source(sys.argv[2], filename)
    check(sys.argv[1], filename)
