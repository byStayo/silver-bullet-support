import AppKit
import WebKit

// For the synthetic desktop check only. Load the running app's own pages,
// with a fresh website data store. The test input is passed over stdin.
struct Request: Decodable {
    let url: URL
    let script: String
}
func fail(_ message: String) -> Never {
    fputs("Native editor check failed at " + message + "\n", stderr)
    exit(1)
}
guard let check = try? JSONDecoder().decode(Request.self, from: FileHandle.standardInput.readDataToEndOfFile()),
      check.url.scheme == "http", check.url.host == "127.0.0.1",
      check.url.port != nil, check.url.absoluteString.hasPrefix("http://127.0.0.1:"),
      ["/make", "/static/subject-editor.html"].contains(check.url.path) else { fail("input") }

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let rect = NSRect(x: 0, y: 0, width: 1040, height: 890)
let window = NSWindow(contentRect: rect, styleMask: [.titled, .closable], backing: .buffered, defer: false)
let config = WKWebViewConfiguration()
config.websiteDataStore = .nonPersistent()
config.mediaTypesRequiringUserActionForPlayback = []
let page = WKWebView(frame: rect, configuration: config)
@MainActor func bringForward() {
    window.center()
    window.makeKeyAndOrderFront(nil)
    window.orderFrontRegardless()
    app.activate(ignoringOtherApps: true)
}
func localPage(_ url: URL?) -> Bool {
    guard let url = url else { return false }
    return url.scheme == check.url.scheme && url.host == check.url.host &&
        url.port == check.url.port && url.path == check.url.path
}
@MainActor final class Check: NSObject, WKNavigationDelegate, WKScriptMessageHandler {
    var started = false
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { fail("connect") }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { fail("load") }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { fail("renderer") }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard !started, localPage(webView.url) else { fail("page") }
        started = true
        bringForward()
        let body = check.script.replacingOccurrences(of: "window.pywebview.api.result(", with: "window.webkit.messageHandlers.verdict.postMessage(")
        guard check.script != body else { fail("callback") }
        webView.evaluateJavaScript(body + "\n;void 0;") { _, error in
            if error != nil { fail("script") }
        }
    }
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, started, localPage(message.webView?.url), message.name == "verdict",
              let outcome = try? JSONSerialization.data(withJSONObject: [message.body]) else { fail("verdict") }
        FileHandle.standardOutput.write(outcome)
        exit(0)
    }
}
let receiver = Check()
page.configuration.userContentController.add(receiver, name: "verdict")
page.navigationDelegate = receiver
window.contentView = page
bringForward()
page.load(URLRequest(url: check.url))
DispatchQueue.main.asyncAfter(deadline: .now() + 157) { fail(receiver.started ? "response" : "navigation") }
app.run()
