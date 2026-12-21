import SwiftUI

struct NativeScorePanel: View {
    @ObservedObject var model: AppModel
    @State private var mode="tabs"
    @State private var zoom=1.0
    @State private var follow=true
    @State private var jump=1
    @State private var token=0
    @State private var sync=false
    var body: some View {
        VStack(spacing:0) {
            HStack(spacing:12) {
                Picker(uiText("Part", "Партия"),selection:$model.scoreStem) {
                    Text(uiText("All parts", "Все партии")).tag("all")
                    ForEach(model.practice?.parts ?? []) { Text($0.displayName).tag($0.stem) }
                }.labelsHidden().frame(maxWidth:230)
                Picker(uiText("View", "Вид"),selection:$mode) { Text(uiText("Tabs", "Табы")).tag("tabs"); Text(uiText("Notes + tabs", "Ноты + табы")).tag("both"); Text(uiText("Notes", "Ноты")).tag("notes") }.labelsHidden().pickerStyle(.segmented).frame(maxWidth:270)
                Spacer(minLength:0)
                Menu(uiText("Backing", "Минус")) { Button(uiText("No guitar", "Без гитары")) { model.preset("guitar") }; Button(uiText("No vocals", "Без вокала")) { model.preset("vocals") }; Button(uiText("All instruments", "Все инструменты")) { model.preset(nil) }; Toggle(uiText("Full mix", "Полный микс"),isOn:Binding(get:{model.original},set:model.setOriginal)) }
                Button(model.practice == nil ? uiText("Import MusicXML…", "Импорт MusicXML…"):uiText("Replace MusicXML…", "Заменить MusicXML…"),action:model.chooseScore)
                Menu { Button("MusicXML") { model.exportScore("musicxml") }; Button("MIDI") { model.exportScore("mid") }; Button("PDF…",action:model.exportPDF); Button(uiText("Print…", "Печать…"),action:model.printScore) } label: { Image(systemName:"square.and.arrow.up") }.disabled(model.practice == nil)
            }.padding(14).disabled(model.busy)
            if let doc=model.practice, !doc.parts.isEmpty {
                HStack(spacing:12) {
                    Text(uiText("\(doc.parts.count) parts · \(doc.bars?.count ?? 0) bars", "\(doc.parts.count) партий · \(doc.bars?.count ?? 0) тактов")).font(.caption).foregroundStyle(.secondary)
                    Button(uiText("Sync…", "Синхронизация…")) { sync=true }
                    Toggle(uiText("Follow", "Следить"),isOn:$follow).toggleStyle(.checkbox)
                    Spacer(minLength:0)
                    Text(uiText("Zoom", "Масштаб")).font(.caption)
                    Slider(value:$zoom,in:0.85...1.4,step:0.05).frame(width:90)
                    Stepper(uiText("Bar \(jump)", "Такт \(jump)"),value:$jump,in:1...max(1,model.totalBars)).fixedSize()
                    Button("→") { token+=1; if let bars=doc.bars,bars.indices.contains(jump-1) { model.seek(bars[jump-1].audio_start) } }
                }.font(.caption).padding(.horizontal,14).padding(.bottom,12)
                if model.pendingPitch != 0 {
                    Text(uiText("Tabs keep the original fret numbers. The tuning on the left shifts by \(String(format:"%+d",model.pendingPitch)) semitones.", "Табы сохраняют исходные лады. Строй всех струн изменён на \(String(format:"%+d",model.pendingPitch)) полутонов; он указан слева от табулатуры.")).font(.caption).foregroundStyle(accent).padding(.bottom,8)
                }
                Divider()
                NativePracticeView(document:doc,selected:model.scoreStem,mode:mode,zoom:zoom,position:model.position,playing:model.playing,follow:follow,jumpBar:jump,jumpToken:token,onSeek:model.seek,onEdit:{_,_ in},onManualScroll:{follow=false})
                HStack { Text(doc.source_name ?? "MusicXML"); Spacer(); Text(uiText("Space to play · [ / ] for speed ±5% · ⌥[ / ⌥] for ±1%", "Пробел — играть · [ / ] — темп ±5% · ⌥[ / ⌥] — ±1%")) }.font(.caption2).foregroundStyle(.secondary).padding(10)
            } else {
                Spacer()
                Image(systemName:"music.note.list").font(.system(size:42)).foregroundStyle(accent)
                Text(uiText("Add a MusicXML score", "Добавьте партитуру MusicXML")).font(.title2).padding(.top,12)
                Text(uiText("The file supplies the notes, tabs, individual parts and techniques.\nUse Sync to align the score with your recording.", "Ноты, табулатура, отдельные партии и приёмы берутся из файла.\nСовместите партитуру с записью в окне синхронизации.")).multilineTextAlignment(.center).foregroundStyle(.secondary).padding(10)
                Button(uiText("Choose MusicXML / MXL…", "Выбрать MusicXML / MXL…"),action:model.chooseScore).buttonStyle(.borderedProminent)
                Spacer()
            }
        }.sheet(isPresented:$sync) { SyncSheet(model:model,isPresented:$sync) }
    }
}

struct SyncSheet: View {
    @ObservedObject var model: AppModel
    @Binding var isPresented: Bool
    @State private var anchors:[SyncAnchor]=[]
    @State private var initial=true
    @State private var saved=false
    @State private var bar=1
    @State private var beat=1.0
    private var bars:[ScoreBar] { model.practice?.bars ?? [] }
    var body: some View {
        VStack(alignment:.leading,spacing:16) {
            HStack { Text(uiText("Align score and recording", "Совместить ноты и запись")).font(.title2); Spacer(); Button(uiText("Close", "Закрыть")) { isPresented=false } }
            Text(uiText("Find the same moment in the recording and score. Enter the bar and beat, then add a point. Use two points for offset and tempo, and more for tempo changes.", "Найдите один и тот же момент в записи и в нотах. Укажите такт и долю, затем добавьте точку. Две точки компенсируют смещение и разницу темпа; дополнительные — изменения внутри песни.")).font(.callout).foregroundStyle(.secondary)
            HStack {
                Button(model.playing ? uiText("Pause", "Пауза"):uiText("Play", "Играть"),action:model.togglePlay).disabled(model.busy)
                Text(clockText(model.position)).monospacedDigit()
                Slider(value:Binding(get:{model.position},set:model.seek),in:0...max(0.01,model.project?.duration ?? 1))
                TextField(uiText("Seconds", "Секунды"),value:Binding(get:{model.position},set:model.seek),format:.number.precision(.fractionLength(3))).frame(width:90).textFieldStyle(.roundedBorder)
            }
            HStack {
                Stepper(uiText("Bar \(bar)", "Такт \(bar)"),value:$bar,in:1...max(1,bars.count)).fixedSize()
                TextField(uiText("Beat", "Доля"),value:$beat,format:.number.precision(.fractionLength(2))).frame(width:90).textFieldStyle(.roundedBorder)
                Button(uiText("Add point here", "Добавить точку здесь")) { add() }.disabled(!validBeat)
            }
            Text(uiText("Beat 1 starts the bar. In compound time, the beat follows the time signature denominator.", "Доля 1 — начало такта. В составном размере доля соответствует знаменателю размера.")).font(.caption).foregroundStyle(.secondary)
            ScrollView {
                VStack(spacing:8) { ForEach(anchors) { anchor in
                    HStack {
                        Text(label(anchor.score)).frame(width:180,alignment:.leading)
                        Text("→").foregroundStyle(.secondary)
                        TextField(uiText("Audio, s", "Аудио, с"),value:Binding(get:{anchors.first(where: { $0.score == anchor.score })?.audio ?? anchor.audio},set:{value in if let i=anchors.firstIndex(where: { $0.score == anchor.score }) { anchors[i].audio=value } }),format:.number.precision(.fractionLength(3))).textFieldStyle(.roundedBorder).frame(width:120)
                        Spacer(); Button { anchors.removeAll { $0.score == anchor.score } } label: { Image(systemName:"trash") }
                    }
                } }
            }.frame(height:180)
            HStack {
                Text(uiText("Shift all points", "Сдвиг всех точек"))
                Button(uiText("−50 ms", "−50 мс")) { shift(-0.05) }; Button(uiText("+50 ms", "+50 мс")) { shift(0.05) }
                Spacer(); Button(uiText("Fit recording", "По длине записи")) { reset() }
            }.font(.caption)
            Text(uiText("Points must increase in both the score and the recording. Check the beginning, middle and end for differences in the arrangement.", "Точки должны идти по порядку и по нотам, и по времени записи. После импорта проверьте начало, середину и конец: версия записи может отличаться от партитуры.")).font(.caption).foregroundStyle(.secondary)
            HStack { if saved { Text(uiText("Sync saved", "Синхронизация сохранена")).font(.caption).foregroundStyle(.green) }; Spacer(); Button(uiText("Apply sync", "Применить синхронизацию")) { model.synchronize(anchors); saved=false }.buttonStyle(.borderedProminent).disabled(model.busy || !validAnchors) }
        }.padding(24).frame(width:650).onAppear { anchors=model.practice?.sync?.anchors ?? []; initial=model.practice?.sync?.method != "manual"; if anchors.isEmpty { reset() } }.onChange(of:model.practice?.id) { _,_ in saved=true }
    }
    private var validBeat: Bool { guard bars.indices.contains(bar-1) else { return false }; return beat>=1 && (beat-1)*4/Double(bars[bar-1].beat_type)<bars[bar-1].length }
    private var validAnchors: Bool { anchors.count>=2 && zip(anchors,anchors.dropFirst()).allSatisfy { a,b in b.score>a.score && b.audio>a.audio && (b.audio-a.audio)/(b.score-a.score)>=0.2 && (b.audio-a.audio)/(b.score-a.score)<=5 } }
    private func add() {
        guard validBeat else { return }; let b=bars[bar-1]
        let t=b.scoreTime((beat-1)*4/Double(b.beat_type))
        if initial { anchors=[]; initial=false }; saved=false
        anchors.removeAll { abs($0.score-t)<0.001 }; anchors.append(SyncAnchor(score:t,audio:model.position)); anchors.sort { $0.score<$1.score }
    }
    private func label(_ time: Double) -> String {
        guard let b=bars.last(where: { $0.start<=time+0.001 }) else { return String(format:uiText("%.2f s into score", "%.2f с нот"),time) }
        let beat=1+(time-b.start)/max(0.001,b.end-b.start)*b.length*Double(b.beat_type)/4
        return uiText("Bar \(b.index+1) · beat \(String(format:"%.2f",beat))", "Такт \(b.index+1) · доля \(String(format:"%.2f",beat))")
    }
    private func shift(_ delta: Double) { for i in anchors.indices { anchors[i].audio+=delta } }
    private func reset() { initial=true; saved=false; anchors=[SyncAnchor(score:0,audio:0),SyncAnchor(score:model.practice?.score_duration ?? 1,audio:model.project?.duration ?? 1)] }
}
