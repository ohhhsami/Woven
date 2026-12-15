import AppKit
import WebKit

/// An NSWindow hosting a WKWebView pointed at the local editor (or a child
/// page). Routing policy:
///   - localhost / 127.0.0.1 / blob: / about: -> stays in-app (new child
///     window for window.open/target=_blank)
///   - everything else (github.com, brew.sh, provider docs, trycloudflare
///     share links) -> the user's default browser
/// Downloads (<a download>, blob exports, non-renderable responses) land in
/// ~/Downloads via WKDownloadDelegate.
final class WebWindowController: NSWindowController, WKUIDelegate, WKNavigationDelegate, WKDownloadDelegate, NSWindowDelegate {

    /// Retains open windows (isReleasedWhenClosed = false + this registry).
    private(set) static var registry = Set<WebWindowController>()
    static var openWindowCount: Int { registry.count }
    private(set) static weak var main: WebWindowController?
    static var useLocalRendering = false

    /// Called whenever a window opens or closes, so the app can flip its
    /// activation policy between .regular and .accessory.
    static var onWindowCountChange: (() -> Void)?

    private var webView: WKWebView!
    private let isMain: Bool
    /// True while the last main-frame load failed (daemon down); openMain
    /// uses it to reload instead of focusing a dead page.
    private var provisionalFailed = false

    // MARK: - Shared configuration
    // (No WKProcessPool wrangling: since macOS 12 all WKWebViews share one
    // web-content process pool automatically.)

    static func makeConfiguration() -> WKWebViewConfiguration {
        let cfg = WKWebViewConfiguration()
        cfg.websiteDataStore = .default() // persistent: editor localStorage survives relaunch
        cfg.preferences.setValue(true, forKey: "developerExtrasEnabled") // right-click > Inspect Element
        // Append "Woven/1" to the UA so the editor can tell it is running
        // inside the app shell (isWovenDesktopShell in app.js) and swap
        // terminal-flavored instructions for menu-bar ones. Child windows
        // inherit this via the opener-derived configuration.
        cfg.applicationNameForUserAgent = "Woven/1"
        if useLocalRendering || CommandLine.arguments.contains("--local-rendering-probe") {
            configureLocalRendering(cfg.preferences)
        }
        return cfg
    }

    // WebKit can finish navigation and run JS while its GPU process is still
    // waiting for CoreAudio. Move both drawing and media off that process.
    // These switches are WebKit SPI, so discover support at runtime.
    private static func configureLocalRendering(_ preferences: WKPreferences) {
        let features = NSSelectorFromString("_features")
        let setter = NSSelectorFromString("_setEnabled:forFeature:")
        guard WKPreferences.responds(to: features), preferences.responds(to: setter),
              let items = WKPreferences.perform(features)?.takeUnretainedValue() as? [NSObject] else {
            NSLog("[woven] WebKit local rendering unavailable")
            return
        }
        let keys: Set<String> = [
            "UseGPUProcessForDOMRenderingEnabled", "UseGPUProcessForCanvasRenderingEnabled",
            "UseGPUProcessForWebGLEnabled", "UseGPUProcessForMediaEnabled"
        ]
        typealias SetFeature = @convention(c) (AnyObject, Selector, Bool, AnyObject) -> Void
        let setFeature = unsafeBitCast(preferences.method(for: setter), to: SetFeature.self)
        for item in items where item.responds(to: NSSelectorFromString("key")) {
            guard let key = item.value(forKey: "key") as? String, keys.contains(key) else { continue }
            setFeature(preferences, setter, false, item)
            NSLog("[woven] local rendering: disabled \(key)")
        }
    }

    // MARK: - Creation

    static func openMain(url: URL) {
        NSLog("[woven] openMain: \(url)")
        if let existing = main {
            // Recover a dead page: after a daemon crash + restart the window
            // is showing a connection error; reload instead of just focusing.
            if existing.provisionalFailed || existing.webView.url == nil {
                existing.provisionalFailed = false
                existing.webView.load(URLRequest(url: url))
            }
            existing.showWindow(nil)
            existing.window?.makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps: true)
            return
        }
        let wc = WebWindowController(configuration: makeConfiguration(), isMain: true)
        main = wc
        wc.webView.load(URLRequest(url: url))
        wc.present()
    }

    /// Child window creation for createWebViewWith: MUST use the exact
    /// configuration WebKit hands us (blob: URLs are scoped to the opener's
    /// process; WebKit also asserts on a mismatched configuration).
    private static func openChild(configuration: WKWebViewConfiguration) -> WKWebView {
        let wc = WebWindowController(configuration: configuration, isMain: false)
        wc.present()
        return wc.webView
    }

    private init(configuration: WKWebViewConfiguration, isMain: Bool) {
        self.isMain = isMain
        let rect = NSRect(x: 0, y: 0, width: isMain ? 1360 : 1100, height: isMain ? 860 : 760)
        let window = NSWindow(contentRect: rect,
                              styleMask: [.titled, .closable, .miniaturizable, .resizable],
                              backing: .buffered, defer: false)
        window.title = "Woven"
        window.minSize = NSSize(width: 900, height: 600)
        window.isReleasedWhenClosed = false
        window.center()
        super.init(window: window)
        window.delegate = self

        installWebView(in: window, configuration: configuration)
        if isMain {
            window.setFrameAutosaveName("WovenEditor")
            if Self.useLocalRendering { showRecoveryBanner(in: window) }
        }
        Self.registry.insert(self)
        Self.onWindowCountChange?()
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) { fatalError("not used") }

    private func present() {
        showWindow(nil)
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    private func installWebView(in window: NSWindow, configuration: WKWebViewConfiguration) {
        let view = WKWebView(frame: NSRect(origin: .zero, size: window.contentLayoutRect.size),
                             configuration: configuration)
        view.uiDelegate = self
        view.navigationDelegate = self
        view.allowsMagnification = true
        window.contentView = view
        webView = view
    }

    // Keep the banner outside the page so it cannot cover the editor toolbar.
    private func showRecoveryBanner(in window: NSWindow) {
        let banner = NSTitlebarAccessoryViewController()
        banner.layoutAttribute = .bottom
        let row = NSView(frame: NSRect(x: 0, y: 0, width: window.frame.width, height: 34))
        banner.view = row
        let icon = NSImageView(image: NSImage(systemSymbolName: "speaker.slash.fill",
                                              accessibilityDescription: nil) ?? NSImage())
        icon.contentTintColor = .systemOrange
        let title = NSTextField(labelWithString: "Recovery mode")
        title.font = .systemFont(ofSize: 12, weight: .semibold)
        title.textColor = .labelColor
        let detail = NSTextField(labelWithString: "Video previews may be paused. Restart when audio is working again.")
        detail.font = .systemFont(ofSize: 12)
        detail.textColor = .labelColor
        let restart = NSButton(title: "Restart editor", target: self, action: #selector(restartEditor(_:)))
        restart.controlSize = .small
        restart.toolTip = "Check audio first. If it responds, reload this editor window and keep the server running."
        let stack = NSStackView(views: [icon, title, detail, restart])
        stack.orientation = .horizontal
        stack.alignment = .centerY
        stack.spacing = 8
        stack.translatesAutoresizingMaskIntoConstraints = false
        row.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.centerXAnchor.constraint(equalTo: row.centerXAnchor),
            stack.centerYAnchor.constraint(equalTo: row.centerYAnchor)
        ])
        recoveryBanner = banner
        recoveryMessage = detail
        window.addTitlebarAccessoryViewController(banner)
    }

    private weak var recoveryBanner: NSTitlebarAccessoryViewController?
    private weak var recoveryMessage: NSTextField?

    @objc private func restartEditor(_ button: NSButton) {
        guard button.isEnabled, Self.main === self else { return }
        button.isEnabled = false
        recoveryMessage?.stringValue = "Checking audio..."
        DispatchQueue.global(qos: .userInitiated).async {
            let responsive = EnvProbe.audioDeviceResponds()
            DispatchQueue.main.async { [weak self] in
                guard let self, Self.main === self, let window = self.window else { return }
                guard responsive else {
                    self.recoveryMessage?.stringValue = "Audio is still slow to respond. Try again later."
                    button.isEnabled = true
                    return
                }
                // WebKit copies its rendering settings at creation. A page reload
                // alone would keep the fallback. Leave the daemon and child windows alone.
                let url = self.webView.url ?? WovenPaths.editorURL
                self.webView.navigationDelegate = nil
                self.webView.stopLoading()
                Self.useLocalRendering = false
                self.recoveryBanner?.removeFromParent()
                self.installWebView(in: window, configuration: Self.makeConfiguration())
                self.webView.load(URLRequest(url: url))
                window.makeFirstResponder(self.webView)
            }
        }
    }

    // MARK: - Internal/external routing

    /// URLs that belong inside the app window(s).
    static func isInternal(_ url: URL) -> Bool {
        switch url.scheme?.lowercased() {
        case "blob", "about", "data": return true
        default: break
        }
        switch url.host?.lowercased() {
        case "localhost", "127.0.0.1", "::1", "[::1]": return true
        default: return false
        }
    }

    // MARK: - WKUIDelegate

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for navigationAction: WKNavigationAction,
                 windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = navigationAction.request.url, !url.absoluteString.isEmpty,
           url.absoluteString != "about:blank", !Self.isInternal(url) {
            NSWorkspace.shared.open(url)
            return nil
        }
        // Internal (or blank window.open the page will drive via JS):
        // in-app child window. WebKit loads the request into the returned view.
        return Self.openChild(configuration: configuration)
    }

    func webViewDidClose(_ webView: WKWebView) {
        window?.close()
    }

    // File chooser: like alert/confirm, WKWebView renders NOTHING for
    // <input type="file"> unless the host supplies the panel - attachments
    // (chat, DS node references, uploads) silently no-op without this.
    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.resolvesAliases = true
        if let window = self.window {
            panel.beginSheetModal(for: window) { resp in
                completionHandler(resp == .OK ? panel.urls : nil)
            }
        } else {
            completionHandler(panel.runModal() == .OK ? panel.urls : nil)
        }
    }

    // JS dialogs: WKWebView renders NOTHING for alert/confirm/prompt by
    // default and the editor uses them (uiAlert wrappers still funnel here
    // in fallback paths).
    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        let a = NSAlert()
        a.messageText = "Woven"
        a.informativeText = message
        a.runModal()
        completionHandler()
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let a = NSAlert()
        a.messageText = "Woven"
        a.informativeText = message
        a.addButton(withTitle: "OK")
        a.addButton(withTitle: "Cancel")
        completionHandler(a.runModal() == .alertFirstButtonReturn)
    }

    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String,
                 defaultText: String?, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping (String?) -> Void) {
        let a = NSAlert()
        a.messageText = "Woven"
        a.informativeText = prompt
        a.addButton(withTitle: "OK")
        a.addButton(withTitle: "Cancel")
        let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 260, height: 24))
        field.stringValue = defaultText ?? ""
        a.accessoryView = field
        completionHandler(a.runModal() == .alertFirstButtonReturn ? field.stringValue : nil)
    }

    // MARK: - WKNavigationDelegate

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if navigationAction.shouldPerformDownload {
            decisionHandler(.download)
            return
        }
        // Only hijack explicit main-frame link clicks to external hosts.
        // Subresources and iframe content (Google Fonts, CDNs inside
        // generated prototypes) must load normally.
        if let url = navigationAction.request.url,
           navigationAction.navigationType == .linkActivated,
           navigationAction.targetFrame?.isMainFrame ?? false,
           !Self.isInternal(url) {
            NSWorkspace.shared.open(url)
            decisionHandler(.cancel)
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(navigationResponse.canShowMIMEType ? .allow : .download)
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        download.delegate = self
    }

    // MARK: - WKDownloadDelegate

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                  suggestedFilename: String,
                  completionHandler: @escaping (URL?) -> Void) {
        let downloads = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask).first
            ?? URL(fileURLWithPath: NSHomeDirectory() + "/Downloads")
        let name = suggestedFilename.isEmpty ? "download" : suggestedFilename
        var dest = downloads.appendingPathComponent(name)
        let base = (name as NSString).deletingPathExtension
        let ext = (name as NSString).pathExtension
        var n = 2
        while FileManager.default.fileExists(atPath: dest.path) {
            let numbered = ext.isEmpty ? "\(base) (\(n))" : "\(base) (\(n)).\(ext)"
            dest = downloads.appendingPathComponent(numbered)
            n += 1
        }
        lastDownloadDestination = dest
        completionHandler(dest)
    }

    private var lastDownloadDestination: URL?

    func downloadDidFinish(_ download: WKDownload) {
        if let dest = lastDownloadDestination {
            NSWorkspace.shared.activateFileViewerSelecting([dest])
        }
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        let a = NSAlert()
        a.messageText = "Download failed"
        a.informativeText = error.localizedDescription
        a.runModal()
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        NSLog("[woven] provisional navigation failed: \(error)")
        provisionalFailed = true
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        NSLog("[woven] navigation failed: \(error)")
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        NSLog("[woven] navigation finished: \(webView.url?.absoluteString ?? "?")")
        provisionalFailed = false
    }

    // MARK: - NSWindowDelegate

    func windowWillClose(_ notification: Notification) {
        webView.stopLoading()
        Self.registry.remove(self)
        if Self.main === self { Self.main = nil }
        Self.onWindowCountChange?()
    }
}
