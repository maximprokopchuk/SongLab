import SwiftUI
import AppKit

final class SongLabDelegate: NSObject, NSApplicationDelegate {
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ notification: Notification) { WorkerBridge.shared.stop() }
}

@main struct SongLabApp: App {
    @NSApplicationDelegateAdaptor(SongLabDelegate.self) var delegate
    @StateObject private var model = AppModel()
    @State private var showAbout = false
    var body: some Scene {
        WindowGroup("SongLab") {
            MainView(model:model).frame(minWidth:1000,minHeight:720).tint(accent).preferredColorScheme(.dark)
                .sheet(isPresented:$showAbout) {
                    VStack(alignment:.leading,spacing:20) {
                        HStack(spacing:14) { Image(systemName:"waveform").font(.system(size:36)).foregroundStyle(accent); VStack(alignment:.leading,spacing:4) { Text("SongLab").font(.largeTitle).fontWeight(.semibold); Text("0.2.0 Beta 1 · macOS").foregroundStyle(.secondary) } }
                        Text("Твоя песня. Твой микс.").font(.title3)
                        Divider()
                        Text("Нативный интерфейс SwiftUI/AppKit и звук AVAudioEngine.\nРазделение — Demucs htdemucs_6s.\nНоты и табы — импорт MusicXML / MXL.\nPDF и музыкальные символы — Verovio (LGPL-3.0).").lineSpacing(7)
                        Text("Разделение работает локально. Ключи API и подписка не нужны. MusicXML сохраняет авторские партии и приёмы. Синхронизация — по контрольным точкам.").font(.caption).foregroundStyle(.secondary)
                        HStack { Button("Папка проектов",action:model.openData); Spacer(); Button("Готово") { showAbout = false }.keyboardShortcut(.defaultAction) }
                    }.padding(30).frame(width:480)
                }
        }
        .defaultSize(width:1220,height:850)
        .windowToolbarStyle(.unifiedCompact)
        .commands {
            CommandGroup(replacing:.appInfo) { Button("О SongLab") { showAbout = true } }
            CommandGroup(after:.newItem) {
                Button("Добавить песню…") { model.showImport = true }.keyboardShortcut("o").disabled(model.busy || !model.ready)
                Button("Импорт MusicXML…",action:model.chooseScore).keyboardShortcut("o",modifiers:[.command,.shift]).disabled(model.project == nil || model.busy)
                Button("Попробовать демо",action:model.demo).disabled(model.busy || !model.ready)
                Divider(); Button("Папка проектов",action:model.openData)
            }
            CommandMenu("Воспроизведение") {
                Button(model.playing ? "Пауза":"Играть",action:model.togglePlay).keyboardShortcut(.space,modifiers:[]).disabled(model.busy || model.project == nil)
                Button("В начало") { model.seek(0) }.disabled(model.project == nil)
                Divider()
                Button("Медленнее на 5%") { model.changeSpeed(-5) }.keyboardShortcut("[",modifiers:[])
                Button("Быстрее на 5%") { model.changeSpeed(5) }.keyboardShortcut("]",modifiers:[])
                Button("Медленнее на 1%") { model.changeSpeed(-1) }.keyboardShortcut("[",modifiers:[.option])
                Button("Быстрее на 1%") { model.changeSpeed(1) }.keyboardShortcut("]",modifiers:[.option])
                Button("Исходный темп") { model.setSpeed(100) }.keyboardShortcut("0",modifiers:[.command])
                Divider(); Button("Ноты: PDF / Печать…",action:model.printScore).keyboardShortcut("p").disabled(model.practice == nil)
            }
        }
    }
}
