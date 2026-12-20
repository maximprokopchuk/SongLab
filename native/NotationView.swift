import SwiftUI

struct NotationBar: View {
    let score: Score
    let bar: Int
    let bpm: Double
    var onNote: ((NoteEvent) -> Void)?
    @State private var measuredWidth = 340.0
    private var events: [NoteEvent] { score.notes.filter { Int(floor(($0.start*bpm/60*4).rounded()/16)) == bar } }
    private func diatonic(_ midi: Int) -> Int { let step = [0,0,1,1,2,3,3,4,4,5,5,6][(midi%12+12)%12]; return (midi/12-1)*7+step }
    var body: some View {
        Canvas { context, size in
            let ink = Color(red:0.16,green:0.18,blue:0.14)
            let line = Color(red:0.57,green:0.60,blue:0.52)
            let width = Double(size.width), left = 51.0, right = width-18
            func stroke(_ a: CGPoint, _ b: CGPoint, _ weight: Double = 0.8) {
                var path = Path(); path.move(to:a); path.addLine(to:b)
                context.stroke(path, with:.color(line), lineWidth:weight)
            }
            func text(_ value: String, _ x: Double, _ y: Double, _ font: Double = 12, _ color: Color? = nil) {
                context.draw(Text(value).font(.system(size:font)).foregroundColor(color ?? ink), at:CGPoint(x:x,y:y))
            }
            text("\(bar+1) · \(clockText(Double(bar)*240/bpm))",47,13,9,.secondary)
            for i in 0..<5 { stroke(CGPoint(x:12,y:45+Double(i)*10),CGPoint(x:right,y:45+Double(i)*10)) }
            let bass = score.stem == "bass"
            text(bass ? "𝄢" : "𝄞",29,68,bass ? 31 : 43)
            if score.stem == "guitar" { text("8",29,103,10) }
            if bar == 0 { text("4",44,62,15); text("4",44,78,15) }
            stroke(CGPoint(x:right,y:45),CGPoint(x:right,y:85),1)
            let strings = score.tuning.count, tabTop = 153.0
            for s in 0..<strings { stroke(CGPoint(x:12,y:tabTop+Double(s)*12),CGPoint(x:right,y:tabTop+Double(s)*12)) }
            text("T",27,tabTop+8,15); text("A",27,tabTop+23,15); text("B",27,tabTop+38,15)
            stroke(CGPoint(x:right,y:tabTop),CGPoint(x:right,y:tabTop+Double(strings-1)*12),1)
            let xFor: (NoteEvent) -> Double = { note in
                let beat = (note.start*bpm/60*4).rounded()/4-Double(bar)*4
                return left+max(0,min(4,beat))/4*(right-left-10)
            }
            // Quarter rests in otherwise empty beats; exact event timing remains editable below.
            for beat in 0..<4 {
                let occupied = events.contains { n in let start = n.start*bpm/60-Double(bar)*4; let end = n.end*bpm/60-Double(bar)*4; return start < Double(beat+1) && end > Double(beat) }
                if !occupied { text("𝄽",left+(Double(beat)+0.4)/4*(right-left-10),68,20) }
            }
            for event in events {
                let x = xFor(event)
                let pitch = event.pitch + (score.stem == "guitar" ? 12 : 0)
                let reference = bass ? diatonic(43) : diatonic(64)
                let rawY = 85-Double(diatonic(pitch)-reference)*5
                let y = max(24,min(129,rawY))
                if y > 85 { var ledger = 95.0; while ledger <= y+1 { stroke(CGPoint(x:x-8,y:ledger),CGPoint(x:x+8,y:ledger)); ledger += 10 } }
                if y < 45 { var ledger = 35.0; while ledger >= y-1 { stroke(CGPoint(x:x-8,y:ledger),CGPoint(x:x+8,y:ledger)); ledger -= 10 } }
                let beats = max(0.25,((event.end-event.start)*bpm/60*4).rounded()/4)
                let head = Path(ellipseIn:CGRect(x:x-5.5,y:y-3.6,width:11,height:7.2))
                if beats >= 2 { context.stroke(head,with:.color(ink),lineWidth:1.6) } else { context.fill(head,with:.color(ink)) }
                if beats < 4 {
                    var stem = Path(); stem.move(to:CGPoint(x:x+5,y:y)); stem.addLine(to:CGPoint(x:x+5,y:y-29))
                    context.stroke(stem,with:.color(ink),lineWidth:1)
                    let flags = beats <= 0.25 ? 2 : (beats <= 0.5 ? 1 : 0)
                    for flag in 0..<flags {
                        let top = y-29+Double(flag)*7
                        var path = Path(); path.move(to:CGPoint(x:x+5,y:top)); path.addQuadCurve(to:CGPoint(x:x+12,y:top+17),control:CGPoint(x:x+20,y:top+8))
                        context.stroke(path,with:.color(ink),lineWidth:1.5)
                    }
                }
                if [1,3,6,8,10].contains((pitch%12+12)%12) { text("♯",x-11,y,16) }
                if rawY != y { text(noteName(pitch),x,y+13,8) }
                if let string = event.string, let fret = event.fret, (1...strings).contains(string) {
                    let ty = tabTop+Double(string-1)*12
                    context.fill(Path(CGRect(x:x-8,y:ty-6,width:16,height:12)),with:.color(Color(red:0.96,green:0.95,blue:0.90)))
                    text(String(fret),x,ty,11)
                }
            }
        }
        .frame(height:245)
        .background(Color(red:0.96,green:0.95,blue:0.90))
        .contentShape(Rectangle())
        .background(GeometryReader { geometry in Color.clear.onAppear { measuredWidth = Double(geometry.size.width) }.onChange(of:geometry.size.width) { _,width in measuredWidth = Double(width) } })
        .gesture(SpatialTapGesture().onEnded { tap in
            // Each bar's event list remains fully accessible in the native note table.
            guard !events.isEmpty else { return }
            let fraction: Double = max(0,min(1,(Double(tap.location.x)-51)/max(1,measuredWidth-79)))
            let target = (Double(bar)*4+fraction*4)*60/bpm
            if let closest = events.min(by: { abs($0.start-target)<abs($1.start-target) }) { onNote?(closest) }
        })
        .accessibilityLabel("Такт \(bar+1), \(events.count) нот")
    }
}

struct PrintScoreView: View {
    let score: Score
    let project: Project
    var bars: Int { max(1,Int(ceil((score.notes.map(\.end).max() ?? 0)*(project.analysis.bpm ?? 120)/240))) }
    var body: some View {
        VStack(alignment:.leading,spacing:0) {
            VStack(alignment:.leading,spacing:8) {
                Text(project.title).font(.system(size:24,weight:.semibold))
                Text("SongLab · \(stemNames[score.stem] ?? score.stem) · \(project.keyName()) · \(Int((project.analysis.bpm ?? 120)*project.settings.tempo)) BPM")
                    .font(.system(size:11))
                Text("Автоматический черновик · 4/4 · сетка 1/16 · капо \(score.capo)").font(.system(size:10)).foregroundStyle(.secondary)
            }.padding(.horizontal,15).frame(height:105)
            ForEach(0..<Int(ceil(Double(bars)/2)),id:\.self) { row in
                HStack(spacing:8) {
                    ForEach(row*2..<min(bars,row*2+2),id:\.self) { bar in NotationBar(score:score,bar:bar,bpm:project.analysis.bpm ?? 120) }
                    if row*2+1 >= bars { Color.clear.frame(height:245) }
                }
            }
        }.background(Color.white).foregroundStyle(Color.black)
    }
}

struct NativeScorePanel: View {
    @ObservedObject var model: AppModel
    var body: some View {
        VStack(alignment:.leading,spacing:18) {
            HStack(alignment:.bottom,spacing:16) {
                VStack(alignment:.leading,spacing:7) {
                    Text("ИНСТРУМЕНТ").font(.caption2).foregroundStyle(.secondary)
                    Picker("Инструмент",selection:$model.scoreStem) { ForEach(["guitar","vocals","bass","piano","other","original"],id:\.self) { Text(stemNames[$0] ?? $0).tag($0) } }.labelsHidden().frame(width:135)
                        .onChange(of:model.scoreStem) { _,new in
                            if model.notesDirty {
                                if let actual = model.score?.stem, new != actual { model.scoreStem = actual; model.error = "Сохраните правки перед сменой партии" }
                            } else { model.scorePage = 0; model.loadScore() }
                        }
                }
                VStack(alignment:.leading,spacing:7) {
                    Text("СТРОЙ").font(.caption2).foregroundStyle(.secondary)
                    Picker("Строй",selection:$model.tuningID) { ForEach(tunings) { Text($0.name).tag($0.id) } }.labelsHidden().frame(width:215)
                }
                VStack(alignment:.leading,spacing:7) {
                    Text("КАПО").font(.caption2).foregroundStyle(.secondary)
                    Stepper("\(model.capo)",value:$model.capo,in:0...12).frame(width:75)
                }
                Spacer()
                Button("Распознать ноты",action:model.transcribe).buttonStyle(.borderedProminent)
            }
            HStack(spacing:20) {
                Toggle("Только A–B",isOn:$model.transcribeLoop).toggleStyle(.checkbox)
                HStack { Text("Порог").foregroundStyle(.secondary); Slider(value:$model.sensitivity,in:0.2...0.8,step:0.05).frame(width:90) }.help("Ниже — больше нот, выше — меньше ложных срабатываний")
                Spacer()
                Button("Перестроить аппликатуру",action:model.retab).disabled(model.score == nil)
            }.font(.caption)
            Divider()
            if let score = model.score, !score.notes.isEmpty, let p = model.project {
                HStack {
                    VStack(alignment:.leading,spacing:6) {
                        Text("\(score.notes.count) нот · \(stemNames[score.stem] ?? score.stem)").font(.headline)
                        Text("Черновик · 4/4 · ритм округляется до 1/16").font(.caption).foregroundStyle(.secondary)
                    }
                    Spacer()
                    Menu("Экспорт нот") {
                        Button("MIDI") { model.exportScore("mid") }
                        Button("MusicXML") { model.exportScore("musicxml") }
                        Button("Табы TXT") { model.exportScore("txt") }
                        Button("JSON") { model.exportScore("json") }
                        Divider(); Button("PDF / Печать…",action:model.printScore)
                    }.frame(width:150)
                }
                LazyVGrid(columns:[GridItem(.adaptive(minimum:300),spacing:8)],spacing:8) {
                    ForEach(model.scorePage*4..<max(model.scorePage*4,min(model.totalBars,model.scorePage*4+4)),id:\.self) { bar in
                        NotationBar(score:score,bar:bar,bpm:p.analysis.bpm ?? 120,onNote:model.focusNote).clipShape(RoundedRectangle(cornerRadius:7))
                    }
                }
                HStack {
                    Spacer(); Button { model.scorePage = max(0,model.scorePage-1) } label: { Image(systemName:"chevron.left") }.disabled(model.scorePage == 0)
                    Text("Такты \(model.scorePage*4+1)–\(min(model.totalBars,model.scorePage*4+4)) / \(model.totalBars)").font(.caption).foregroundStyle(.secondary)
                    Button { model.scorePage += 1 } label: { Image(systemName:"chevron.right") }.disabled((model.scorePage+1)*4 >= model.totalBars); Spacer()
                }
                DisclosureGroup(isExpanded:$model.editorExpanded) {
                    NativeNoteEditor(model:model).padding(.top,12)
                } label: { Text("Редактор нот").font(.headline) }
            } else {
                VStack(spacing:15) {
                    Image(systemName:"music.note.list").font(.system(size:42)).foregroundStyle(accent)
                    Text("Поймай каждую ноту").font(.title2)
                    Text("Выбери инструмент и запусти распознавание.\nРезультат можно исправить вручную и сохранить.").multilineTextAlignment(.center).foregroundStyle(.secondary)
                }.frame(maxWidth:.infinity).padding(.vertical,55)
                if model.score != nil {
                    NativeNoteEditor(model:model)
                }
            }
        }.disabled(model.busy).padding(.top,8)
    }
}

struct NativeNoteEditor: View {
    @ObservedObject var model: AppModel
    private func number(_ n: NoteEvent, _ field: String) -> Binding<Double> {
        Binding(get: { let value = model.score?.notes.first(where: { $0.id == n.id }) ?? n; return field == "start" ? value.start : value.end },
                set: { v in model.updateNote(n.id) { if field == "start" { $0.start = v } else { $0.end = v } } })
    }
    private func integer(_ n: NoteEvent, _ field: String) -> Binding<Int> {
        Binding(get: { let value = model.score?.notes.first(where: { $0.id == n.id }) ?? n; return field == "pitch" ? value.pitch : (field == "string" ? (value.string ?? 0) : (value.fret ?? -1)) },
                set: { value in
                    if field == "pitch" { model.updateNote(n.id) { $0.pitch = value; $0.locked = false } }
                    else if let current = model.score?.notes.first(where: { $0.id == n.id }) {
                        model.updateFingering(n.id,string:field == "string" ? (value > 0 ? value : nil) : current.string,
                                             fret:field == "fret" ? (value >= 0 ? value : nil) : current.fret)
                    }
                })
    }
    var body: some View {
        VStack(spacing:12) {
            HStack {
                Button("Добавить ноту",systemImage:"plus",action:model.addNote)
                Spacer()
                if model.notesDirty { Text("Есть несохранённые правки").font(.caption).foregroundStyle(accent) }
                Button("Сохранить правки",action:model.saveNotes).buttonStyle(.borderedProminent)
            }
            Table(model.score?.notes ?? [],selection:$model.selectedNote) {
                TableColumn("Начало, с") { n in TextField("Начало",value:number(n,"start"),format:.number.precision(.fractionLength(2))).textFieldStyle(.roundedBorder) }.width(min:75,ideal:90)
                TableColumn("Конец, с") { n in TextField("Конец",value:number(n,"end"),format:.number.precision(.fractionLength(2))).textFieldStyle(.roundedBorder) }.width(min:75,ideal:90)
                TableColumn("Нота / MIDI") { n in
                    HStack { Text(noteName(n.pitch)).font(.caption).frame(width:30); TextField("MIDI",value:integer(n,"pitch"),format:.number).textFieldStyle(.roundedBorder) }
                }.width(min:100,ideal:115)
                TableColumn("Струна") { n in TextField("Струна",value:integer(n,"string"),format:.number).textFieldStyle(.roundedBorder) }.width(min:50,ideal:65)
                TableColumn("Лад") { n in TextField("Лад",value:integer(n,"fret"),format:.number).textFieldStyle(.roundedBorder) }.width(min:50,ideal:65)
                TableColumn("") { n in HStack(spacing:8) {
                    Button { model.seek(n.start) } label: { Image(systemName:"playhead") }.help("Перейти к ноте")
                    Button { model.removeNote(n.id) } label: { Image(systemName:"trash") }.help("Удалить ноту")
                }.buttonStyle(.borderless) }.width(55)
            }.frame(height:300)
            Text("Струна 0 и лад −1 обозначают ноту без аппликатуры. Изменение струны/лада пересчитывает высоту по выбранному строю и капо.")
                .font(.caption).foregroundStyle(.secondary).frame(maxWidth:.infinity,alignment:.leading)
        }
    }
}
