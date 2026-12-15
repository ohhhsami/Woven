import AppKit

final class AppDelegate: NSObject, NSApplicationDelegate {

    private var statusMenu: StatusMenuController!
    private var installManager: InstallManager!
    private var daemonManager: DaemonManager?
    /// The setup checklist. Created hidden at every launch and shown when the
    /// setup has never completed, or when a launch finds something to install.
    private var setupWindow: SetupWindowController?
    /// Separate window for manual "Check for Updates" downloads.
    private var updateWindow: SetupWindowController?
    private var pythonPath: String?
    /// True once this launch's checklist reached 100%.
    private var setupFinished = false
    /// First run (or an unfinished setup): the editor opens at 100%, not
    /// as soon as the daemon answers.
    private var gateEditor = false
    /// `--check-prereqs`: run only the prerequisite rows, then quit. Starts
    /// no daemon and installs no Woven files (safe to run beside a daemon).
    private var checkOnly = false
    private var creepTimer: Timer?
    private let renderingCheck = DispatchGroup()

    // Overall progress bands (percent).
    private let prereqBand = 0.0...40.0
    private let filesBand = 40.0...60.0
    private let daemonBand = 60.0...65.0
    private let servicesBand = 65.0...100.0

    // MARK: - Launch

    func applicationDidFinishLaunching(_ notification: Notification) {
        buildMainMenu()
        statusMenu = StatusMenuController(actions: menuActions())
        WebWindowController.onWindowCountChange = { [weak self] in
            self?.updateActivationPolicy()
        }
        installManager = InstallManager()
        checkOnly = CommandLine.arguments.contains("--check-prereqs")
        if !checkOnly {
            renderingCheck.enter()
            DispatchQueue.global(qos: .userInitiated).async {
                let responsive = EnvProbe.audioDeviceResponds()
                DispatchQueue.main.async {
                    WebWindowController.useLocalRendering = !responsive
                    self.renderingCheck.leave()
                }
            }
        }
        setupWindow = SetupWindowController()
        gateEditor = checkOnly || !installManager.setupComplete || !installManager.isInstalled
        if gateEditor { showSetup() }
        runPrereqs()
    }

    // MARK: - Setup checklist

    private func showSetup() {
        guard let s = setupWindow, !s.isPresented else { return }
        s.present()
        updateActivationPolicy()
    }

    private func progress(_ percent: Double, _ text: String) {
        setupWindow?.setProgress(percent, text: text)
    }

    /// Move the bar slowly through a band while waiting on work that reports
    /// no progress of its own (unpacking, a daemon boot, a pip install).
    private func startCreep(_ band: ClosedRange<Double>, _ text: String) {
        stopCreep()
        let start = Date()
        progress(band.lowerBound, text)
        creepTimer = Timer.scheduledTimer(withTimeInterval: 0.25, repeats: true) { [weak self] _ in
            let t = Date().timeIntervalSince(start)
            self?.progress(band.lowerBound + (band.upperBound - band.lowerBound) * t / (t + 25), text)
        }
    }

    private func stopCreep() {
        creepTimer?.invalidate()
        creepTimer = nil
    }

    private func quit() { NSApp.terminate(nil) }

    // 1. Command Line Tools, Python, Node.js (editor/prereqs.sh).
    private func runPrereqs() {
        for id in ["clt", "python", "node"] { setupWindow?.setRow(id, .pending) }
        progress(prereqBand.lowerBound, "Checking what Woven needs...")
        PrereqRunner.run(onProgress: { [weak self] pct, text in
            guard let self = self else { return }
            let b = self.prereqBand
            self.progress(b.lowerBound + (b.upperBound - b.lowerBound) * Double(pct) / 100, text)
        }, onStep: { [weak self] id, state, detail in
            guard let self = self else { return }
            switch state {
            case "checking":
                self.setupWindow?.setRow(id, .working("Checking..."))
            case "installing", "waiting":
                self.showSetup()
                self.setupWindow?.setRow(id, .working(detail))
            case "ok":
                self.setupWindow?.setRow(id, .ok(detail))
            case "failed":
                self.showSetup()
                self.setupWindow?.setRow(id, .failed(detail))
            default:
                break
            }
        }, completion: { [weak self] result in
            guard let self = self else { return }
            switch result {
            case .success(let python):
                self.pythonPath = python
                if self.checkOnly {
                    self.finishCheckOnly()
                } else {
                    self.installFiles()
                }
            case .failure(let f):
                self.showSetup()
                self.setupWindow?.showProblem(f.message,
                                              primary: ("Retry", { [weak self] in self?.runPrereqs() }),
                                              secondary: ("Quit", { [weak self] in self?.quit() }))
            }
        })
    }

    private func finishCheckOnly() {
        for id in ["files", "daemon"] + DaemonManager.localPackages {
            setupWindow?.setRow(id, .skipped("Not checked by --check-prereqs"))
        }
        progress(100, "Prerequisites ready")
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { NSApp.terminate(nil) }
    }

    // 2. The Woven files: the tree bundled in the app, else a GitHub release.
    private func installFiles() {
        let im = installManager!
        if im.bundledTreeIsNewer, let bundled = InstallManager.bundledTree {
            showSetup()
            setupWindow?.setRow("files", .working("Installing Woven \(bundled.tag)..."))
            startCreep(filesBand, "Installing Woven \(bundled.tag)...")
            im.installBundled { [weak self] r in
                guard let self = self else { return }
                self.stopCreep()
                switch r {
                case .success(let tag):
                    self.setupWindow?.setRow("files", .ok("Woven \(tag)"))
                    self.progress(self.filesBand.upperBound, "Woven \(tag) installed")
                    self.startDaemon()
                    im.backgroundCheck { _ in }
                case .failure(let e):
                    self.filesFailed(e.localizedDescription) { [weak self] in self?.installFiles() }
                }
            }
        } else if !im.isInstalled {
            downloadFirstInstall()
        } else {
            setupWindow?.setRow("files", .ok("Woven \(im.state.installedTag ?? "installed")"))
            progress(filesBand.upperBound, "Woven files ready")
            startDaemon()
            // Silent: a newer release is swapped in for the next daemon restart.
            im.backgroundCheck { _ in }
        }
    }

    private func downloadFirstInstall() {
        showSetup()
        setupWindow?.setRow("files", .working("Checking the latest release..."))
        progress(filesBand.lowerBound, "Checking the latest Woven release...")
        installManager.resolveLatestRelease { [weak self] result in
            guard let self = self else { return }
            switch result {
            case .failure(let err):
                self.filesFailed(err.localizedDescription) { [weak self] in self?.downloadFirstInstall() }
            case .success(let release):
                self.installManager.install(release: release, progress: { [weak self] frac, text in
                    guard let self = self else { return }
                    let b = self.filesBand
                    if frac >= 0 { self.progress(b.lowerBound + (b.upperBound - b.lowerBound) * frac, text) }
                    self.setupWindow?.setRow("files", .working(text))
                }) { [weak self] r in
                    guard let self = self else { return }
                    switch r {
                    case .failure(let err):
                        self.filesFailed(err.localizedDescription) { [weak self] in self?.downloadFirstInstall() }
                    case .success:
                        self.setupWindow?.setRow("files", .ok("Woven \(release.tag)"))
                        self.progress(self.filesBand.upperBound, "Woven \(release.tag) installed")
                        self.startDaemon()
                    }
                }
            }
        }
    }

    private func filesFailed(_ message: String, retry: @escaping () -> Void) {
        showSetup()
        setupWindow?.setRow("files", .failed("Not installed"))
        setupWindow?.showProblem("Could not install the Woven files: \(message)",
                                 primary: ("Retry", retry),
                                 secondary: ("Quit", { [weak self] in self?.quit() }))
    }

    // 3. The daemon.
    private func startDaemon() {
        guard let python = pythonPath else { return }
        // A freshly started daemon always serves the `current` tree, which
        // already contains any downloaded update - the restart hint is stale.
        installManager.updateReadyTag = nil
        // The daemon silently falls back to single-project mode when
        // TH_WORKSPACE_DIR does not exist, so create it first.
        try? FileManager.default.createDirectory(atPath: WovenPaths.workspaceDir,
                                                 withIntermediateDirectories: true)
        setupWindow?.setRow("daemon", .working("Starting..."))
        startCreep(daemonBand, "Starting the Woven daemon...")
        let dm = DaemonManager(pythonPath: python)
        daemonManager = dm
        dm.onReady = { [weak self] in self?.daemonReady() }
        dm.onStateChange = { [weak self] in
            guard let self = self, case .failed(let msg) = self.daemonManager?.state else { return }
            if !self.setupFinished, self.setupWindow?.isPresented == true {
                self.stopCreep()
                self.setupWindow?.setRow("daemon", .failed("Did not start"))
                self.setupWindow?.showProblem(msg, primary: ("Retry", { [weak self] in
                    guard let self = self else { return }
                    self.setupWindow?.setRow("daemon", .working("Starting..."))
                    self.startCreep(self.daemonBand, "Starting the Woven daemon...")
                    self.daemonManager?.start()
                }), secondary: ("Quit", { [weak self] in self?.quit() }))
            } else {
                self.fatalAlert(title: "Woven daemon problem", message: msg, terminate: false)
            }
        }
        dm.start()
    }

    private func daemonReady() {
        guard let dm = daemonManager else { return }
        if setupFinished {
            // A later start (Restart Daemon, crash respawn): open the editor,
            // and re-check the local tools - an update swap may lack them.
            openEditorWindow()
            checkLocalServices()
            return
        }
        stopCreep()
        setupWindow?.setRow("daemon", .ok(dm.ownsDaemon
            ? "Running on port \(dm.port)"
            : "Using the daemon already on port \(dm.port)"))
        progress(daemonBand.upperBound, "Woven daemon running")
        if !gateEditor { openEditorWindow() }
        checkLocalServices()
    }

    // 4. The local tools (rembg, cloudflared, glslang, shader-verify),
    //    through the daemon's own installer endpoints.
    private func checkLocalServices() {
        guard let dm = daemonManager else { return }
        let pkgs = DaemonManager.localPackages
        guard dm.ownsDaemon else {
            for p in pkgs { setupWindow?.setRow(p, .skipped("Handled by the daemon you started")) }
            return finishSetup()
        }
        for p in pkgs { setupWindow?.setRow(p, .working("Checking...")) }
        let checkBand = servicesBand.lowerBound...(servicesBand.lowerBound + 5)
        if !setupFinished { startCreep(checkBand, "Checking local tools...") }
        dm.localServiceStatus { [weak self] status in
            guard let self = self else { return }
            self.stopCreep()
            var missing: [String] = []
            for p in pkgs {
                switch status[p] ?? nil {
                case .some(true): self.setupWindow?.setRow(p, .ok("Installed"))
                case .some(false):
                    missing.append(p)
                    self.setupWindow?.setRow(p, .pending)
                case .none: self.setupWindow?.setRow(p, .skipped("Could not check"))
                }
            }
            if missing.isEmpty { return self.finishSetup() }
            self.showSetup()
            self.setupFinished = false
            self.installServices(missing, index: 0, failed: [],
                                 band: checkBand.upperBound...self.servicesBand.upperBound)
        }
    }

    private func installServices(_ pkgs: [String], index: Int, failed: [String],
                                 band: ClosedRange<Double>) {
        guard index < pkgs.count else {
            if failed.isEmpty { return finishSetup() }
            let names = failed.map(rowTitle).joined(separator: ", ")
            progress(band.upperBound, "Some tools did not install")
            let one = failed.count == 1
            setupWindow?.showProblem("\(names) did not install. Woven works without \(one ? "it" : "them"); \(one ? "that feature stays" : "those features stay") off until \(one ? "it installs" : "they install") (the editor's setup card can retry too).",
                                     primary: ("Retry", { [weak self] in
                                         self?.installServices(failed, index: 0, failed: [], band: band)
                                     }),
                                     secondary: ("Continue", { [weak self] in self?.finishSetup() }))
            return
        }
        let pkg = pkgs[index]
        let span = (band.upperBound - band.lowerBound) / Double(pkgs.count)
        let lo = band.lowerBound + span * Double(index)
        setupWindow?.setRow(pkg, .working("Installing..."))
        startCreep(lo...(lo + span), "Installing \(rowTitle(pkg))...")
        daemonManager?.installLocalService(pkg) { [weak self] ok, msg in
            guard let self = self else { return }
            self.stopCreep()
            self.setupWindow?.setRow(pkg, ok ? .ok("Installed") : .failed(msg.isEmpty ? "Install failed" : msg))
            self.progress(lo + span, ok ? "\(self.rowTitle(pkg)) installed" : "\(self.rowTitle(pkg)) did not install")
            self.installServices(pkgs, index: index + 1, failed: ok ? failed : failed + [pkg], band: band)
        }
    }

    private func rowTitle(_ id: String) -> String {
        SetupWindowController.setupRows.first { $0.id == id }?.title ?? id
    }

    // 5. 100%: close the checklist, open the editor if it waited.
    private func finishSetup() {
        stopCreep()
        let openEditor = gateEditor && !setupFinished
        setupFinished = true
        gateEditor = false
        installManager.setupComplete = true
        progress(100, "Woven is ready")
        let close = { [weak self] in
            guard let self = self else { return }
            self.setupWindow?.dismiss()
            if openEditor { self.openEditorWindow() }
            self.updateActivationPolicy()
        }
        if setupWindow?.isPresented == true {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.8, execute: close)
        } else {
            close()
        }
    }

    private func openEditorWindow() {
        renderingCheck.notify(queue: .main) { [weak self] in
            guard let self, self.daemonManager?.isServing == true else { return }
            WebWindowController.openMain(url: WovenPaths.editorURL)
            self.updateActivationPolicy()
        }
    }

    private func updateActivationPolicy() {
        let hasWindows = WebWindowController.openWindowCount > 0
            || setupWindow?.isPresented == true || updateWindow?.isPresented == true
        NSApp.setActivationPolicy(hasWindows ? .regular : .accessory)
    }

    // MARK: - Main menu

    /// cmd+C/V/X/A/Z are NOT raw key events on macOS - they are key
    /// equivalents dispatched through the main menu's Edit items to the first
    /// responder (the WKWebView). A programmatic app has no menu unless it
    /// builds one, so without this none of the standard edit shortcuts work
    /// in the editor. (Page-level shortcuts like cmd+K/cmd+F are handled by
    /// the editor's own JS and never needed the menu.)
    private func buildMainMenu() {
        let main = NSMenu()

        let appItem = NSMenuItem()
        main.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "About Woven",
                        action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)),
                        keyEquivalent: "")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "Hide Woven",
                        action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "Quit Woven",
                        action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu

        let editItem = NSMenuItem()
        main.addItem(editItem)
        let edit = NSMenu(title: "Edit")
        edit.addItem(withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z")
        let redo = NSMenuItem(title: "Redo", action: Selector(("redo:")), keyEquivalent: "z")
        redo.keyEquivalentModifierMask = [.command, .shift]
        edit.addItem(redo)
        edit.addItem(.separator())
        edit.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = edit

        let windowItem = NSMenuItem()
        main.addItem(windowItem)
        let windowMenu = NSMenu(title: "Window")
        windowMenu.addItem(withTitle: "Close Window",
                           action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        windowMenu.addItem(withTitle: "Minimize",
                           action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        windowMenu.addItem(withTitle: "Zoom",
                           action: #selector(NSWindow.performZoom(_:)), keyEquivalent: "")
        windowItem.submenu = windowMenu
        NSApp.windowsMenu = windowMenu

        NSApp.mainMenu = main
    }

    // MARK: - Menu actions

    private func menuActions() -> StatusMenuController.Actions {
        StatusMenuController.Actions(
            openWoven: { [weak self] in
                guard let self = self else { return }
                if self.daemonManager?.isServing == true {
                    self.openEditorWindow()
                } else if self.daemonManager == nil, self.installManager?.isInstalled == true {
                    self.startDaemon()
                } else if case .failed = self.daemonManager?.state ?? .idle {
                    self.daemonManager?.start()
                }
            },
            restartDaemon: { [weak self] in
                guard let self = self, let dm = self.daemonManager else { return }
                if dm.state == .attached {
                    let a = NSAlert()
                    a.messageText = "Take over the running daemon?"
                    a.informativeText = "A Woven daemon you started yourself (for example in Terminal) is serving port \(dm.port). Restarting from here will replace it with one managed by the app."
                    a.addButton(withTitle: "Take Over")
                    a.addButton(withTitle: "Cancel")
                    guard a.runModal() == .alertFirstButtonReturn else { return }
                }
                self.installManager.updateReadyTag = nil
                dm.restart()
            },
            checkForUpdates: { [weak self] in self?.manualUpdateCheck() },
            openWorkspace: {
                NSWorkspace.shared.open(URL(fileURLWithPath: WovenPaths.workspaceDir))
            },
            revealFiles: {
                NSWorkspace.shared.activateFileViewerSelecting(
                    [URL(fileURLWithPath: WovenPaths.currentLink)])
            },
            viewLog: {
                NSWorkspace.shared.open(URL(fileURLWithPath: WovenPaths.daemonLog))
            },
            quit: {
                NSApp.terminate(nil)
            },
            daemonStatusText: { [weak self] in
                guard let dm = self?.daemonManager else { return "Daemon: not started" }
                switch dm.state {
                case .idle: return "Daemon: stopped"
                case .probing: return "Daemon: checking port \(dm.port)..."
                case .starting: return "Daemon: starting..."
                case .running: return "Daemon: running (managed, :\(dm.port))"
                case .attached: return "Daemon: running (attached, :\(dm.port))"
                case .failed: return "Daemon: stopped - see log"
                }
            },
            fetchShares: { [weak self] completion in
                if let dm = self?.daemonManager {
                    dm.fetchShares(completion: completion)
                } else {
                    completion([])
                }
            },
            updateReadyText: { [weak self] in
                guard let tag = self?.installManager?.updateReadyTag else { return nil }
                return "Update \(tag) ready - Restart Daemon to apply"
            }
        )
    }

    private func manualUpdateCheck() {
        let installed = installManager.state.installedTag ?? "unknown"
        installManager.resolveLatestRelease { [weak self] result in
            guard let self = self else { return }
            switch result {
            case .failure(let err):
                if InstallManager.bundledTree != nil {
                    // Expected while the repo has no public releases: this app
                    // carries its own Woven files.
                    let a = NSAlert()
                    a.messageText = "Woven \(installed) is installed"
                    a.informativeText = "No newer version was found online. This Woven.app carries its own copy of Woven; a newer Woven.app brings the next version.\n\n(\(err.localizedDescription))"
                    a.runModal()
                } else {
                    self.fatalAlert(title: "Update check failed", message: err.localizedDescription, terminate: false)
                }
            case .success(let release):
                guard self.installManager.isNewerThanInstalled(release.tag) else {
                    let a = NSAlert()
                    a.messageText = "Woven is up to date"
                    a.informativeText = "Installed: \(installed)"
                    a.runModal()
                    return
                }
                let win = SetupWindowController(title: "Updating Woven", showRows: false)
                self.updateWindow = win
                win.update(fraction: 0, text: "Downloading Woven \(release.tag)...")
                win.present()
                self.updateActivationPolicy()
                self.installManager.install(release: release, progress: { frac, text in
                    win.update(fraction: frac, text: text)
                }) { r in
                    win.dismiss()
                    self.updateWindow = nil
                    self.updateActivationPolicy()
                    switch r {
                    case .failure(let err):
                        self.fatalAlert(title: "Update failed", message: err.localizedDescription, terminate: false)
                    case .success:
                        self.installManager.updateReadyTag = release.tag
                        let a = NSAlert()
                        a.messageText = "Update \(release.tag) installed"
                        a.informativeText = "The files are in place. Use Restart Daemon (menubar) to switch to the new version - any running agent builds and share links survive until then."
                        a.runModal()
                    }
                }
            }
        }
    }

    // MARK: - Quit

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard let dm = daemonManager, dm.ownsDaemon else { return .terminateNow }
        dm.stopForQuit {
            NSApp.reply(toApplicationShouldTerminate: true)
        }
        return .terminateLater
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if !flag, daemonManager?.isServing == true {
            openEditorWindow()
        }
        return true
    }

    // MARK: - Alerts

    private func fatalAlert(title: String, message: String, terminate: Bool = true) {
        NSApp.activate(ignoringOtherApps: true)
        let a = NSAlert()
        a.messageText = title
        a.informativeText = message
        a.runModal()
        if terminate { NSApp.terminate(nil) }
    }
}
