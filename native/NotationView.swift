import SwiftUI

struct NativeScorePanel: View {
    @ObservedObject var model: AppModel
    @State private var advanced=false
    @State private var zoom=1.0
    @State private var mode="tabs"
    @State private var follow=true
    @State private var requestedBar=1
    @State private var jumpToken=0
    private var stringed: Bool { ["guitar","bass"].contains(model.scoreStem) }
    private var tuningBinding: Binding<String> { model.scoreStem == "all" ? $model.batchTuningID:$model.tuningID }
    private var capoBinding: Binding<Int> { model.scoreStem == "all" ? $model.batchCapo:$model.capo }
    private var displayDocument: PracticeDocument? {
        guard var value=model.practice else { return nil }
        if let p=model.project { value.project=p }
        return value
    }
    var body: some View {
        VStack(spacing:0) {
            controls.padding(.horizontal,16).padding(.vertical,10)
            if advanced { options.padding(.horizontal,16).padding(.bottom,12) }
            Divider()
            if let document=displayDocument, document.parts.contains(where: { $0.ready }) {
                GeometryReader { geometry in
                    HStack(spacing:0) {
                        if geometry.size.width>850 { trackList(document).frame(width:164); Divider() }
                        VStack(spacing:0) {
                            HStack(spacing:12) {
                                Text("Такт").font(.caption).foregroundStyle(.secondary)
                                TextField("Такт",value:$requestedBar,format:.number).frame(width:42).textFieldStyle(.roundedBorder).onSubmit { jump(document) }
                                Button("Перейти") { jump(document) }.controlSize(.small)
                                if document.parts.contains(where: { $0.ready && !($0.model ?? "").hasPrefix("Dettato") }) {
                                    Button("Распознать новой моделью…") { model.transcribeAll(replace:true) }.controlSize(.small).disabled(model.busy)
                                } else if document.parts.contains(where: { !$0.ready || !$0.full }) {
                                    Button("Получить все партии") { model.transcribeAll() }.controlSize(.small).disabled(model.busy)
                                }
                                Spacer()
                                Text("\(max(1,Int(ceil(document.project.duration*(document.project.analysis.bpm ?? 120)/240)))) тактов · \(clockText(document.project.duration))").font(.caption).foregroundStyle(.secondary)
                            }.padding(.horizontal,14).padding(.vertical,8)
                            Divider()
                            if model.scoreStem == "all" || document.parts.contains(where: { $0.stem == model.scoreStem && $0.ready }) {
                                NativePracticeView(document:document,selected:model.scoreStem,mode:mode,zoom:CGFloat(zoom),position:model.position,playing:model.playing,
                                                   follow:follow,jumpBar:requestedBar,jumpToken:jumpToken,onSeek:model.seek,onEdit:model.editPracticeNote,onManualScroll:{ follow=false })
                                    .frame(maxWidth:.infinity,maxHeight:.infinity)
                            } else { emptyPart.frame(maxWidth:.infinity,maxHeight:.infinity) }
                        }
                    }
                }
                Divider()
                HStack {
                    Text("Щелчок — перейти · двойной — править · стрелки — по долям").font(.caption2).foregroundStyle(.secondary)
                    Spacer()
                    Text("Черновик · 4/4 · 1/16").font(.caption2).foregroundStyle(.secondary)
                }.padding(.horizontal,14).padding(.vertical,7)
            } else {
                emptyPart.frame(maxWidth:.infinity,maxHeight:.infinity)
            }
        }
        .sheet(isPresented:$model.editorExpanded) {
            VStack(alignment:.leading,spacing:16) {
                HStack { Text("Редактор · \(stemNames[model.score?.stem ?? ""] ?? "партия")").font(.headline); Spacer(); Button("Закрыть") { model.editorExpanded=false } }
                NativeNoteEditor(model:model)
            }.padding(22).frame(width:790,height:450)
        }
    }
    private var controls: some View {
        HStack(spacing:12) {
            Picker("Партия",selection:$model.scoreStem) {
                Text("Все партии").tag("all")
                ForEach(model.practice?.parts ?? [],id:\.stem) { part in Text(stemNames[part.stem] ?? part.stem).tag(part.stem) }
            }.labelsHidden().frame(width:150)
                .onChange(of:model.scoreStem) { old,new in
                    if model.notesDirty { let actual=model.score?.stem ?? old; if new != actual { model.scoreStem=actual; model.error="Сохраните правки перед сменой партии" } }
                    else if old != new { model.selectPracticePart() }
                }
            Picker("Вид",selection:$mode) { Text("Табы").tag("tabs"); Text("Ноты + табы").tag("both"); Text("Ноты").tag("notes") }.labelsHidden().frame(width:135)
            HStack(spacing:5) {
                Button { zoom=max(0.85,zoom-0.1) } label: { Image(systemName:"minus") }
                Text("\(Int((zoom*100).rounded()))%").font(.caption.monospacedDigit()).frame(width:36)
                Button { zoom=min(1.4,zoom+0.1) } label: { Image(systemName:"plus") }
            }.buttonStyle(.borderless)
            Toggle("Следовать",isOn:$follow).toggleStyle(.checkbox).font(.caption)
            Spacer(minLength:0)
            Menu {
                ForEach(model.practice?.parts ?? [],id:\.stem) { part in
                    Button("\(stemNames[part.stem] ?? part.stem) · \(model.project?.settings.muted.contains(part.stem) == true ? "Включить":"Выключить")") { model.mute(part.stem) }
                }
                Divider()
                Button("Получить все партии") { model.transcribeAll() }
                Button("Распознать всё заново…") { model.transcribeAll(replace:true) }
                if model.scoreStem != "all" { Button("Распознать выбранную партию…",action:model.transcribe) }
                Divider(); Button(advanced ? "Скрыть параметры":"Параметры распознавания") { advanced.toggle() }
                Button("Редактор нот…") { model.editorExpanded=true }.disabled(model.score == nil)
            } label: { Image(systemName:"slider.horizontal.3") }.menuStyle(.borderlessButton).frame(width:24)
            Menu {
                Button("MIDI") { model.exportScore("mid") }; Button("MusicXML") { model.exportScore("musicxml") }
                Button("PDF…",action:model.exportPDF); Button("Печать…",action:model.printScore)
                if model.scoreStem != "all" { Divider(); Button("Табы TXT") { model.exportScore("txt") }; Button("JSON") { model.exportScore("json") } }
            } label: { Image(systemName:"square.and.arrow.up") }.menuStyle(.borderlessButton).frame(width:24).disabled(model.practice == nil || model.notesDirty)
        }.disabled(model.busy)
    }
    private func trackList(_ document: PracticeDocument) -> some View {
        VStack(alignment:.leading,spacing:0) {
            Text("ПАРТИИ").font(.caption2.weight(.semibold)).foregroundStyle(.secondary).padding(14)
            ForEach(document.parts) { part in
                VStack(alignment:.leading,spacing:7) {
                    Button { if !model.notesDirty { model.scoreStem=part.stem } } label: {
                        HStack(spacing:7) { Image(systemName:stemIcons[part.stem] ?? "music.note").frame(width:16); Text(stemNames[part.stem] ?? part.stem).fontWeight(.medium); Spacer() }
                    }.buttonStyle(.plain).foregroundStyle(model.scoreStem == part.stem ? accent:Color.primary)
                    HStack(spacing:7) {
                        Text(part.ready ? "\(part.notes.count) нот\(part.full ? "":" · A–B")\((part.model ?? "").hasPrefix("Dettato") ? "":" · стар.")":"Не распознано").font(.caption2).foregroundStyle(.secondary)
                        Spacer()
                        Button("M") { model.mute(part.stem) }.foregroundStyle(model.project?.settings.muted.contains(part.stem) == true ? accent:Color.secondary)
                        Button("S") { model.soloStem(part.stem) }.foregroundStyle(model.solo.contains(part.stem) ? accent:Color.secondary)
                    }.font(.caption2.weight(.semibold)).buttonStyle(.borderless)
                }.padding(.horizontal,12).padding(.vertical,10).background(model.scoreStem == part.stem ? accent.opacity(0.09):Color.clear)
                Divider().opacity(0.4)
            }
            Spacer(minLength:10)
            Button("Получить все партии") { model.transcribeAll() }.controlSize(.small).padding(10).disabled(model.busy)
            Text("Верстка символов: Verovio · LGPLv3").font(.system(size:8)).foregroundStyle(.tertiary).padding(10)
        }.frame(maxHeight:.infinity).background(Color(nsColor:.controlBackgroundColor))
    }
    private var options: some View {
        VStack(alignment:.leading,spacing:10) {
        HStack(spacing:12) {
            Picker("Строй",selection:tuningBinding) { ForEach(tunings) { Text($0.name).tag($0.id) } }.frame(width:270)
            Stepper("Капо \(capoBinding.wrappedValue)",value:capoBinding,in:0...12).frame(width:92)
            if stringed { Button("Применить",action:model.retab).disabled(model.score == nil) }
            Toggle("A–B",isOn:$model.transcribeLoop).toggleStyle(.checkbox).disabled(model.scoreStem == "all")
            Spacer()
        }.font(.caption).disabled(model.busy)
            HStack {
                Text("Порог распознавания").foregroundStyle(.secondary)
                Slider(value:$model.sensitivity,in:0.2...0.8,step:0.05).frame(width:110)
                Spacer()
                Button(model.scoreStem == "all" ? "Получить все партии":"Распознать выбранную партию…") { if model.scoreStem == "all" { model.transcribeAll() } else { model.transcribe() } }
            }.font(.caption).disabled(model.busy)
        }
    }
    private var emptyPart: some View {
        VStack(spacing:14) {
            Image(systemName:"guitars").font(.system(size:38)).foregroundStyle(accent)
            Text("Табы для всей песни").font(.title2)
            Text("Распознай партии, затем выбирай инструмент и играй.\nТакт переносится по ширине окна, курсор следует за музыкой.").multilineTextAlignment(.center).foregroundStyle(.secondary)
            Button("Получить все партии") { model.transcribeAll() }.buttonStyle(.borderedProminent).disabled(model.busy)
        }.padding(24)
    }
    private func jump(_ document: PracticeDocument) {
        let total=max(1,Int(ceil(document.project.duration*(document.project.analysis.bpm ?? 120)/240)))
        requestedBar=max(1,min(total,requestedBar)); model.seek(Double(requestedBar-1)*240/(document.project.analysis.bpm ?? 120)); jumpToken += 1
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
