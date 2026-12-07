import AppKit

/// The setup window: one row per thing Woven needs, an overall 0-100% bar,
/// and Retry / Quit (or Continue) buttons when a step fails.
///
/// Used for the first-run check (Command Line Tools, Python, Node.js, the
/// Woven files, the daemon, the local tools), for any later launch that finds
/// something missing, and for manual update downloads (rows hidden).
final class SetupWindowController: NSWindowController {

    enum RowState {
        case pending
        case working(String)
        case ok(String)
        case failed(String)
        case skipped(String)
    }

    struct RowSpec {
        let id: String
        let title: String
    }

    /// The setup checklist, in the order the app works through it.
    static let setupRows: [RowSpec] = [
        RowSpec(id: "clt", title: "Apple Command Line Tools"),
        RowSpec(id: "python", title: "Python 3.9+"),
        RowSpec(id: "node", title: "Node.js 18+"),
        RowSpec(id: "files", title: "Woven files"),
        RowSpec(id: "daemon", title: "Woven daemon"),
        RowSpec(id: "rembg", title: "Background removal"),
        RowSpec(id: "cloudflared", title: "Share links"),
        RowSpec(id: "glslang", title: "Shader compiler"),
        RowSpec(id: "shader-verify", title: "Shader render check"),
    ]

    private final class RowView {
        let icon = NSImageView()
        let spinner = NSProgressIndicator()
        let title: NSTextField
        let detail = NSTextField(labelWithString: "")
        let stack: NSStackView

        init(title: String) {
            self.title = NSTextField(labelWithString: title)
            self.title.font = .systemFont(ofSize: 12, weight: .medium)
            self.title.setContentHuggingPriority(.required, for: .horizontal)
            detail.font = .systemFont(ofSize: 11)
            detail.textColor = .secondaryLabelColor
            detail.lineBreakMode = .byTruncatingMiddle
            detail.alignment = .right
            detail.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
            detail.setContentHuggingPriority(.defaultLow, for: .horizontal)
            spinner.style = .spinning
            spinner.controlSize = .small
            spinner.isDisplayedWhenStopped = false
            icon.symbolConfiguration = .init(pointSize: 13, weight: .regular)
            let glyph = NSView()
            glyph.translatesAutoresizingMaskIntoConstraints = false
            for v in [icon, spinner] as [NSView] {
                v.translatesAutoresizingMaskIntoConstraints = false
                glyph.addSubview(v)
                NSLayoutConstraint.activate([
                    v.centerXAnchor.constraint(equalTo: glyph.centerXAnchor),
                    v.centerYAnchor.constraint(equalTo: glyph.centerYAnchor),
                ])
            }
            NSLayoutConstraint.activate([
                glyph.widthAnchor.constraint(equalToConstant: 16),
                glyph.heightAnchor.constraint(equalToConstant: 16),
            ])
            stack = NSStackView(views: [glyph, self.title, detail])
            stack.orientation = .horizontal
            stack.spacing = 8
            stack.alignment = .centerY
            stack.distribution = .fill
        }

        func apply(_ state: RowState) {
            func show(_ symbol: String, _ color: NSColor) {
                spinner.stopAnimation(nil)
                icon.isHidden = false
                icon.image = NSImage(systemSymbolName: symbol, accessibilityDescription: nil)
                icon.contentTintColor = color
            }
            switch state {
            case .pending:
                show("circle", .tertiaryLabelColor)
                detail.stringValue = ""
            case .working(let text):
                icon.isHidden = true
                spinner.startAnimation(nil)
                detail.stringValue = text
            case .ok(let text):
                show("checkmark.circle.fill", .systemGreen)
                detail.stringValue = text
            case .failed(let text):
                show("xmark.circle.fill", .systemRed)
                detail.stringValue = text
            case .skipped(let text):
                show("minus.circle", .tertiaryLabelColor)
                detail.stringValue = text
            }
            detail.toolTip = detail.stringValue.isEmpty ? nil : detail.stringValue
        }
    }

    private let statusLabel = NSTextField(labelWithString: "Checking what Woven needs...")
    private let percentLabel = NSTextField(labelWithString: "0%")
    private let bar = NSProgressIndicator()
    private let messageLabel = NSTextField(wrappingLabelWithString: "")
    private let primaryButton = NSButton(title: "Retry", target: nil, action: nil)
    private let secondaryButton = NSButton(title: "Quit", target: nil, action: nil)
    private let buttonRow: NSStackView
    private var rows: [String: RowView] = [:]
    private var onPrimary: (() -> Void)?
    private var onSecondary: (() -> Void)?

    private(set) var isPresented = false
    private var rootStack: NSStackView?

    /// `showRows: false` gives the plain download window (manual updates).
    init(title: String = "Setting up Woven", showRows: Bool = true) {
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 480, height: 200),
                              styleMask: [.titled], backing: .buffered, defer: false)
        window.title = title
        window.isReleasedWhenClosed = false
        buttonRow = NSStackView()
        super.init(window: window)

        statusLabel.font = .systemFont(ofSize: 13, weight: .semibold)
        statusLabel.lineBreakMode = .byTruncatingTail
        statusLabel.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        percentLabel.font = .monospacedDigitSystemFont(ofSize: 13, weight: .semibold)
        percentLabel.alignment = .right
        percentLabel.setContentHuggingPriority(.required, for: .horizontal)
        let header = NSStackView(views: [statusLabel, percentLabel])
        header.orientation = .horizontal
        header.distribution = .fill
        statusLabel.setContentHuggingPriority(.defaultLow, for: .horizontal)

        bar.style = .bar
        bar.minValue = 0
        bar.maxValue = 100
        bar.isIndeterminate = false
        bar.doubleValue = 0

        let list = NSStackView()
        list.orientation = .vertical
        list.alignment = .leading
        list.spacing = 7
        if showRows {
            for spec in Self.setupRows {
                let r = RowView(title: spec.title)
                r.apply(.pending)
                rows[spec.id] = r
                list.addArrangedSubview(r.stack)
                r.stack.widthAnchor.constraint(equalTo: list.widthAnchor).isActive = true
            }
        }

        messageLabel.font = .systemFont(ofSize: 12)
        messageLabel.preferredMaxLayoutWidth = 432
        messageLabel.textColor = .secondaryLabelColor
        messageLabel.isHidden = true

        primaryButton.target = self
        primaryButton.action = #selector(primaryClicked)
        primaryButton.keyEquivalent = "\r"
        secondaryButton.target = self
        secondaryButton.action = #selector(secondaryClicked)
        let spacer = NSView()
        buttonRow.setViews([spacer, secondaryButton, primaryButton], in: .leading)
        buttonRow.orientation = .horizontal
        buttonRow.isHidden = true

        var views: [NSView] = [header, bar]
        if showRows { views.append(list) }
        views += [messageLabel, buttonRow]
        let root = NSStackView(views: views)
        root.orientation = .vertical
        root.alignment = .leading
        root.spacing = 12
        root.setCustomSpacing(16, after: bar)
        root.edgeInsets = NSEdgeInsets(top: 20, left: 24, bottom: 20, right: 24)
        root.translatesAutoresizingMaskIntoConstraints = false
        rootStack = root
        for v in views { pinWidth(v) }

        let content = NSView()
        content.addSubview(root)
        NSLayoutConstraint.activate([
            root.leadingAnchor.constraint(equalTo: content.leadingAnchor),
            root.trailingAnchor.constraint(equalTo: content.trailingAnchor),
            root.topAnchor.constraint(equalTo: content.topAnchor),
            root.bottomAnchor.constraint(equalTo: content.bottomAnchor),
            content.widthAnchor.constraint(equalToConstant: 480),
        ])
        window.contentView = content
        window.center()
    }

    /// Full content width. Re-applied when a hidden view comes back: the
    /// stack detaches hidden views, which drops their constraints.
    private func pinWidth(_ v: NSView) {
        guard let root = rootStack, v.superview === root else { return }
        v.widthAnchor.constraint(equalTo: root.widthAnchor, constant: -48).isActive = true
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) { fatalError("not used") }

    func present() {
        isPresented = true
        fitToContent()
        showWindow(nil)
        window?.center()
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    func dismiss() {
        isPresented = false
        window?.orderOut(nil)
    }

    /// Overall progress, 0...100.
    func setProgress(_ percent: Double, text: String) {
        let p = max(0, min(100, percent))
        bar.doubleValue = p
        percentLabel.stringValue = "\(Int(p.rounded(.down)))%"
        statusLabel.stringValue = text
    }

    func setRow(_ id: String, _ state: RowState) {
        rows[id]?.apply(state)
    }

    /// Show a problem with action buttons. `primary` nil hides that button.
    func showProblem(_ message: String,
                     primary: (title: String, action: () -> Void)?,
                     secondary: (title: String, action: () -> Void)) {
        messageLabel.stringValue = message
        messageLabel.isHidden = false
        if let p = primary {
            primaryButton.title = p.title
            primaryButton.isHidden = false
            onPrimary = p.action
        } else {
            primaryButton.isHidden = true
            onPrimary = nil
        }
        secondaryButton.title = secondary.title
        onSecondary = secondary.action
        buttonRow.isHidden = false
        pinWidth(messageLabel)
        pinWidth(buttonRow)
        fitToContent()
    }

    func clearProblem() {
        messageLabel.isHidden = true
        buttonRow.isHidden = true
        onPrimary = nil
        onSecondary = nil
        fitToContent()
    }

    /// Size the window to its stack (rows, message and buttons come and go),
    /// keeping the top edge where it is.
    private func fitToContent() {
        guard let window = window, let content = window.contentView else { return }
        content.layoutSubtreeIfNeeded()
        let size = content.fittingSize
        var frame = window.frameRect(forContentRect: NSRect(origin: .zero, size: size))
        frame.origin.x = window.frame.origin.x
        frame.origin.y = window.frame.maxY - frame.height
        window.setFrame(frame, display: true, animate: false)
    }

    // MARK: - Manual-update compatibility

    /// fraction 0...1, or < 0 for "unknown" (kept for the update download).
    func update(fraction: Double, text: String) {
        setProgress(fraction >= 0 ? fraction * 100 : bar.doubleValue, text: text)
    }

    @objc private func primaryClicked() {
        let a = onPrimary
        clearProblem()
        a?()
    }

    @objc private func secondaryClicked() {
        let a = onSecondary
        clearProblem()
        a?()
    }
}
