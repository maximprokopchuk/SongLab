import Foundation
import SwiftUI
import AppKit
import UniformTypeIdentifiers

final class AppModel: ObservableObject {
    @Published var projects: [Project] = []
    @Published var project: Project?
    @Published var selectedID: String?
    @Published var ready = false
    @Published var busy = false
    @Published var progress = 0.0
    @Published var message = uiText("Preparing SongLab…", "Подготовка приложения…")
    @Published var error: String?
    @Published var showImport = false
    @Published var tab = "mixer"
    @Published var original = false
    @Published var solo = Set<String>()
    @Published var position = 0.0
    @Published var playing = false
    @Published var master = 0.75
    @Published var pendingPitch = 0
    @Published var pendingSpeed = 100.0
    @Published var engraving: EngravedScore?
    @Published var practice: PracticeDocument?
    @Published var scoreStem = "all"
    @Published var countdown: Int?
    private var speedSave: DispatchWorkItem?
    private var scoreGeneration = 0
    private let bridge = WorkerBridge.shared
    let player = StemPlayer()
    private var currentJob = ""
    private var timer: Timer?
    private var seeking = false
    private var resumeAfterSeek = false
    private var settingsKey = ""

    init(preview: PracticeDocument? = nil) {
        if let preview { practice=preview; project=preview.project; projects=[preview.project]; selectedID=preview.project.id; ready=true; tab="score"; message=uiText("Ready", "Готово"); return }
        bridge.onReady = { [weak self] in self?.ready = true; self?.message = uiText("Ready", "Готово"); self?.refreshProjects(selectFirst: true) }
        bridge.onProgress = { [weak self] id, progress, text in
            guard let self, self.currentJob == id else { return }
            self.progress = progress / 100; self.message = text
        }
        bridge.onFailure = { [weak self] error in self?.error = error; self?.busy = false }
        do { try bridge.start() } catch { self.error = error.localizedDescription }
        timer = Timer.scheduledTimer(withTimeInterval: 1.0/30, repeats: true) { [weak self] _ in
            guard let self, !self.seeking else { return }
            if self.player.isPlaying {
                self.position = self.player.current(); self.countdown = self.player.countdown
                if let p = self.project, !self.player.isLooping, self.position >= p.duration - 0.02 {
                    self.player.pause(); self.playing = false
                }
            }
        }
    }
    var totalBars: Int { practice?.bars?.count ?? 0 }
    var activeTracks: [Stem] { project?.tracks ?? [] }
    func fail(_ result: Error) { if (result as NSError).domain == NSCocoaErrorDomain && (result as NSError).code == NSUserCancelledError { message = uiText("Processing cancelled", "Обработка отменена") } else { error = result.localizedDescription } }
    func refreshProjects(selectFirst: Bool = false) {
        bridge.request("projects") { [weak self] result in
            guard let self else { return }
            do {
                self.projects = try decode([Project].self, result.get())
                if selectFirst, self.project == nil, let first = self.projects.first { self.select(first.id) }
            } catch { self.fail(error) }
        }
    }
    func select(_ id: String?) {
        guard let id, id != project?.id else { return }
        guard !busy else { selectedID = project?.id; return }
        flushLive()
        bridge.request("project", ["project_id": id]) { [weak self] result in
            guard let self else { return }
            do { self.useProject(try decode(Project.self, result.get())) } catch { self.fail(error) }
        }
    }
    func useProject(_ value: Project, reloadAudio: Bool = true) {
        speedSave?.cancel(); scoreGeneration+=1
        let changedProject = project?.id != value.id
        if changedProject { player.stop(); position = 0; playing = false; original = false; solo.removeAll(); engraving = nil; practice=nil; scoreStem = "all" }
        project = value; selectedID = value.id
        let key = "\(value.id):\(value.settings.semitones):\(value.settings.tempo)"
        if settingsKey != key { settingsKey = key; pendingPitch = value.settings.semitones; pendingSpeed = value.settings.tempo*100 }
        if reloadAudio, value.duration > 0 {
            player.pause(); playing = false
            do { try player.load(value, original: original); updateMix() } catch { self.error = uiText("Could not read the audio tracks. \(error.localizedDescription)", "Не удалось прочитать аудиодорожки: \(error.localizedDescription)") }
        }
        if tab == "score" { loadScore() }
    }
    func task(_ command: String, _ payload: [String: Any] = [:], onResult: ((Any) throws -> Void)? = nil) {
        guard !busy else { return }
        flushLive()
        player.pause(); position=player.position; countdown=nil; playing = false; busy = true; progress = 0; message = uiText("Queued…", "В очереди…")
        currentJob = bridge.request(command, payload) { [weak self] result in
            guard let self else { return }
            self.busy = false
            do {
                let value = try result.get()
                if let onResult { try onResult(value) } else { self.useProject(try decode(Project.self, value)) }
                if !self.busy { self.message = uiText("Ready", "Готово") }
            } catch { self.fail(error) }
            self.refreshProjects()
        }
    }
    func cancel() { bridge.cancel(currentJob); message = uiText("Stopping after the current segment…", "Остановка после текущего фрагмента…") }
    func chooseFile(separate: Bool = true) {
        guard !busy else { return }
        let panel = NSOpenPanel(); panel.allowedContentTypes = [.audio]; panel.allowsMultipleSelection = false; panel.canChooseDirectories = false
        panel.message = uiText("MP3, WAV, FLAC, M4A · up to 500 MB and 30 minutes", "MP3, WAV, FLAC, M4A · до 500 МБ и 30 минут")
        if panel.runModal() == .OK, let url = panel.url { showImport = false; importFile(url, separate: separate) }
    }
    func importFile(_ url: URL, separate: Bool = true) {
        if ["musicxml","xml","mxl"].contains(url.pathExtension.lowercased()) { importScore(url); return }
        task("import", ["path":url.path, "separate":separate])
    }
    func chooseScore() {
        guard !busy, project != nil else { error=uiText("Add a recording first", "Сначала добавьте аудиозапись"); return }
        let panel=NSOpenPanel(); panel.allowedContentTypes=["musicxml","mxl","xml"].compactMap { UTType(filenameExtension:$0) }; panel.allowsMultipleSelection=false
        panel.message=uiText("MusicXML score or compressed MXL with any number of parts", "Партитура MusicXML / сжатый MXL с любым количеством партий")
        if panel.runModal() == .OK, let url=panel.url { importScore(url) }
    }
    func importScore(_ url: URL) {
        guard let p=project else { error=uiText("Add a recording before importing MusicXML", "Сначала добавьте аудиозапись, затем MusicXML"); return }
        task("import_score",["project_id":p.id,"path":url.path]) { [weak self] value in
            try self?.usePracticeDocument(value); self?.tab="score"
        }
    }
    func synchronize(_ anchors: [SyncAnchor]) {
        guard let p=project else { return }
        do { let data=try encodeObject(anchors)
            task("sync_score",["project_id":p.id,"anchors":data]) { [weak self] value in try self?.usePracticeDocument(value) }
        } catch { fail(error) }
    }

    func demo() { task("demo") }
    func youtube(_ url: String, separate: Bool) { showImport = false; task("youtube", ["url":url, "separate":separate]) }
    func separate() { guard let p = project else { return }; task("separate", ["project_id":p.id]) }
    func setSpeed(_ value: Double) {
        guard project != nil else { return }; let value=max(25,min(200,value.rounded()))
        pendingSpeed=value; project?.settings.tempo=value/100; player.setRate(value/100); persistLive()
    }
    func changeSpeed(_ delta: Double) { setSpeed(pendingSpeed+delta) }
    func setPitch(_ value: Int) {
        guard project != nil else { return }; pendingPitch=max(-12,min(12,value))
        project?.settings.semitones=pendingPitch; player.setPitch(pendingPitch)
        persistLive(refreshScore:true)
    }
    private func persistLive(refreshScore: Bool = true) {
        speedSave?.cancel()
        guard let p=project else { return }
        let item=DispatchWorkItem { [weak self] in
            guard let self else { return }; self.speedSave=nil
            self.bridge.request("settings",["project_id":p.id,"changes":["tempo":p.settings.tempo,"semitones":p.settings.semitones]]) { [weak self] result in
                if case .failure(let e)=result { self?.fail(e) }
                else if refreshScore, self?.project?.id == p.id { self?.loadScore() }
            }
        }; speedSave=item; DispatchQueue.main.asyncAfter(deadline:.now()+0.18,execute:item)
    }
    private func flushLive() {
        guard let pending=speedSave else { return }; pending.perform(); pending.cancel(); speedSave=nil
    }
    func setCountIn(_ bars: Int) { project?.settings.count_in=bars; saveSettings() }
    func togglePlay() {
        guard !busy, project != nil else { return }
        if player.isPlaying { player.pause(); playing=false; position=player.position; countdown=nil }
        else { resume(countIn:true) }
    }
    private func resume(countIn: Bool = false) {
        guard let p=project else { return }
        let bar=practice?.bars?.last(where: { $0.audio_start<=position }) ?? practice?.bars?.first
        let scale=bar.map { ($0.audio_end-$0.audio_start)/max(0.001,$0.end-$0.start) } ?? 1
        do { try player.play(settings:p.settings,bpm:bar?.bpm ?? p.analysis.bpm ?? 120,beats:bar?.beats ?? 4,beatType:bar?.beat_type ?? 4,audioScale:scale,countIn:countIn); playing=player.isPlaying }
        catch { self.error=uiText("Could not start audio output. \(error.localizedDescription)", "Не удалось включить аудиовыход: \(error.localizedDescription)") }
    }
    func seek(_ value: Double) {
        let resume = player.isPlaying; player.seek(value); position = player.position; playing = false
        if resume { self.resume() }
    }
    func editingSeek(_ editing: Bool) {
        if editing { seeking = true; resumeAfterSeek = player.isPlaying; player.pause(); playing = false }
        else { player.seek(position); seeking = false; if resumeAfterSeek { resume() } }
    }
    func setOriginal(_ value: Bool) {
        guard let p = project else { return }; let resume = player.isPlaying
        player.pause(); playing = false; original = value
        do { try player.load(p, original: value); updateMix(); if resume { self.resume() } } catch { self.error = error.localizedDescription }
    }
    func updateMix() { guard let p = project else { return }; practice?.project.settings=p.settings; player.update(p, original: original, solo: solo); player.master = Float(master) }
    func saveSettings(_ changes: [String: Any]? = nil) {
        guard let p = project else { return }
        practice?.project.settings=p.settings
        let values = changes ?? ["gains":p.settings.gains, "muted":p.settings.muted, "loop":p.settings.loop, "loop_a":p.settings.loop_a, "loop_b":p.settings.loop_b,"count_in":p.settings.count_in ?? 1]
        bridge.request("settings", ["project_id":p.id,"changes":values]) { [weak self] result in if case .failure(let error) = result { self?.fail(error) } }
    }
    func gain(_ id: String) -> Double { project?.settings.gains[id] ?? 1 }
    func setGain(_ id: String, _ value: Double) { project?.settings.gains[id] = value; updateMix() }
    func mute(_ id: String) {
        guard var p = project else { return }
        if p.settings.muted.contains(id) { p.settings.muted.removeAll(where: { $0 == id }) } else { p.settings.muted.append(id) }
        project = p; updateMix(); saveSettings()
    }
    func soloStem(_ id: String) { if solo.contains(id) { solo.remove(id) } else { solo.insert(id) }; updateMix() }
    func preset(_ mute: String?) {
        guard let p = project, !p.stems.isEmpty else { error = uiText("Separate the song into stems first", "Сначала разделите песню на партии"); return }
        solo.removeAll(); project?.settings.muted = mute.map { [$0] } ?? []
        if mute == nil { project?.settings.gains = [:] }
        if original { setOriginal(false) }; updateMix(); saveSettings()
    }
    func mark(_ which: String) {
        guard var p = project else { return }
        if which == "A" {
            guard position < p.duration-0.1 else { error = uiText("Start must be before the end of the song", "Начало должно быть раньше конца песни"); return }
            p.settings.loop_a = position
            if p.settings.loop_b <= position+0.1 { p.settings.loop_b = p.duration }
        } else {
            guard position > p.settings.loop_a+0.1 else { error = uiText("End B must follow start A", "Конец B должен быть позже начала A"); return }
            p.settings.loop_b = position
        }
        project = p; saveSettings()
        if playing && p.settings.loop { player.pause(); playing = false; resume() }
    }
    func setLoop(_ value: Bool) {
        guard var p = project else { return }
        if p.settings.loop_b <= 0 { p.settings.loop_b = p.duration }
        if value && p.settings.loop_b <= p.settings.loop_a+0.1 { error = uiText("End B must follow start A", "Конец B должен быть позже начала A"); return }
        p.settings.loop = value; project = p; saveSettings()
        if playing { player.pause(); playing = false; resume() }
    }
    func setLoopRange(_ a: Double, _ b: Double) {
        guard let p = project, a >= 0, b > a+0.1, b <= p.duration else { error = uiText("Set A before B within the song and allow more than 0.1 seconds", "Нужно 0 ≤ A < B ≤ длина песни; фрагмент длиннее 0,1 с"); return }
        project?.settings.loop_a = a; project?.settings.loop_b = b; setLoop(true)
    }
    func editMetadata(title: String, bpm: Double, root: Int, mode: String) {
        guard var p = project, bpm >= 20, bpm <= 400, !title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { error = uiText("Check the title and tempo (20–400 BPM)", "Проверьте название и BPM (20–400)"); return }
        let names = ["C","C♯","D","E♭","E","F","F♯","G","A♭","A","B♭","B"]
        p.title = title; p.analysis.bpm = bpm; p.analysis.root = root; p.analysis.mode = mode
        p.analysis.key = names[root]+(mode == "minor" ? " minor" : " major"); p.analysis.estimated = false
        project = p; saveSettings(["title":title,"bpm":bpm,"root":root,"mode":mode,"key":p.analysis.key!]); refreshProjects()
        if tab == "score" { loadScore() }
    }
    func loadScore() {
        guard let p=project, p.score_import != nil else { practice=nil; return }
        scoreGeneration+=1; let generation=scoreGeneration
        bridge.request("practice_document",["project_id":p.id]) { [weak self] result in
            guard let self,self.project?.id == p.id,self.scoreGeneration == generation else { return }
            do { var document=try decode(PracticeDocument.self,result.get())
                if let settings=self.project?.settings { document.project.settings=settings }
                self.practice=document
            } catch { self.fail(error) }
        }
    }
    func usePracticeDocument(_ value: Any) throws {
        let document=try decode(PracticeDocument.self,value)
        practice=document; project=document.project; selectedID=document.project.id; engraving=nil
        if scoreStem != "all", !document.parts.contains(where: { $0.stem == scoreStem }) { scoreStem="all" }
    }
    func deleteProject(_ id: String) {
        guard !busy else { return }
        let alert = NSAlert(); alert.messageText = uiText("Delete this local project?", "Удалить локальный проект?"); alert.informativeText = uiText("This removes the project's audio copy, stems and edits. The original source file stays on disk.", "Его копия аудио, партии и правки будут удалены. Исходный загруженный файл останется на месте.")
        alert.addButton(withTitle: uiText("Delete", "Удалить")); alert.addButton(withTitle: uiText("Cancel", "Отмена"))
        guard alert.runModal() == .alertFirstButtonReturn else { return }
        task("delete", ["project_id":id]) { [weak self] _ in
            guard let self else { return }
            if self.project?.id == id { self.player.stop(); self.project = nil; self.selectedID = nil; self.engraving = nil; self.practice=nil; self.position = 0; self.playing = false }
        }
    }
    func exportMix(_ format: String, loopOnly: Bool) {
        guard let p = project else { return }
        if loopOnly && p.settings.loop_b <= p.settings.loop_a { error = uiText("Set an A–B loop first", "Сначала задайте фрагмент A–B"); return }
        var muted = Set(p.settings.muted)
        if !solo.isEmpty { for stem in p.stems where !solo.contains(stem.id) { muted.insert(stem.id) } }
        task("export", ["project_id":p.id,"gains":p.settings.gains,"muted":Array(muted),"format":format,"original":original,"tempo":p.settings.tempo,"semitones":p.settings.semitones,
                        "start":loopOnly ? p.settings.loop_a : 0,"end":loopOnly ? p.settings.loop_b : 0]) { [weak self] value in
            if let value = value as? [String:Any], let path = value["path"] as? String { self?.saveFile(URL(fileURLWithPath:path)) }
        }
    }
    func exportScore(_ format: String) {
        guard let p = project, practice != nil else { return }
        task("export_notation", ["project_id":p.id,"stem":scoreStem,"format":format]) { [weak self] value in
            if let data = value as? [String:Any], let path = data["path"] as? String { self?.saveFile(URL(fileURLWithPath:path)) }
        }
    }
    func saveStem(_ id: String) { guard let p = project else { return }; saveFile(URL(fileURLWithPath:p.directory).appendingPathComponent("\(id).wav")) }
    func saveFile(_ source: URL) {
        let panel = NSSavePanel(); panel.nameFieldStringValue = source.lastPathComponent; panel.canCreateDirectories = true
        if let type = UTType(filenameExtension:source.pathExtension) { panel.allowedContentTypes = [type] }
        guard panel.runModal() == .OK, let destination = panel.url, destination != source else { return }
        let temporary = destination.deletingLastPathComponent().appendingPathComponent(".SongLab-\(UUID().uuidString)")
        do {
            try FileManager.default.copyItem(at:source,to:temporary)
            if FileManager.default.fileExists(atPath:destination.path) { _ = try FileManager.default.replaceItemAt(destination,withItemAt:temporary) }
            else { try FileManager.default.moveItem(at:temporary,to:destination) }
        } catch { try? FileManager.default.removeItem(at:temporary); self.error = uiText("Could not save the file. \(error.localizedDescription)", "Не удалось сохранить файл: \(error.localizedDescription)") }
    }
    func printScore() {
        prepareEngraving { [weak self] in self?.printPreparedScore() }
    }
    private func prepareEngraving(_ completion: @escaping ()->Void) {
        guard let p=project, practice != nil else { return }
        task("score_document",["project_id":p.id,"stem":scoreStem]) { [weak self] value in
            self?.engraving=try decode(ScoreDocument.self,value).engraving; completion()
        }
    }
    private func printPreparedScore() {
        guard let engraving,let p=project else { return }
        let view = EngravedPrintView(document:engraving,title:p.title)
        let info = NSPrintInfo.shared.copy() as! NSPrintInfo
        info.horizontalPagination = .fit; info.verticalPagination = .clip
        info.leftMargin = 24; info.rightMargin = 24; info.topMargin = 24; info.bottomMargin = 24
        NSPrintOperation(view:view,printInfo:info).run()
    }
    func exportPDF() {
        prepareEngraving { [weak self] in self?.savePreparedPDF() }
    }
    private func savePreparedPDF() {
        guard let engraving, let p=project else { return }
        let panel = NSSavePanel(); panel.nameFieldStringValue = "\(p.title).pdf"; panel.allowedContentTypes = [.pdf]
        guard panel.runModal() == .OK, let url = panel.url else { return }
        do { try ScorePDF.write(engraving,title:p.title,to:url) } catch { self.error = error.localizedDescription }
    }
    func openData() { NSWorkspace.shared.open(bridge.dataDirectory) }
}
