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
                        HStack(spacing:14) { Image(systemName:"waveform").font(.system(size:36)).foregroundStyle(accent); VStack(alignment:.leading,spacing:4) { Text("SongLab").font(.largeTitle).fontWeight(.semibold); Text("0.1.0 Beta 2 · macOS").foregroundStyle(.secondary) } }
                        Text("Твоя песня. Твой микс.").font(.title3)
                        Divider()
                        Text("Нативный интерфейс SwiftUI/AppKit и звук AVAudioEngine.\nРазделение — Demucs htdemucs_6s.\nНоты — Spotify Basic Pitch через ONNX Runtime.").lineSpacing(7)
                        Text("Модели включены в установщик. Ключи API и подписка не нужны. Ноты, табы и тональность — автоматическая оценка с возможностью правки.").font(.caption).foregroundStyle(.secondary)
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
                Button("Попробовать демо",action:model.demo).disabled(model.busy || !model.ready)
                Divider(); Button("Папка проектов",action:model.openData)
            }
            CommandMenu("Воспроизведение") {
                Button(model.playing ? "Пауза":"Играть",action:model.togglePlay).keyboardShortcut(.space,modifiers:[]).disabled(model.busy || model.project == nil)
                Button("В начало") { model.seek(0) }.disabled(model.project == nil)
                Divider(); Button("Ноты: PDF / Печать…",action:model.printScore).keyboardShortcut("p").disabled(model.engraving == nil)
            }
        }
    }
}
