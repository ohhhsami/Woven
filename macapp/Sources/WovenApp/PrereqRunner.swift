import Foundation

/// Runs editor/prereqs.sh (bundled into the app's Resources by build.sh) in
/// its `--machine` mode and turns its event lines into callbacks:
///
///   @@progress <0-100> <text>
///   @@step <clt|python|node> <checking|installing|waiting|ok|failed> <detail>
///   @@result ok <python path> | @@result fail <message>
///
/// One script serves both launch paths - serve.command draws the same check
/// as a terminal bar - so the app and the zip flow cannot drift on what
/// "ready" means.
enum PrereqRunner {

    struct Failure: Error {
        let message: String
    }

    /// The bundled copy; falls back to the installed tree's copy for a
    /// `swift run` dev build that has no bundle Resources.
    static var scriptPath: String? {
        if let p = Bundle.main.path(forResource: "prereqs", ofType: "sh") { return p }
        let tree = WovenPaths.currentEditorDir + "/prereqs.sh"
        return FileManager.default.fileExists(atPath: tree) ? tree : nil
    }

    /// All callbacks arrive on the main queue.
    static func run(onProgress: @escaping (Int, String) -> Void,
                    onStep: @escaping (_ id: String, _ state: String, _ detail: String) -> Void,
                    completion: @escaping (Result<String, Failure>) -> Void) {
        guard let script = scriptPath else {
            // No script at all: keep the old behaviour (find a python, go).
            if let py = EnvProbe.resolvePython() {
                completion(.success(py))
            } else {
                completion(.failure(Failure(message: "Python 3.9 or newer was not found, and this copy of Woven.app has no setup script to install it.")))
            }
            return
        }

        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/bin/bash")
        proc.arguments = [script, "--machine"]
        var env = ProcessInfo.processInfo.environment
        env["PATH"] = EnvProbe.loginShellPATH()
        env["WOVEN_RUNTIME_DIR"] = WovenPaths.runtimeDir
        proc.environment = env

        let out = Pipe()
        proc.standardOutput = out
        proc.standardError = Pipe()

        var buffer = Data()
        var result: Result<String, Failure>?
        let lock = NSLock()

        func handle(line: String) {
            let parts = line.split(separator: " ", maxSplits: 3, omittingEmptySubsequences: false).map(String.init)
            guard let kind = parts.first else { return }
            switch kind {
            case "@@progress" where parts.count >= 2:
                let pct = Int(parts[1]) ?? 0
                let text = parts.count >= 3 ? parts[2...].joined(separator: " ") : ""
                DispatchQueue.main.async { onProgress(pct, text) }
            case "@@step" where parts.count >= 3:
                let detail = parts.count >= 4 ? parts[3] : ""
                DispatchQueue.main.async { onStep(parts[1], parts[2], detail) }
            case "@@result" where parts.count >= 2:
                let rest = parts.count >= 3 ? parts[2...].joined(separator: " ") : ""
                lock.lock()
                result = parts[1] == "ok" ? .success(rest) : .failure(Failure(message: rest))
                lock.unlock()
            default:
                break
            }
        }

        out.fileHandleForReading.readabilityHandler = { h in
            let chunk = h.availableData
            guard !chunk.isEmpty else { return }
            lock.lock()
            buffer.append(chunk)
            var lines: [String] = []
            while let nl = buffer.firstIndex(of: 0x0A) {
                let lineData = buffer.subdata(in: buffer.startIndex..<nl)
                buffer.removeSubrange(buffer.startIndex...nl)
                lines.append(String(data: lineData, encoding: .utf8) ?? "")
            }
            lock.unlock()
            lines.forEach(handle(line:))
        }

        proc.terminationHandler = { p in
            out.fileHandleForReading.readabilityHandler = nil
            if let rest = try? out.fileHandleForReading.readToEnd(), !rest.isEmpty {
                lock.lock(); buffer.append(rest); lock.unlock()
            }
            lock.lock()
            let tail = String(data: buffer, encoding: .utf8) ?? ""
            buffer.removeAll()
            lock.unlock()
            tail.split(separator: "\n").map(String.init).forEach(handle(line:))
            lock.lock()
            let final = result ?? .failure(Failure(message: "The setup check stopped unexpectedly (exit \(p.terminationStatus))."))
            lock.unlock()
            DispatchQueue.main.async { completion(final) }
        }

        do {
            try proc.run()
        } catch {
            completion(.failure(Failure(message: "Could not run the setup check: \(error.localizedDescription)")))
        }
    }
}
