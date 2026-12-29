import AppKit
import WebKit

// Receive only the temporary test app's local address and the bundled check.
struct Request: Decodable {
    let url: URL
    let script: String
    static func input() -> Request {
        guard let r = try? JSONDecoder().decode(Request.self, from: FileHandle.standardInput.readDataToEndOfFile()),
              r.url.scheme == "http", r.url.host == "127.0.0.1",
              r.url.port != nil, r.url.absoluteString.hasPrefix("http://127.0.0.1:"),
              ["/make", "/static/subject-editor.html"].contains(r.url.path) else { fail("input") }
        return r
    }
    func matches(_ other: URL?) -> Bool {
        guard let other = other else { return false }
        return other.scheme == url.scheme && other.host == url.host &&
            other.port == url.port && (other.path == url.path || (script.contains("_sbLibraryCheck") && ["/", "/make", "/cut-room"].contains(other.path)))
    }
}
func fail(_ message: String) -> Never {
    fputs("Native editor check failed at " + message + "\n", stderr)
    exit(1)
}

@MainActor
final class Check: NSObject, WKNavigationDelegate, WKScriptMessageHandler {
    let request: Request
    let window: NSWindow
    var started = false
    init(_ request: Request, _ window: NSWindow) {
        self.request = request
        self.window = window
        super.init()
    }
    func show() {
        window.center()
        window.makeKeyAndOrderFront(nil)
        window.orderFrontRegardless()
        NSApplication.shared.activate(ignoringOtherApps: true)
    }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { fail("connect") }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { fail("load") }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { fail("renderer") }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard (!started || request.script.contains("_sbLibraryCheck")), request.matches(webView.url) else { fail("page") }
        started = true
        show()
        let body = request.script.replacingOccurrences(of: "window.pywebview.api.result(", with: "window.webkit.messageHandlers.verdict.postMessage(")
        guard request.script != body else { fail("callback") }
        webView.evaluateJavaScript(body + "\n;void 0;") { _, error in
            if error != nil { fail("script") }
        }
    }
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        if message.name == "capture" {
            guard let view = message.webView, request.script.contains("captureScreen"),
                  message.frameInfo.isMainFrame, request.matches(view.url), started,
                  let name = message.body as? String, ["01-subjects","02-selection","03-player"].contains(name),
                  view.url?.path == (name == "03-player" ? "/cut-room" : "/"),
                  let scratch = ProcessInfo.processInfo.environment["RUNNER_TEMP"] else { fail("capture context") }
            let destination = URL(fileURLWithPath: scratch).appendingPathComponent(name + ".png")
            view.takeSnapshot(with: nil) { image,error in
                guard let d = image?.tiffRepresentation, error == nil,
                      let graphic = NSBitmapImageRep(data:d),
                      let png = graphic.representation(using: .png, properties: [:]) else { fail("capture unavailable") }
                do {
                    try png.write(to:destination,options:.withoutOverwriting)
                    view.evaluateJavaScript("window.sbCaptureComplete = true",completionHandler:nil)
                } catch { fail("saving capture") }
            }
            return
        }
        guard message.frameInfo.isMainFrame, started, request.matches(message.webView?.url), message.name == "verdict",
              let outcome = try? JSONSerialization.data(withJSONObject: [message.body]) else { fail("verdict") }
        FileHandle.standardOutput.write(outcome)
        exit(0)
    }
}

@main
struct VisibleEditor {
    @MainActor static func main() {
        let input = Request.input()
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        let rect = NSRect(x: 0, y: 0, width: 1040, height: 890)
        let window = NSWindow(contentRect: rect, styleMask: [.titled, .closable], backing: .buffered, defer: false)
        let receiver = Check(input, window)
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.mediaTypesRequiringUserActionForPlayback = []
        config.userContentController.add(receiver, name: "capture")
        config.userContentController.add(receiver, name: "verdict")
        let page = WKWebView(frame: rect, configuration: config)
        page.navigationDelegate = receiver
        window.contentView = page
        receiver.show()
        page.load(URLRequest(url: input.url))
        DispatchQueue.main.asyncAfter(deadline: .now() + (input.script.contains("_sbLibraryCheck") ? 700 : 157)) { fail(receiver.started ? "response" : "navigation") }
        app.run()
    }
}
