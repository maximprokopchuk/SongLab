import SwiftUI
import AppKit

private struct NativeScoreImage: NSViewRepresentable {
    let path: String
    func makeNSView(context: Context) -> NSImageView {
        let view = NSImageView(); view.imageScaling = .scaleProportionallyUpOrDown
        view.image = NSImage(contentsOfFile:path); view.identifier = NSUserInterfaceItemIdentifier(path)
        return view
    }
    func updateNSView(_ view: NSImageView, context: Context) {
        if view.identifier?.rawValue != path {
            view.image = NSImage(contentsOfFile:path); view.identifier = NSUserInterfaceItemIdentifier(path)
        }
    }
}

private struct EngravedPageView: View {
    let page: EngravedPage
    let position: Double
    let onSeek: (Double) -> Void
    var body: some View {
        ZStack {
            NativeScoreImage(path:page.path)
            GeometryReader { geometry in
                Canvas { context,size in
                    let scale = Double(size.width)/page.width
                    for hit in page.hits where position >= hit.time && position < hit.time+0.22 {
                        let rect = CGRect(x:(hit.x-8)*scale,y:(hit.y-9)*scale,width:16*scale,height:18*scale)
                        context.fill(Path(roundedRect:rect,cornerRadius:4),with:.color(accent.opacity(0.45)))
                    }
                }.contentShape(Rectangle())
                    .gesture(SpatialTapGesture().onEnded { tap in
                        let scale = page.width/Double(geometry.size.width)
                        let x = Double(tap.location.x)*scale, y = Double(tap.location.y)*scale
                        func distance(_ h: EngravedHit) -> Double { pow(h.x-x,2)+pow(h.y-y,2) }
                        if let hit = page.hits.min(by: { distance($0)<distance($1) }), distance(hit) < 500 { onSeek(hit.time) }
                    })
            }
        }.aspectRatio(page.width/page.height,contentMode:.fit).background(Color.white)
            .help("Нажмите на ноту или лад, чтобы перейти к этому месту песни")
    }
}

struct NativeScorePanel: View {
    @ObservedObject var model: AppModel
    let scrollProxy: ScrollViewProxy
    @State private var advanced = false
    @State private var zoom = 1.0
    @State private var requestedBar = 1
    @State private var availableWidth = 900.0
    private var stringed: Bool { ["guitar","bass"].contains(model.scoreStem) }
    private var tuningBinding: Binding<String> { model.scoreStem == "all" ? $model.batchTuningID : $model.tuningID }
    private var capoBinding: Binding<Int> { model.scoreStem == "all" ? $model.batchCapo : $model.capo }
    var body: some View {
        VStack(alignment:.leading,spacing:16) {
            HStack(spacing:16) {
                Picker("Партитура",selection:$model.scoreStem) {
                    Text("Все инструменты").tag("all")
                    ForEach(["vocals","guitar","bass","drums","piano","other","original"],id:\.self) { Text(stemNames[$0] ?? $0).tag($0) }
                }.frame(width:280)
                    .onChange(of:model.scoreStem) { old,new in
                        if model.notesDirty { model.scoreStem = old; model.error = "Сохраните правки перед сменой партии" }
                        else if old != new { model.loadScore() }
                    }
                Spacer()
                Button("Получить все партии") { model.transcribeAll() }.buttonStyle(.borderedProminent)
                    .help("Распознать всю песню по каждой дорожке. Уже сохранённые партии останутся.")
                Menu { Button("Распознать все заново…") { model.transcribeAll(replace:true) } } label: { Image(systemName:"ellipsis") }.menuStyle(.borderlessButton).frame(width:25)
            }.disabled(model.busy)
            DisclosureGroup(isExpanded:$advanced) {
                VStack(alignment:.leading,spacing:12) {
                    HStack(spacing:16) {
                        Picker(model.scoreStem == "all" ? "Строй гитары" : "Строй",selection:tuningBinding) { ForEach(tunings) { Text($0.name).tag($0.id) } }.frame(width:320)
                        Stepper("Капо: \(capoBinding.wrappedValue)",value:capoBinding,in:0...12).frame(width:110)
                        Spacer()
                        if stringed { Button("Перестроить аппликатуру",action:model.retab).disabled(model.score == nil) }
                    }
                    HStack(spacing:16) {
                        Text("Порог распознавания").foregroundStyle(.secondary)
                        Slider(value:$model.sensitivity,in:0.2...0.8,step:0.05).frame(width:120)
                        if model.scoreStem != "all" {
                            Toggle("Только A–B",isOn:$model.transcribeLoop).toggleStyle(.checkbox)
                            Spacer(); Button("Распознать выбранную партию…",action:model.transcribe)
                        }
                    }
                }.font(.caption).padding(.top,12)
            } label: { Text("Параметры распознавания и аппликатуры").font(.caption).foregroundStyle(.secondary) }
                .disabled(model.busy)
            if let document = model.engraving {
                VStack(alignment:.leading,spacing:9) {
                    Text("\(model.scoreStem == "all" ? "Полная партитура" : (stemNames[model.scoreStem] ?? model.scoreStem)) · \(document.bars) тактов · \(clockText(document.duration))")
                        .font(.headline)
                    HStack(spacing:10) {
                        ForEach(document.parts) { part in
                            Button {
                                if !model.notesDirty { model.scoreStem = part.stem }
                            } label: {
                                Label("\(stemNames[part.stem] ?? part.stem): \(part.ready ? String(part.count)+(part.full ? "" : " · фрагмент") : "не распознано")",systemImage:stemIcons[part.stem] ?? "music.note")
                                    .font(.caption2).foregroundStyle(part.ready ? Color.primary : Color.secondary)
                            }.buttonStyle(.borderless).disabled(model.busy)
                        }
                    }
                    if document.parts.contains(where: { !$0.ready }) {
                        Text("Пустые партии ещё не распознаны. Нажмите «Получить все партии», чтобы добавить их.").font(.caption).foregroundStyle(accent)
                    }
                    Text("Автоматический черновик · 4/4 · сетка 1/16. Ударные — приблизительная бочка, малый и хай-хэт.")
                        .font(.caption).foregroundStyle(.secondary)
                }
                HStack {
                    Text("Масштаб").font(.caption).foregroundStyle(.secondary)
                    Slider(value:$zoom,in:0.75...1.75,step:0.25).frame(width:95)
                    Text("\(Int(zoom*100))%").font(.caption.monospacedDigit()).frame(width:42)
                    Spacer()
                    Menu("Экспорт партитуры") {
                        Button("MIDI · все показанные партии") { model.exportScore("mid") }
                        Button("MusicXML · ноты и табы") { model.exportScore("musicxml") }
                        Button("PDF…",action:model.exportPDF)
                        Button("Печать…",action:model.printScore)
                        if model.scoreStem != "all" {
                            Divider(); Button("Табы TXT") { model.exportScore("txt") }; Button("События JSON") { model.exportScore("json") }
                        }
                    }.disabled(model.busy || model.notesDirty)
                }
                Group {
                    VStack(spacing:12) {
                        HStack {
                            Stepper("Такт \(requestedBar)",value:$requestedBar,in:1...max(1,document.bars)).frame(width:170)
                            Button("Перейти") {
                                if let page = document.pages.first(where: { requestedBar >= $0.first_bar && requestedBar <= $0.last_bar }) {
                                    scrollProxy.scrollTo(page.id,anchor:.top)
                                    if let bpm = model.project?.analysis.bpm { model.seek(Double(requestedBar-1)*240/bpm) }
                                }
                            }
                            Spacer()
                            Text("Вся песня · \(document.pages.count) листов в прокрутке").font(.caption).foregroundStyle(.secondary)
                        }
                        ScrollView(.horizontal) {
                            LazyVStack(alignment:.leading,spacing:16) {
                                ForEach(document.pages) { page in
                                    VStack(alignment:.leading,spacing:5) {
                                        Text("Такты \(page.first_bar)–\(page.last_bar)").font(.caption2).foregroundStyle(.secondary)
                                        EngravedPageView(page:page,position:model.position,onSeek:model.seek)
                                            .accessibilityLabel("Партитура, такты \(page.first_bar)–\(page.last_bar)")
                                    }.frame(width:max(500,availableWidth)*zoom).id(page.id)
                                }
                            }.padding(.bottom,5)
                        }
                    }
                }.id(document.id)
                if model.score != nil {
                    DisclosureGroup(isExpanded:$model.editorExpanded) { NativeNoteEditor(model:model).padding(.top,12) } label: { Text("Редактор выбранной партии").font(.headline) }
                } else {
                    Text("Для правки нот выберите отдельный инструмент в меню «Партитура».").font(.caption).foregroundStyle(.secondary)
                }
                Text("Нотная вёрстка: Verovio · LGPLv3").font(.caption2).foregroundStyle(.tertiary)
            } else if !model.busy {
                VStack(spacing:15) {
                    Image(systemName:"music.note.list").font(.system(size:42)).foregroundStyle(accent)
                    Text("Все партии на всю песню").font(.title2)
                    Text("Одна команда распознает все дорожки. Полная партитура,\nноты и табы появятся в непрерывной прокрутке.")
                        .multilineTextAlignment(.center).foregroundStyle(.secondary)
                }.frame(maxWidth:.infinity).padding(.vertical,45)
            }
        }.padding(.top,8).frame(maxWidth:.infinity)
            .background(GeometryReader { geometry in
                Color.clear.onAppear { availableWidth = Double(geometry.size.width) }
                    .onChange(of:geometry.size.width) { _,width in availableWidth = Double(width) }
            })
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
