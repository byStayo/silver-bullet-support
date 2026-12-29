"""Test the public, offline browser edition in macOS WebKit. Does not test a new DMG."""
import hashlib
import json
import os
import platform
import runpy
import sys
from pathlib import Path
from threading import Event

import webview

assert __debug__ and sys.platform=="darwin" and platform.machine()=="arm64"
public=Path.cwd()/"Web"/"Silver-Bullet.html"
digest=hashlib.sha256(public.read_bytes()).hexdigest()
assert digest=="69867ca59b45f57b2e85c0d4cb5420cd638b26295317cdef89067891ebadde6a"
print("Public editor SHA-256",digest,"macOS",platform.mac_ver()[0],platform.machine(),flush=True)
test=Path(__file__).with_name("desktop-editor.py")
assert hashlib.sha256(test.read_bytes()).hexdigest()=="82b73af20d7e141b6206cdc6b563c52dde92ee0ad3d531602f9c4528c2c65266"
kit=runpy.run_path(str(test))
packet=kit["packet"](Path(sys.argv[1])/"Contents/Resources/bin/ffmpeg")
review=kit["REVIEW"]
# Replace only the entry UI. Keep the identical generated films and playback gate.
begin=review.index('        await wait(() => get("#match-open")')
end=review.index("        const file =",begin)
entry=r"""
        stage = "review-entry";
        const front = () => Array.from(document.querySelectorAll(".review-open"))
            .find(button => button.getClientRects().length);
        await wait(() => front() && front().textContent==="Open blind review");
        require(navigator.userAgent.includes("AppleWebKit") && window.isSecureContext);
        const input = get('#maker input[accept=".html,text/html"]');
        let clicked = false;
        input.addEventListener("click", e => { clicked = true; e.preventDefault(); }, {once:true});
        front().click();
        require(clicked);
"""
tail=review[end:].replace('finish({result:"passed",quality});','''
        const title=document.title;
        require(title==="Blind review" && get("#review-editor").open);
        get(".review-bar button").click();
        require(!get("#review-editor") && front() && film.paused && !film.hasAttribute("src"));
        finish({result:"passed",quality,engine:navigator.userAgent.match(/AppleWebKit\\/[0-9.]+/)[0]});
''')
script=(review[:begin]+entry+tail).replace('"REVIEW_PACKET"',json.dumps(packet))
finished=Event()
answers=[]
class Result:
    def result(self,state):
        answers.append(state)
        finished.set()

def checked():
    window.run_js(script)

def finish():
    finished.wait(90)
    window.destroy()

webview.settings["ALLOW_FILE_URLS"]=False
window=webview.create_window("Browser release playback", str(public), js_api=Result(), width=700,height=740)
window.events.loaded+=checked
webview.start(finish,gui="cocoa",private_mode=True,http_server=True)
if len(answers)!=1 or not isinstance(answers[0],dict):
    stages=["make","review-entry","open-packet","normal-speed","review-gate"]
    raise RuntimeError("Browser check stopped at "+(answers[0] if answers and answers[0] in stages else "bridge"))
answer=answers[0]
assert answer["result"]=="passed" and answer["engine"].startswith("AppleWebKit/")
rows=answer["quality"]
assert len(rows)==3 and all(len(r)==6 and r[0]==1 and r[2]==1 and 1.9<=r[3]<=2.1 for r in rows)
print("Offline browser, Reference, A, B. Rate, time, ranges, coverage, total, drops",answer["engine"],rows,flush=True)
print("Verified normal playback, ranking gate, no vote and return to edit. Browser only.",flush=True)
