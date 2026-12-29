import AppKit
import WebKit

// The actual macOS view, in an ephemeral data store. Only the backend test
// responses are supplied locally. Never use a project, network or account.
let base = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
let out = URL(fileURLWithPath: CommandLine.arguments[1])
let sample = URL(fileURLWithPath: CommandLine.arguments[2])
func web(_ file: String) throws -> String {
    try String(contentsOf: base.appendingPathComponent("web").appendingPathComponent(file), encoding:.utf8)
}
let page = try web("make.html")
let film = try Data(contentsOf: sample).base64EncodedString()
let core = try web("make.js")
let script = try String(contentsOf: out.appendingPathComponent("native-make.js"), encoding:.utf8)
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let context = WKWebViewConfiguration()
context.websiteDataStore = .nonPersistent()
context.mediaTypesRequiringUserActionForPlayback = []
let buffer = NSRect(x:0, y:0, width:1040, height:890)
let window = NSWindow(contentRect: buffer,styleMask:[.borderless], backing:.buffered,defer:false)
let webview = WKWebView(frame:buffer,configuration:context)
window.contentView = webview
let mode = CommandLine.arguments[3]
func bringToFront() {
    window.center()
    window.makeKeyAndOrderFront(nil)
    window.orderFrontRegardless()
    app.activate(ignoringOtherApps:true)
}
if mode=="hidden" {
    window.setFrameOrigin(NSPoint(x:-5000,y:0))
    window.orderBack(nil)
} else {
    bringToFront()
}

let content = try page.replacingOccurrences(of:"<link rel=\"stylesheet\" href=\"/static/studio-design.css\">",with:"<style>"+web("studio-design.css")+"</style>")
    .replacingOccurrences(of:"<link rel=\"stylesheet\" href=\"/static/make.css\">",with:"<style>"+web("make.css")+"</style>")
    .replacingOccurrences(of:"<script defer src=\"/static/make.js\"></script>",with:"")
    .replacingOccurrences(of:"/static/mark.svg",with:"data:image/svg+xml;base64,"+Data(web("mark.svg").utf8).base64EncodedString())
    .replacingOccurrences(of:"</body>",with:"<script>let testMode='\(mode)'; const testFilm='data:video/mp4;base64,"+film+"';\n"+script+"\n</script><script>"+core+"\n</script></body>")

class Check : NSObject, WKScriptMessageHandler {
    func userContentController(_ userContentController:WKUserContentController,didReceive message: WKScriptMessage) {
        guard let value = message.body as? String else { exit(1) }
        if value == "PASS" { print("PASS native WebKit Make in light and dark, compact and wide. Ordered slide selection, preview boundaries, folder, version, focus and stale save."); exit(0) }
        if value.hasPrefix("FAIL") { fputs(value+"\n",stderr);exit(2) }
        print(value)
        if value=="moving" && mode=="restore" {
            window.orderOut(nil)
            DispatchQueue.main.asyncAfter(deadline:.now()+0.45) {bringToFront()}
        }

        if value == "compact" {
            window.setContentSize(NSSize(width:375,height:740))
            window.appearance = NSAppearance(named:.darkAqua)
            webview.appearance = NSAppearance(named:.darkAqua)
            webview.evaluateJavaScript("continueCheck()", completionHandler:nil)
        }
        if value.hasPrefix("snap:") {
            let key = String(value.dropFirst(5))
            let opts = WKSnapshotConfiguration()
            opts.afterScreenUpdates = true
            opts.snapshotWidth = NSNumber(value:Int(webview.bounds.width))
            webview.takeSnapshot(with:opts) { image,error in
                guard let picture = image?.tiffRepresentation, let png = NSBitmapImageRep(data:picture)?.representation(using:.png,properties:[:]) else { fputs("snapshot failed\n",stderr);exit(3) }
                do { guard png.count > 5000 else {exit(6)}; print("Rendered", key, Int(image!.size.width), Int(image!.size.height), png.count, "bytes"); try png.write(to:out.appendingPathComponent("make-"+key+".png"),options:.atomic) } catch { exit(4) }
                webview.evaluateJavaScript("continueCheck()", completionHandler:nil)
            }
        }
    }
}
let target = Check()
context.userContentController.add(target,name:"qa")
window.appearance=NSAppearance(named:.aqua)
webview.appearance=NSAppearance(named:.aqua)
webview.loadHTMLString(content,baseURL:nil)
DispatchQueue.main.asyncAfter(deadline:.now()+38) {fputs("Test did not finish within 38 seconds\n",stderr);exit(5)}
app.run()
