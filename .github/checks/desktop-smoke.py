"""Test the public, offline browser edition in macOS WebKit. Does not test a new DMG."""
import hashlib
import json
import platform
import runpy
import sys
from pathlib import Path


assert __debug__ and sys.platform=="darwin" and platform.machine()=="arm64"
public=Path.cwd()/"Web"/"Silver-Bullet.html"
digest=hashlib.sha256(public.read_bytes()).hexdigest()
assert digest=="69867ca59b45f57b2e85c0d4cb5420cd638b26295317cdef89067891ebadde6a"
print("Public editor SHA-256",digest,"macOS",platform.mac_ver()[0],platform.machine(),flush=True)
test=Path(__file__).with_name("desktop-editor.py")
assert hashlib.sha256(test.read_bytes()).hexdigest()=="82b73af20d7e141b6206cdc6b563c52dde92ee0ad3d531602f9c4528c2c65266"
kit=runpy.run_path(str(test))
packet=kit["packet"](Path(sys.argv[1]))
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
# Use native WebKit messages, avoiding a general-purpose app-to-Python RPC channel.
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import subprocess
script=script.replace("window.pywebview.api.result(result);",
                      "window.webkit.messageHandlers.review.postMessage(JSON.stringify(result));")
assert "pywebview" not in script and script.count("window.webkit.messageHandlers.review")==1
assert 'get(".br-play").click()' in script and 'order.join(",") === "Reference,A,B"' in script
Path("check.js").write_text("void "+script.strip(),encoding="utf8")
Path("Check.swift").write_text(r"""
import AppKit
import WebKit

let app = NSApplication.shared
app.setActivationPolicy(.regular)
let config = WKWebViewConfiguration()
config.websiteDataStore = .nonPersistent()
config.mediaTypesRequiringUserActionForPlayback = []
let rect = NSRect(x: 0, y: 0, width: 700, height: 740)
let window = NSWindow(contentRect: rect, styleMask: [.titled], backing: .buffered, defer: false)
let web = WKWebView(frame: rect, configuration: config)
let source = try String(contentsOfFile: "check.js", encoding: .utf8)
let url = URL(string: CommandLine.arguments[1])!
func log(_ value: String) {
    FileHandle.standardError.write(Data((value+"\n").utf8))
}
class Check: NSObject, WKNavigationDelegate, WKScriptMessageHandler {
    func webView(_ view: WKWebView, didFinish navigation: WKNavigation!) {
        guard view.url == url else { log("WK failure: navigation"); exit(2) }
        log("WK stage: loaded")
        view.evaluateJavaScript(source) { _, error in
            if let problem = error as NSError? {
                log("WK failure: JS error code "+String(problem.code)+" line "+String(describing:problem.userInfo["WKJavaScriptExceptionLineNumber"] ?? "unknown"))
                exit(3)
            }
            log("WK stage: script accepted")
        }
    }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        log("WK failure: process exited")
        exit(4)
    }
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, message.name == "review",
              let value=message.body as? String, value.utf8.count<2048 else { exit(5) }
        do {
            try Data(value.utf8).write(to: URL(fileURLWithPath:"answer.json"),options:.withoutOverwriting)
            exit(0)
        } catch { exit(6) }
    }
}
let target = Check()
web.navigationDelegate = target
web.configuration.userContentController.add(target, name:"review")
window.contentView=web
window.center()
window.makeKeyAndOrderFront(nil)
app.activate(ignoringOtherApps:true)
web.load(URLRequest(url:url))
DispatchQueue.main.asyncAfter(deadline:.now()+55) { log("WK failure: timeout"); exit(7) }
app.run()
""",encoding="utf8")
subprocess.run(["/usr/bin/xcrun","swiftc","-swift-version","5","Check.swift","-o","native"],check=True,timeout=130)
class Asset(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path!="/Silver-Bullet.html":
            self.send_error(404)
            return
        data=public.read_bytes()
        assert hashlib.sha256(data).hexdigest()==digest
        self.send_response(200)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def log_message(self,*args):
        pass
with ThreadingHTTPServer(("127.0.0.1",0), Asset) as httpd:
    thread=Thread(target=httpd.serve_forever,daemon=True)
    thread.start()
    try:
        subprocess.run(["./native","http://127.0.0.1:%d/Silver-Bullet.html"%httpd.server_port],
                       check=True,timeout=75)
    finally:
        httpd.shutdown()
        thread.join(5)
answers=[json.loads(Path("answer.json").read_text())]
if len(answers)!=1 or not isinstance(answers[0],dict):
    stages=["make","review-entry","open-packet","normal-speed","review-gate"]
    raise RuntimeError("Browser check stopped at "+(answers[0] if answers and answers[0] in stages else "bridge"))
answer=answers[0]
assert answer["result"]=="passed" and answer["engine"].startswith("AppleWebKit/")
rows=answer["quality"]
assert len(rows)==3 and all(len(r)==6 and r[0]==1 and r[2]==1 and 1.9<=r[3]<=2.1 for r in rows)
print("Offline browser, Reference, A, B. Rate, time, ranges, coverage, total, drops",answer["engine"],rows,flush=True)
print("Verified normal playback, ranking gate, no vote and return to edit. Browser only.",flush=True)
