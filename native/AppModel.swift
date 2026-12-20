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
    @Published var message = "Подготовка приложения…"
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
    @Published var score: Score?
    @Published var engraving: EngravedScore?
    @Published var practice: PracticeDocument?
    @Published var scoreStem = "all"
    @Published var tuningID = "standard"
    @Published var capo = 0
    @Published var batchTuningID = "standard"
    @Published var batchCapo = 0
    @Published var sensitivity = 0.5
    @Published var transcribeLoop = false
    @Published var notesDirty = false
    @Published var editorExpanded = false
    @Published var selectedNote: String?
    private let bridge = WorkerBridge.shared
    let player = StemPlayer()
    private var currentJob = ""
    private var timer: Timer?
    private var seeking = false
    private var resumeAfterSeek = false
    private var settingsKey = ""

    init(preview: PracticeDocument? = nil) {
        if let preview { practice=preview; project=preview.project; projects=[preview.project]; selectedID=preview.project.id; ready=true; tab="score"; message="Готово"; return }
        bridge.onReady = { [weak self] in self?.ready = true; self?.message = "Готово"; self?.refreshProjects(selectFirst: true) }
        bridge.onProgress = { [weak self] id, progress, text in
            guard let self, self.currentJob == id else { return }
            self.progress = progress / 100; self.message = text
        }
        bridge.onFailure = { [weak self] error in self?.error = error; self?.busy = false }
        do { try bridge.start() } catch { self.error = error.localizedDescription }
        timer = Timer.scheduledTimer(withTimeInterval: 1.0/30, repeats: true) { [weak self] _ in
            guard let self, !self.seeking else { return }
            if self.player.isPlaying {
                self.position = self.player.current()
                if let p = self.project, !self.player.isLooping, self.position >= p.duration - 0.02 {
                    self.player.pause(); self.playing = false
                }
            }
        }
    }
    var changedAudio: Bool { guard let p = project else { return false }; return pendingPitch != p.settings.semitones || Int(pendingSpeed) != Int((p.settings.tempo*100).rounded()) }
    var tuning: [Int] { tunings.first(where: { $0.id == tuningID })?.notes ?? tunings[0].notes }
    var totalBars: Int { guard let p = project else { return 0 }; return max(1, Int(ceil(p.duration*(p.analysis.bpm ?? 120)/240))) }
    var activeTracks: [Stem] { project?.tracks ?? [] }
    func fail(_ result: Error) { if result.localizedDescription.contains("отменена") { message = "Обработка отменена" } else { error = result.localizedDescription } }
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
        guard !busy, !notesDirty else { selectedID = project?.id; if notesDirty { error = "Сохраните правки нот перед сменой песни" }; return }
        bridge.request("project", ["project_id": id]) { [weak self] result in
            guard let self else { return }
            do { self.useProject(try decode(Project.self, result.get())) } catch { self.fail(error) }
        }
    }
    func useProject(_ value: Project, reloadAudio: Bool = true) {
        let changedProject = project?.id != value.id
        if changedProject { player.stop(); position = 0; playing = false; original = false; solo.removeAll(); score = nil; engraving = nil; practice=nil; notesDirty = false; scoreStem = "all" }
        project = value; selectedID = value.id
        let key = "\(value.id):\(value.settings.semitones):\(value.settings.tempo)"
        if settingsKey != key { settingsKey = key; pendingPitch = value.settings.semitones; pendingSpeed = value.settings.tempo*100 }
        if reloadAudio, value.duration > 0 {
            player.pause(); playing = false
            do { try player.load(value, original: original); updateMix() } catch { self.error = "Не удалось прочитать аудиодорожки: \(error.localizedDescription)" }
        }
        if tab == "score" { loadScore() }
    }
    func task(_ command: String, _ payload: [String: Any] = [:], onResult: ((Any) throws -> Void)? = nil) {
        guard !busy else { return }
        player.pause(); playing = false; busy = true; progress = 0; message = "В очереди…"
        currentJob = bridge.request(command, payload) { [weak self] result in
            guard let self else { return }
            self.busy = false
            do {
                let value = try result.get()
                if let onResult { try onResult(value) } else { self.useProject(try decode(Project.self, value)) }
                if !self.busy { self.message = "Готово" }
            } catch { self.fail(error) }
            self.refreshProjects()
        }
    }
    func cancel() { bridge.cancel(currentJob); message = "Остановка после текущего фрагмента…" }
    func chooseFile(separate: Bool = true) {
        guard !busy, !notesDirty else { error = "Сначала завершите обработку и сохраните правки нот"; return }
        let panel = NSOpenPanel(); panel.allowedContentTypes = [.audio]; panel.allowsMultipleSelection = false; panel.canChooseDirectories = false
        panel.message = "MP3, WAV, FLAC, M4A · до 500 МБ и 30 минут"
        if panel.runModal() == .OK, let url = panel.url { showImport = false; importFile(url, separate: separate) }
    }
    func importFile(_ url: URL, separate: Bool = true) { task("import", ["path":url.path, "separate":separate]) }
    func demo() { task("demo") }
    func youtube(_ url: String, separate: Bool) { showImport = false; task("youtube", ["url":url, "separate":separate]) }
    func separate() { guard let p = project else { return }; task("separate", ["project_id":p.id]) }
    func applyAudio() { guard let p = project else { return }; original = false; task("render", ["project_id":p.id, "semitones":pendingPitch, "tempo":pendingSpeed/100]) }
    func togglePlay() {
        guard !busy, let p = project, p.duration > 0 else { return }
        if player.isPlaying { player.pause(); playing = false; position = player.position }
        else { do { try player.play(settings: p.settings); playing = player.isPlaying } catch { self.error = "Не удалось включить аудиовыход: \(error.localizedDescription)" } }
    }
    func seek(_ value: Double) {
        let resume = player.isPlaying; player.seek(value); position = player.position; playing = false
        if resume { togglePlay() }
    }
    func editingSeek(_ editing: Bool) {
        if editing { seeking = true; resumeAfterSeek = player.isPlaying; player.pause(); playing = false }
        else { player.seek(position); seeking = false; if resumeAfterSeek { togglePlay() } }
    }
    func setOriginal(_ value: Bool) {
        guard let p = project else { return }; let resume = player.isPlaying
        player.pause(); playing = false; original = value
        do { try player.load(p, original: value); updateMix(); if resume { togglePlay() } } catch { self.error = error.localizedDescription }
    }
    func updateMix() { guard let p = project else { return }; player.update(p, original: original, solo: solo); player.master = Float(master) }
    func saveSettings(_ changes: [String: Any]? = nil) {
        guard let p = project else { return }
        let values = changes ?? ["gains":p.settings.gains, "muted":p.settings.muted, "loop":p.settings.loop, "loop_a":p.settings.loop_a, "loop_b":p.settings.loop_b]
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
        guard let p = project, !p.stems.isEmpty else { error = "Сначала разделите песню на партии"; return }
        solo.removeAll(); project?.settings.muted = mute.map { [$0] } ?? []
        if mute == nil { project?.settings.gains = [:] }
        if original { setOriginal(false) }; updateMix(); saveSettings()
    }
    func mark(_ which: String) {
        guard var p = project else { return }
        if which == "A" {
            guard position < p.duration-0.1 else { error = "Начало должно быть раньше конца песни"; return }
            p.settings.loop_a = position
            if p.settings.loop_b <= position+0.1 { p.settings.loop_b = p.duration }
        } else {
            guard position > p.settings.loop_a+0.1 else { error = "Конец B должен быть позже начала A"; return }
            p.settings.loop_b = position
        }
        project = p; saveSettings()
        if playing && p.settings.loop { player.pause(); playing = false; togglePlay() }
    }
    func setLoop(_ value: Bool) {
        guard var p = project else { return }
        if p.settings.loop_b <= 0 { p.settings.loop_b = p.duration }
        if value && p.settings.loop_b <= p.settings.loop_a+0.1 { error = "Конец B должен быть позже начала A"; return }
        p.settings.loop = value; project = p; saveSettings()
        if playing { player.pause(); playing = false; togglePlay() }
    }
    func setLoopRange(_ a: Double, _ b: Double) {
        guard let p = project, a >= 0, b > a+0.1, b <= p.duration else { error = "Нужно 0 ≤ A < B ≤ длина песни; фрагмент длиннее 0,1 с"; return }
        project?.settings.loop_a = a; project?.settings.loop_b = b; setLoop(true)
    }
    func editMetadata(title: String, bpm: Double, root: Int, mode: String) {
        guard var p = project, bpm >= 20, bpm <= 400, !title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { error = "Проверьте название и BPM (20–400)"; return }
        let names = ["C","C♯","D","E♭","E","F","F♯","G","A♭","A","B♭","B"]
        p.title = title; p.analysis.bpm = bpm; p.analysis.root = root; p.analysis.mode = mode
        p.analysis.key = names[root]+(mode == "minor" ? " minor" : " major"); p.analysis.estimated = false
        project = p; saveSettings(["title":title,"bpm":bpm,"root":root,"mode":mode,"key":p.analysis.key!]); refreshProjects()
        if tab == "score" { loadScore() }
    }
    func loadScore() {
        guard let p = project else { return }
        if notesDirty || busy { return }
        score = nil; engraving = nil; practice=nil
        guard !p.transcriptions.isEmpty else { return }
        task("practice_document", ["project_id":p.id]) { [weak self] value in
            try self?.usePracticeDocument(value)
        }
    }
    func usePracticeDocument(_ value: Any) throws {
        let document=try decode(PracticeDocument.self,value)
        practice=document; project=document.project; engraving=nil; notesDirty=false
        selectPracticePart()
    }
    func selectPracticePart() {
        guard !notesDirty else { return }
        score=practice?.parts.first(where: { $0.stem == scoreStem && $0.ready })?.score
        syncTuning()
    }
    func editPracticeNote(_ stem: String, _ id: String) {
        guard !notesDirty || score?.stem == stem else { error="Сохраните правки перед сменой партии"; return }
        player.pause(); playing=false; scoreStem=stem; selectPracticePart(); selectedNote=id; editorExpanded=true
    }
    func useScoreDocument(_ value: Any) throws {
        let document = try decode(ScoreDocument.self, value)
        project = document.project; score = document.score; engraving = document.engraving
        notesDirty = false; syncTuning()
    }
    func transcribeAll(replace: Bool = false) {
        guard let p = project, !notesDirty else { error = "Сначала сохраните правки нот"; return }
        let partial = p.transcriptions.values.contains(where: { $0.full == false })
        if (replace && !p.transcriptions.isEmpty) || partial {
            let alert = NSAlert(); alert.messageText = replace ? "Распознать все партии заново?" : "Расширить фрагменты на всю песню?"
            alert.informativeText = replace ? "Все существующие расшифровки и ручные правки будут заменены." : "Сохранённые фрагменты будут распознаны на всю песню; их ручные правки заменятся. Полные партии сохранятся."
            alert.addButton(withTitle:"Заменить расшифровки"); alert.addButton(withTitle:"Отмена")
            guard alert.runModal() == .alertFirstButtonReturn else { return }
        }
        if scoreStem == "guitar" { batchTuningID = tuningID; batchCapo = capo }
        scoreStem = "all"
        let guitarTuning = tunings.first(where: { $0.id == batchTuningID })?.notes ?? tunings[0].notes
        task("transcribe_all", ["project_id":p.id,"selected":"all","replace":replace,"sensitivity":sensitivity,"presentation":"practice",
                                "tuning":guitarTuning,"capo":batchCapo]) { [weak self] value in try self?.usePracticeDocument(value) }
    }
    func syncTuning() { guard let score else { return }; capo = score.capo; if let choice = tunings.first(where: { $0.notes == score.tuning }) { tuningID = choice.id } }
    func transcribe() {
        guard let p = project else { return }
        guard scoreStem != "all" else { transcribeAll(); return }
        if transcribeLoop && p.settings.loop_b <= p.settings.loop_a { error = "Сначала задайте фрагмент A–B"; return }
        if p.transcriptions[scoreStem] != nil {
            let alert = NSAlert(); alert.messageText = "Заменить расшифровку?"; alert.informativeText = "Существующие ноты этой партии и ручные правки будут заменены новым результатом."
            alert.addButton(withTitle: "Распознать заново"); alert.addButton(withTitle: "Отмена")
            if alert.runModal() != .alertFirstButtonReturn { return }
        }
        let stem = scoreStem
        task("transcribe", ["project_id":p.id,"stem":stem,"tuning":tuning,"capo":capo,"sensitivity":sensitivity,
                            "start":transcribeLoop ? p.settings.loop_a : 0,"end":transcribeLoop ? p.settings.loop_b : 0]) { [weak self] value in
            guard let self else { return }
            self.score = try decode(Score.self, value); self.notesDirty = false
            self.project?.transcriptions[stem] = TranscriptionSummary(count: self.score?.notes.count ?? 0, file: "notes-\(stem).json")
            self.loadScore()
        }
    }
    func saveNotes() {
        guard let p = project, let score else { return }
        do {
            for n in score.notes { guard n.end > n.start, n.start >= 0, n.end <= p.duration, (0...127).contains(n.pitch) else { error = "Проверьте время и высоту нот"; return } }
            let notes = try encodeObject(score.notes)
            task("edit_notes", ["project_id":p.id,"stem":score.stem,"changes":["notes":notes,"tuning":tuning,"capo":capo]]) { [weak self] value in
                self?.score = try decode(Score.self, value); self?.notesDirty = false; self?.loadScore()
            }
        } catch { self.error = error.localizedDescription }
    }
    func retab() {
        guard !notesDirty else { error = "Сначала сохраните правки"; return }
        guard let p = project, let score else { return }
        task("edit_notes", ["project_id":p.id,"stem":score.stem,"changes":["tuning":tuning,"capo":capo]]) { [weak self] value in self?.score = try decode(Score.self, value); self?.loadScore() }
    }
    func updateNote(_ id: String, _ change: (inout NoteEvent) -> Void) {
        guard let index = score?.notes.firstIndex(where: { $0.id == id }) else { return }
        change(&score!.notes[index]); notesDirty = true
    }
    func updateFingering(_ id: String, string: Int?, fret: Int?) {
        guard let score else { return }
        updateNote(id) { n in
            n.string = string; n.fret = fret
            if let string, let fret, (1...score.tuning.count).contains(string), (0...36).contains(fret) {
                n.pitch = score.tuning[score.tuning.count-string] + score.capo + fret; n.locked = true
            }
        }
    }
    func addNote() {
        guard let p = project, score != nil else { return }
        let id = UUID().uuidString; let start = min(position, max(0, p.duration - 0.1))
        score?.notes.append(NoteEvent(id:id,start:start,end:min(start+0.3,p.duration),pitch:64,velocity:90,locked:false,string:nil,fret:nil))
        score?.notes.sort { $0.start < $1.start }; selectedNote = id; notesDirty = true; editorExpanded = true
    }
    func removeNote(_ id: String) { score?.notes.removeAll { $0.id == id }; notesDirty = true }
    func focusNote(_ note: NoteEvent) { selectedNote = note.id; editorExpanded = true; seek(note.start) }
    func deleteProject(_ id: String) {
        guard !busy else { return }
        let alert = NSAlert(); alert.messageText = "Удалить локальный проект?"; alert.informativeText = "Его копия аудио, партии и правки будут удалены. Исходный загруженный файл останется на месте."
        alert.addButton(withTitle: "Удалить"); alert.addButton(withTitle: "Отмена")
        guard alert.runModal() == .alertFirstButtonReturn else { return }
        task("delete", ["project_id":id]) { [weak self] _ in
            guard let self else { return }
            if self.project?.id == id { self.player.stop(); self.project = nil; self.selectedID = nil; self.score = nil; self.engraving = nil; self.practice=nil; self.position = 0; self.playing = false; self.notesDirty = false }
        }
    }
    func exportMix(_ format: String, loopOnly: Bool) {
        guard let p = project else { return }
        if loopOnly && p.settings.loop_b <= p.settings.loop_a { error = "Сначала задайте фрагмент A–B"; return }
        var muted = Set(p.settings.muted)
        if !solo.isEmpty { for stem in p.stems where !solo.contains(stem.id) { muted.insert(stem.id) } }
        task("export", ["project_id":p.id,"gains":p.settings.gains,"muted":Array(muted),"format":format,
                        "start":loopOnly ? p.settings.loop_a : 0,"end":loopOnly ? p.settings.loop_b : 0]) { [weak self] value in
            if let value = value as? [String:Any], let path = value["path"] as? String { self?.saveFile(URL(fileURLWithPath:path)) }
        }
    }
    func exportScore(_ format: String) {
        guard !notesDirty else { error = "Сохраните правки перед экспортом"; return }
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
        } catch { try? FileManager.default.removeItem(at:temporary); self.error = "Не удалось сохранить файл: \(error.localizedDescription)" }
    }
    func printScore() {
        prepareEngraving { [weak self] in self?.printPreparedScore() }
    }
    private func prepareEngraving(_ completion: @escaping ()->Void) {
        guard !notesDirty, let p=project, practice != nil else { error="Сохраните правки перед экспортом"; return }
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
