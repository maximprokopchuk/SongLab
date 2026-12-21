// Offscreen rendering only. No window, app event loop, worker, installation or playback.
import AppKit
import SwiftUI

@main struct PracticePreview {
    static func main() throws {
        NSApplication.shared.setActivationPolicy(.prohibited)
        NSApplication.shared.appearance=NSAppearance(named:.darkAqua)
        let document=try JSONDecoder().decode(PracticeDocument.self,from:Data(contentsOf:URL(fileURLWithPath:CommandLine.arguments[1])))
        let width=Double(CommandLine.arguments[3]) ?? 1220, height=Double(CommandLine.arguments[4]) ?? 850
        let model=AppModel(preview:document)
        if CommandLine.arguments.count>5 { model.scoreStem=CommandLine.arguments[5] }
        model.pendingSpeed = document.project.settings.tempo * 100
        model.pendingPitch = document.project.settings.semitones
        if CommandLine.arguments.contains("--mixer") { model.tab = "mixer" }
        let content: AnyView
        if CommandLine.arguments.contains("--sync") { content=AnyView(SyncSheet(model:model,isPresented:.constant(true))) }
        else if CommandLine.arguments.contains("--full") { content=AnyView(MainView(model:model).tint(accent)) }
        else { content=AnyView(NativeScorePanel(model:model)) }
        let view=NSHostingView(rootView:content.frame(width:width,height:height).background(Color(nsColor:.windowBackgroundColor)).preferredColorScheme(.dark))
        view.appearance=NSAppearance(named:.darkAqua)
        view.frame=CGRect(x:0,y:0,width:width,height:height)
        view.layoutSubtreeIfNeeded()
        RunLoop.current.run(until:Date().addingTimeInterval(0.25))
        view.layoutSubtreeIfNeeded()
        guard let rep=view.bitmapImageRepForCachingDisplay(in:view.bounds) else { fatalError("Cannot render native score view") }
        view.cacheDisplay(in:view.bounds,to:rep)
        guard let png=rep.representation(using:.png,properties:[:]) else { fatalError("Cannot encode preview") }
        try png.write(to:URL(fileURLWithPath:CommandLine.arguments[2]))
        print("Rendered actual native score panel offscreen at",width,height)
    }
}
