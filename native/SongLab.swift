import SwiftUI
import AppKit

final class SongLabDelegate: NSObject, NSApplicationDelegate {
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ notification: Notification) { WorkerBridge.shared.stop() }
}

@main struct SongLabApp: App {
    @NSApplicationDelegateAdaptor(SongLabDelegate.self) var delegate
    @StateObject private var model = AppModel()
    @AppStorage(AppLanguage.key) private var language = "en"
    @State private var showAbout = false
    var body: some Scene {
        WindowGroup("SongLab") {
            MainView(model:model).id(language).frame(minWidth:1000,minHeight:720).tint(accent).preferredColorScheme(.dark)
                .sheet(isPresented:$showAbout) {
                    VStack(alignment:.leading,spacing:20) {
                        HStack(spacing:14) { Image(systemName:"waveform").font(.system(size:36)).foregroundStyle(accent); VStack(alignment:.leading,spacing:4) { Text("SongLab").font(.largeTitle).fontWeight(.semibold); Text("0.2.1 Beta 1 · macOS").foregroundStyle(.secondary) } }
                        Text(uiText("Your song. Your mix.", "Твоя песня. Твой микс.")).font(.title3)
                        Divider()
                        Text(uiText("SwiftUI and AppKit with AVAudioEngine playback.\nStem separation by Demucs htdemucs_6s.\nImport MusicXML / MXL for notation and tabs.\nPDF and notation glyphs by Verovio (LGPL-3.0).", "Нативный интерфейс SwiftUI/AppKit и звук AVAudioEngine.\nРазделение — Demucs htdemucs_6s.\nНоты и табы — импорт MusicXML / MXL.\nPDF и музыкальные символы — Verovio (LGPL-3.0).")).lineSpacing(7)
                        Text(uiText("Audio processing runs on your Mac without API keys or a subscription. MusicXML retains the original parts and techniques. Use sync points to align playback.", "Разделение работает локально. Ключи API и подписка не нужны. MusicXML сохраняет авторские партии и приёмы. Синхронизация — по контрольным точкам.")).font(.caption).foregroundStyle(.secondary)
                        HStack { Button(uiText("Projects folder", "Папка проектов"),action:model.openData); Spacer(); Button(uiText("Ready", "Готово")) { showAbout = false }.keyboardShortcut(.defaultAction) }
                    }.padding(30).frame(width:480)
                }
        }
        .defaultSize(width:1220,height:850)
        .windowToolbarStyle(.unifiedCompact)
        .commands {
            CommandGroup(replacing:.appInfo) { Button(uiText("About SongLab", "О SongLab")) { showAbout = true } }
            CommandGroup(after:.newItem) {
                Button(uiText("Add song…", "Добавить песню…")) { model.showImport = true }.keyboardShortcut("o").disabled(model.busy || !model.ready)
                Button(uiText("Import MusicXML…", "Импорт MusicXML…"),action:model.chooseScore).keyboardShortcut("o",modifiers:[.command,.shift]).disabled(model.project == nil || model.busy)
                Button(uiText("Try the demo", "Попробовать демо"),action:model.demo).disabled(model.busy || !model.ready)
                Divider(); Button(uiText("Projects folder", "Папка проектов"),action:model.openData)
            }
            CommandMenu(uiText("Language", "Язык")) {
                Picker(uiText("Language", "Язык"), selection: $language) {
                    Text("English").tag("en")
                    Text("Русский").tag("ru")
                }
            }
            CommandMenu(uiText("Playback", "Воспроизведение")) {
                Button(model.playing ? uiText("Pause", "Пауза"):uiText("Play", "Играть"),action:model.togglePlay).keyboardShortcut(.space,modifiers:[]).disabled(model.busy || model.project == nil)
                Button(uiText("Go to start", "В начало")) { model.seek(0) }.disabled(model.project == nil)
                Divider()
                Button(uiText("Slow down by 5%", "Медленнее на 5%")) { model.changeSpeed(-5) }.keyboardShortcut("[",modifiers:[])
                Button(uiText("Speed up by 5%", "Быстрее на 5%")) { model.changeSpeed(5) }.keyboardShortcut("]",modifiers:[])
                Button(uiText("Slow down by 1%", "Медленнее на 1%")) { model.changeSpeed(-1) }.keyboardShortcut("[",modifiers:[.option])
                Button(uiText("Speed up by 1%", "Быстрее на 1%")) { model.changeSpeed(1) }.keyboardShortcut("]",modifiers:[.option])
                Button(uiText("Original speed", "Исходный темп")) { model.setSpeed(100) }.keyboardShortcut("0",modifiers:[.command])
                Divider(); Button(uiText("Score PDF / Print…", "Ноты: PDF / Печать…"),action:model.printScore).keyboardShortcut("p").disabled(model.practice == nil)
            }
        }
    }
}
