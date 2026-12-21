import Foundation

final class WorkerBridge {
    static let shared = WorkerBridge()
    var onProgress: ((String, Double, String) -> Void)?
    var onReady: (() -> Void)?
    var onFailure: ((String) -> Void)?
    private var process: Process?
    private var input: Pipe?
    private var output: Pipe?
    private var buffer = Data()
    private var callbacks: [String: (Result<Any, Error>) -> Void] = [:]
    private var stopping = false
    private var logHandle: FileHandle?
    var dataDirectory: URL {
        if let value = ProcessInfo.processInfo.environment["SONGLAB_DATA"] { return URL(fileURLWithPath: value) }
        return FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("SongLab")
    }
    func start() throws {
        guard process == nil else { return }
        guard let resources = Bundle.main.resourceURL else { throw failure(uiText("SongLab resources are missing", "Не найдены ресурсы SongLab")) }
        let root = dataDirectory
        try FileManager.default.createDirectory(at: root.appendingPathComponent("logs"), withIntermediateDirectories: true)
        let log = root.appendingPathComponent("logs/songlab.log")
        if let size = (try? FileManager.default.attributesOfItem(atPath: log.path)[.size]) as? NSNumber, size.intValue > 5_000_000 {
            try? FileManager.default.removeItem(at: root.appendingPathComponent("logs/songlab.previous.log"))
            try? FileManager.default.moveItem(at: log, to: root.appendingPathComponent("logs/songlab.previous.log"))
        }
        if !FileManager.default.fileExists(atPath: log.path) { FileManager.default.createFile(atPath: log.path, contents: nil) }
        logHandle = try FileHandle(forWritingTo: log)
        try logHandle?.seekToEnd()
        let p = Process()
        p.executableURL = resources.appendingPathComponent("python/bin/python3.11")
        p.arguments = ["-u", "-m", "songlab"]
        p.currentDirectoryURL = resources.appendingPathComponent("engine")
        var env = ProcessInfo.processInfo.environment
        env["PYTHONHOME"] = resources.appendingPathComponent("python").path
        env["PYTHONPATH"] = resources.appendingPathComponent("engine").path
        env["PYTHONNOUSERSITE"] = "1"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["SONGLAB_DATA"] = root.path
        env["SONGLAB_MODELS"] = resources.appendingPathComponent("models").path
        env["PYTORCH_ENABLE_MPS_FALLBACK"] = "1"
        env["PATH"] = resources.appendingPathComponent("python/bin").path + ":/usr/bin:/bin:/usr/sbin:/sbin"
        p.environment = env
        let inputPipe = Pipe(), outputPipe = Pipe()
        input = inputPipe; output = outputPipe
        p.standardInput = inputPipe; p.standardOutput = outputPipe; p.standardError = logHandle
        outputPipe.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            guard !data.isEmpty else { return }
            DispatchQueue.main.async { self?.receive(data) }
        }
        p.terminationHandler = { [weak self] _ in
            DispatchQueue.main.async {
                guard let self, !self.stopping else { return }
                let error = self.failure(uiText("The audio worker stopped. Reopen SongLab. Find the log under File → Projects folder.", "Вычислительный процесс завершился. Откройте SongLab заново. Лог: Файл → Папка проектов."))
                let pending = self.callbacks; self.callbacks.removeAll()
                for callback in pending.values { callback(.failure(error)) }
                self.onFailure?(error.localizedDescription)
            }
        }
        try p.run()
        process = p
    }
    private func failure(_ text: String) -> NSError { NSError(domain: "SongLab", code: 1, userInfo: [NSLocalizedDescriptionKey: text]) }
    @discardableResult
    func request(_ command: String, _ payload: [String: Any] = [:], completion: @escaping (Result<Any, Error>) -> Void) -> String {
        let id = UUID().uuidString
        callbacks[id] = completion
        do {
            guard process?.isRunning == true, let handle = input?.fileHandleForWriting else { throw failure(uiText("Local processing is still starting", "Локальная обработка ещё не готова")) }
            var data = try JSONSerialization.data(withJSONObject: ["id": id, "command": command, "payload": payload])
            data.append(10)
            try handle.write(contentsOf: data)
        } catch { callbacks.removeValue(forKey: id); completion(.failure(error)) }
        return id
    }
    func cancel(_ id: String) {
        guard let data = try? JSONSerialization.data(withJSONObject: ["command":"cancel", "payload":["id":id]]) else { return }
        try? input?.fileHandleForWriting.write(contentsOf: data + Data([10]))
    }
    private func receive(_ data: Data) {
        buffer.append(data)
        while let newline = buffer.firstIndex(of: 10) {
            let line = Data(buffer[..<newline]); buffer.removeSubrange(...newline)
            guard let packet = (try? JSONSerialization.jsonObject(with: line)) as? [String: Any], let event = packet["event"] as? String else { continue }
            if event == "ready" { onReady?(); continue }
            guard let id = packet["id"] as? String else { if let error = packet["error"] as? String { onFailure?(AppLanguage.workerText(error)) }; continue }
            if event == "progress" { onProgress?(id, packet["progress"] as? Double ?? 0, AppLanguage.workerText(packet["message"] as? String ?? uiText("Processing…", "Обработка…"))); continue }
            guard let callback = callbacks.removeValue(forKey: id) else { continue }
            if event == "result" { callback(.success(packet["result"] ?? [:])) }
            else if event == "cancelled" { callback(.failure(NSError(domain: NSCocoaErrorDomain, code: NSUserCancelledError))) }
            else { callback(.failure(failure(AppLanguage.workerText(packet["error"] as? String ?? uiText("Processing failed", "Ошибка обработки"))))) }
        }
    }
    func stop() {
        stopping = true
        output?.fileHandleForReading.readabilityHandler = nil
        try? input?.fileHandleForWriting.close()
        if let process, process.isRunning {
            process.terminate()
            let until = Date().addingTimeInterval(0.6)
            while process.isRunning && Date() < until { Thread.sleep(forTimeInterval: 0.02) }
            if process.isRunning { kill(process.processIdentifier, SIGKILL) }
        }
        try? logHandle?.close()
        process = nil
    }
}
