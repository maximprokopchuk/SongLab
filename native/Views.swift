import SwiftUI
import AppKit
import UniformTypeIdentifiers

struct WaveformView: View {
    var peaks: [Double]
    var color: Color
    var body: some View {
        Canvas { context,size in
            guard !peaks.isEmpty else { return }
            let count = min(peaks.count,max(1,Int(size.width/3))), maximum = max(0.03,peaks.max() ?? 1)
            for i in 0..<count {
                let peak = peaks[i*peaks.count/count]
                let height: CGFloat = max(1,CGFloat(pow(peak/maximum,0.65))*(size.height-4))
                let step: CGFloat = size.width/CGFloat(count)
                let rectangle = CGRect(x:CGFloat(i)*step,y:(size.height-height)/2,width:max(1,step-1),height:height)
                context.fill(Path(roundedRect:rectangle,cornerRadius:1),with:.color(color.opacity(0.8)))
            }
        }.accessibilityLabel(uiText("Audio waveform", "Звуковая волна"))
    }
}

struct MainView: View {
    @ObservedObject var model: AppModel
    @AppStorage(AppLanguage.key) private var language = "en"
    @State private var showExport = false
    @State private var showMetadata = false
    @State private var showLoop = false
    @State private var dropping = false
    var body: some View {
        NavigationSplitView {
            VStack(spacing:0) {
                HStack(spacing:10) {
                    Image(systemName:"waveform").font(.title2).foregroundStyle(accent)
                    Text("SongLab").font(.system(size:23,weight:.semibold,design:.rounded))
                    Spacer()
                }.padding(.horizontal,18).padding(.vertical,24)
                Button { model.showImport = true } label: { Label(uiText("Add song", "Добавить песню"),systemImage:"plus").frame(maxWidth:.infinity) }
                    .controlSize(.large).padding(.horizontal,14).padding(.bottom,19).disabled(model.busy || !model.ready)
                List(selection:$model.selectedID) {
                    Section(uiText("Library · \(model.projects.count)", "Библиотека · \(model.projects.count)")) {
                        ForEach(model.projects) { p in
                            HStack(spacing:10) {
                                Image(systemName:"music.note").foregroundStyle(stemColor("drums")).frame(width:24)
                                VStack(alignment:.leading,spacing:4) {
                                    Text(p.title).font(.system(size:12,weight:.medium)).lineLimit(2)
                                    Text("\(clockText(p.duration)) · \(p.stems.isEmpty ? "аудиофайл" : "6 партий")").font(.caption2).foregroundStyle(.secondary)
                                }
                            }.padding(.vertical,5).tag(p.id)
                            .contextMenu { Button(uiText("Delete project…", "Удалить проект…"),role:.destructive) { model.deleteProject(p.id) } }
                        }
                    }
                }.listStyle(.sidebar).disabled(model.busy)
                VStack(alignment:.leading,spacing:7) {
                    Picker(uiText("Language", "Язык"), selection: $language) {
                        Text("English").tag("en")
                        Text("Русский").tag("ru")
                    }.pickerStyle(.segmented).labelsHidden().padding(.bottom, 6)
                    Label(uiText("On your Mac", "Всё на твоём Mac"),systemImage:"checkmark.shield").font(.caption)
                    Text(uiText("No subscription or API keys", "Без подписки и API-ключей")).font(.caption2).foregroundStyle(.secondary)
                }.frame(maxWidth:.infinity,alignment:.leading).padding(18)
            }.navigationSplitViewColumnWidth(min:200,ideal:225,max:280)
        } detail: {
            VStack(spacing:0) {
                if model.busy || !model.ready {
                    HStack(spacing:14) {
                        ProgressView(value:model.progress).frame(maxWidth:200)
                        Text(model.message).font(.caption).lineLimit(2)
                        Spacer()
                        if model.busy { Button(uiText("Cancel", "Отменить"),action:model.cancel) }
                    }.padding(14).background(accent.opacity(0.09))
                }
                if let p = model.project {
                    if model.tab == "score" {
                        HStack(spacing:14) {
                            VStack(alignment:.leading,spacing:4) {
                                Text(p.title).font(.system(size:18,weight:.semibold)).lineLimit(1)
                                HStack(spacing:9) {
                                    Button(p.keyName()) { showMetadata=true }.buttonStyle(.plain)
                                    Text("\(Int(((p.analysis.bpm ?? 120)*p.settings.tempo).rounded())) BPM")
                                    Text(clockText(p.duration))
                                }.font(.caption).foregroundStyle(.secondary)
                            }
                            Spacer(minLength:12)
                            workspacePicker
                        }.padding(.horizontal,18).padding(.vertical,12)
                        Divider()
                        NativeScorePanel(model:model).frame(maxWidth:.infinity,maxHeight:.infinity)
                    } else {
                    ScrollView {
                        VStack(alignment:.leading,spacing:22) {
                            songHeader(p)
                            workspacePicker
                            mixerPanel(p)
                        }.padding(26)
                    }
                    }
                    Divider()
                    TransportView(model:model,showLoop:$showLoop)
                } else { welcome }
            }.frame(maxWidth:.infinity,maxHeight:.infinity)
                .background(Color(nsColor:.windowBackgroundColor))
                .overlay { if dropping { RoundedRectangle(cornerRadius:12).stroke(accent,style:StrokeStyle(lineWidth:3,dash:[10])).padding(12).background(accent.opacity(0.1)) } }
        }
        .navigationTitle("SongLab")
        .toolbar {
            ToolbarItem(placement:.automatic) {
                Button { model.openData() } label: { Image(systemName:"folder") }.help(uiText("Songs and projects folder", "Папка песен и проектов"))
            }
        }
        .onChange(of:model.selectedID) { _,value in model.select(value) }
        .onChange(of:model.tab) { _,tab in if tab == "score" { model.loadScore() } }
        .sheet(isPresented:$model.showImport) { ImportSheet(model:model) }
        .sheet(isPresented:$showExport) { ExportSheet(model:model,isPresented:$showExport) }
        .sheet(isPresented:$showMetadata) { if let p = model.project { MetadataSheet(model:model,project:p,isPresented:$showMetadata) } }
        .sheet(isPresented:$showLoop) { if let p = model.project { LoopSheet(model:model,project:p,isPresented:$showLoop) } }
        .alert("SongLab",isPresented:Binding(get:{model.error != nil},set:{if !$0 {model.error = nil}})) {
            Button(uiText("OK", "Понятно"),role:.cancel) { model.error = nil }
        } message: { Text(model.error ?? "") }
        .onDrop(of:[UTType.fileURL],isTargeted:$dropping) { providers in
            guard !model.busy, let first = providers.first else { return false }
            first.loadItem(forTypeIdentifier:UTType.fileURL.identifier,options:nil) { item,_ in
                let url: URL?
                if let data = item as? Data { url = URL(dataRepresentation:data,relativeTo:nil) }
                else { url = item as? URL }
                if let url { DispatchQueue.main.async { model.importFile(url) } }
            }
            return true
        }
    }
    private var workspacePicker: some View {
        Picker(uiText("Workspace", "Рабочая область"),selection:$model.tab) {
            Text(uiText("Mixer", "Микшер")).tag("mixer"); Text(uiText("Score and tabs", "Ноты и табы")).tag("score")
        }.labelsHidden().pickerStyle(.segmented).frame(width:260).disabled(model.busy)
    }
    private func songHeader(_ p: Project) -> some View {
        HStack(alignment:.center) {
            VStack(alignment:.leading,spacing:10) {
                Text(uiText("YOUR SESSION", "ТВОЯ СЕССИЯ")).font(.system(size:9,weight:.semibold)).tracking(2).foregroundStyle(accent)
                Text(p.title).font(.system(size:28,weight:.semibold)).lineLimit(2)
                HStack(spacing:12) {
                    Text(clockText(p.duration))
                    Text("·").foregroundStyle(.tertiary)
                    Button(p.keyName(original:model.original)) { showMetadata = true }.buttonStyle(.plain)
                    Text("·").foregroundStyle(.tertiary)
                    Button("\(Int(((p.analysis.bpm ?? 120)*(p.settings.tempo)).rounded())) BPM") { showMetadata = true }.buttonStyle(.plain)
                    if p.analysis.estimated == true { Text(uiText("≈ estimated", "≈ авто")).foregroundStyle(.tertiary) }
                }.font(.caption).foregroundStyle(.secondary)
            }
            Spacer()
            VStack(alignment:.trailing,spacing:11) {
                Button(uiText("Export backing", "Экспорт минуса"),systemImage:"square.and.arrow.up") { showExport = true }.controlSize(.large).disabled(model.busy || p.duration <= 0)
                Toggle(uiText("Full mix", "Полный микс"),isOn:Binding(get:{model.original},set:model.setOriginal)).toggleStyle(.switch).font(.caption).disabled(model.busy)
            }
        }
    }
    private func previewWaveform(_ row: Int) -> [Double] {
        let phase = Double(row)
        return (0..<150).map { index in
            let t = Double(index)
            return abs(sin(t * 0.27 + phase * 2) * cos(t * 0.083 - phase))
        }
    }

    private var welcome: some View {
        VStack(alignment:.leading,spacing:24) {
            Spacer(minLength:10)
            Text(uiText("YOUR MUSIC", "МЕСТО ДЛЯ ТВОЕЙ МУЗЫКИ")).font(.system(size:10,weight:.semibold)).tracking(2).foregroundStyle(accent)
            Text(uiText("Learn a song.\nPlay it your way.", "Разбери песню.\nСыграй по-своему.")).font(.system(size:46,weight:.semibold,design:.rounded)).lineSpacing(1)
            Text(uiText("Mute the guitar to play along. Solo the vocals to learn a phrase.\nImport MusicXML and adjust key and speed as you play.", "Убери гитару и играй под минус. Оставь вокал для разбора.\nИмпортируй MusicXML, меняй тональность и темп на лету.")).font(.body).foregroundStyle(.secondary).lineSpacing(6)
            HStack(spacing:20) {
                Button(uiText("Add song", "Добавить песню"),systemImage:"plus") { model.showImport = true }.buttonStyle(.borderedProminent).controlSize(.large)
                Button(uiText("Try the demo", "Попробовать демо"),action:model.demo).controlSize(.large)
            }.disabled(model.busy || !model.ready)
            VStack(spacing:12) {
                ForEach(0..<4) { row in
                    WaveformView(peaks:previewWaveform(row),color:stemColor(["vocals","guitar","bass","drums"][row]))
                        .frame(height:24).opacity(row == 1 ? 0.2:1)
                }
            }.padding(26).background(Color(nsColor:.controlBackgroundColor)).clipShape(RoundedRectangle(cornerRadius:12)).padding(.top,10)
            HStack(spacing:40) {
                feature("01",uiText("Separate", "Раздели"),uiText("6 instrument groups", "6 групп инструментов"))
                feature("02",uiText("Adjust", "Настрой"),uiText("Key, tempo and balance", "Тональность, темп и баланс"))
                feature("03",uiText("Play", "Сыграй"),uiText("Backing, notes and tabs", "Минус, ноты и табы"))
            }
            Spacer(minLength:10)
        }.padding(48).frame(maxWidth:1050,maxHeight:.infinity,alignment:.leading)
    }
    private func feature(_ number: String,_ title: String,_ subtitle: String) -> some View {
        VStack(alignment:.leading,spacing:8) { HStack { Text(number).foregroundStyle(accent); Text(title).fontWeight(.medium) }; Text(subtitle).font(.caption).foregroundStyle(.secondary) }
    }
    private func mixerPanel(_ p: Project) -> some View {
        VStack(alignment:.leading,spacing:18) {
            HStack {
                Text(uiText("STEMS · \(p.stems.count) / 6", "ПАРТИИ · \(p.stems.count) / 6")).font(.caption2).tracking(1).foregroundStyle(.secondary)
                Spacer()
                Button(uiText("No guitar", "Без гитары")) { model.preset("guitar") }
                Button(uiText("No vocals", "Без вокала")) { model.preset("vocals") }
                Button(uiText("Reset", "Сбросить")) { model.preset(nil) }
            }.font(.caption)
            if p.stems.isEmpty {
                HStack { VStack(alignment:.leading,spacing:7) { Text(uiText("Ready to separate", "Песня готова к разделению")).font(.headline); Text(uiText("Separate the instruments to control each part.", "Выдели инструменты, чтобы управлять каждой партией.")).foregroundStyle(.secondary) }; Spacer(); Button(uiText("Separate stems", "Разделить на партии"),action:model.separate).buttonStyle(.borderedProminent) }.padding(18).background(accent.opacity(0.08)).clipShape(RoundedRectangle(cornerRadius:10))
            }
            ForEach(p.tracks) { track in NativeStemRow(model:model,track:track) }
            Text(uiText("Some sounds may bleed between stems. Multiple guitars usually share one stem.", "Разделение может оставлять призвуки. Несколько гитар обычно попадают в одну партию.")).font(.caption).foregroundStyle(.secondary)
        }.disabled(model.busy)
    }
}

struct NativeStemRow: View {
    @ObservedObject var model: AppModel
    let track: Stem
    var muted: Bool { model.project?.settings.muted.contains(track.id) ?? false }
    var body: some View {
        HStack(spacing:13) {
            Image(systemName:stemIcons[track.id] ?? "music.note").font(.system(size:18)).foregroundStyle(stemColor(track.id)).frame(width:32,height:34)
                .background(stemColor(track.id).opacity(0.1)).clipShape(RoundedRectangle(cornerRadius:6))
            VStack(alignment:.leading,spacing:5) {
                Text(stemNames[track.id] ?? track.id).font(.system(size:12,weight:.medium))
                Text(track.id.uppercased()).font(.system(size:8)).tracking(1).foregroundStyle(.secondary)
            }.frame(width:76,alignment:.leading)
            WaveformView(peaks:track.waveform ?? [],color:stemColor(track.id)).frame(height:32)
            Button("M") { model.mute(track.id) }.tint(muted ? stemColor(track.id):nil).buttonStyle(.bordered).help(uiText("Mute stem", "Выключить партию"))
            Button("S") { model.soloStem(track.id) }.tint(model.solo.contains(track.id) ? stemColor(track.id):nil).buttonStyle(.bordered).help(uiText("Solo", "Соло"))
            Slider(value:Binding(get:{model.gain(track.id)},set:{model.setGain(track.id,$0)}),in:0...1.5,onEditingChanged:{ if !$0 { model.saveSettings() } }).tint(stemColor(track.id)).frame(width:90)
            Text("\(Int((model.gain(track.id)*100).rounded()))%").font(.caption2).monospacedDigit().foregroundStyle(.secondary).frame(width:35,alignment:.trailing)
        }.padding(.horizontal,14).padding(.vertical,11)
            .background(Color(nsColor:.controlBackgroundColor)).clipShape(RoundedRectangle(cornerRadius:9))
            .opacity(muted ? 0.45:1).disabled(model.original)
    }
}

struct TransportView: View {
    @ObservedObject var model: AppModel
    @Binding var showLoop: Bool
    var body: some View {
        VStack(spacing:13) {
            HStack(spacing:16) {
                Button { model.seek(0) } label: { Image(systemName:"backward.end.fill") }.help(uiText("Go to start", "В начало"))
                Button(action:model.togglePlay) { Group { if let count=model.countdown { Text(String(count)).fontWeight(.bold) } else { Image(systemName:model.playing ? "pause.fill":"play.fill") } }.frame(width:21,height:20) }.buttonStyle(.borderedProminent).controlSize(.large).disabled(model.busy)
                Text(clockText(model.position)).font(.system(.caption,design:.monospaced)).frame(width:40)
                Slider(value:$model.position,in:0...max(0.01,model.project?.duration ?? 1),onEditingChanged:model.editingSeek).disabled(model.busy)
                Text(clockText(model.project?.duration ?? 0)).font(.system(.caption,design:.monospaced)).foregroundStyle(.secondary)
                Image(systemName:"speaker.wave.2").foregroundStyle(.secondary)
                Slider(value:$model.master,in:0...1).frame(width:75).onChange(of:model.master) { _,_ in model.updateMix() }
            }
            HStack(spacing:12) {
                Toggle(uiText("Loop", "Повтор"),isOn:Binding(get:{model.project?.settings.loop ?? false},set:model.setLoop)).toggleStyle(.checkbox)
                Button("A · \(clockText(model.project?.settings.loop_a ?? 0))") { model.mark("A") }.help(uiText("Set start at current position", "Начало в текущей позиции"))
                Text("—").foregroundStyle(.tertiary)
                Button("B · \(clockText((model.project?.settings.loop_b ?? 0) > 0 ? model.project!.settings.loop_b : (model.project?.duration ?? 0)))") { model.mark("B") }.help(uiText("Set end at current position", "Конец в текущей позиции"))
                Button(uiText("Edit", "Уточнить")) { showLoop = true }
                Spacer()
                Picker(uiText("Count-in", "Отсчёт"),selection:Binding(get:{model.project?.settings.count_in ?? 1},set:model.setCountIn)) { Text(uiText("Off", "Нет")).tag(0); Text(uiText("1 bar", "1 такт")).tag(1); Text(uiText("2 bars", "2 такта")).tag(2) }.frame(width:160)
            }.font(.caption).disabled(model.busy)
            HStack(spacing:8) {
                Text(uiText("Speed", "Темп")).font(.caption).foregroundStyle(.secondary)
                Button("−5") { model.changeSpeed(-5) }.help(uiText("[ — slow down by 5%", "[ — замедлить на 5%"))
                Slider(value:Binding(get:{model.pendingSpeed},set:model.setSpeed),in:25...200,step:1).frame(minWidth:80,maxWidth:170)
                Button("+5") { model.changeSpeed(5) }.help(uiText("] — speed up by 5%", "] — ускорить на 5%"))
                Text("\(Int(model.pendingSpeed))%").monospacedDigit().frame(width:45)
                ForEach([50,75,100],id:\.self) { value in Button("\(value)%") { model.setSpeed(Double(value)) }.tint(Int(model.pendingSpeed) == value ? accent:nil) }
                Spacer(minLength:8)
                Text(uiText("Pitch", "Тон")).font(.caption).foregroundStyle(.secondary)
                Button("−") { model.setPitch(model.pendingPitch-1) }
                Text(String(format:"%+d",model.pendingPitch)).monospacedDigit().frame(width:26)
                Button("+") { model.setPitch(model.pendingPitch+1) }
            }.controlSize(.small).disabled(model.busy)
        }.padding(.horizontal,20).padding(.vertical,12).background(.bar)
    }
}

struct ImportSheet: View {
    @ObservedObject var model: AppModel
    @State private var url = ""
    @State private var separate = true
    var body: some View {
        VStack(alignment:.leading,spacing:22) {
            HStack { Text(uiText("Add your song", "Добавь свою песню")).font(.title2).fontWeight(.semibold); Spacer(); Button(uiText("Close", "Закрыть")) { model.showImport = false }.keyboardShortcut(.cancelAction) }
            Button { model.chooseFile(separate:separate) } label: {
                VStack(spacing:13) { Image(systemName:"arrow.up.document").font(.system(size:32)); Text(uiText("Choose audio file", "Выбрать аудиофайл")).font(.headline); Text(uiText("MP3, WAV, FLAC, M4A · up to 500 MB and 30 minutes", "MP3, WAV, FLAC, M4A · до 500 МБ и 30 минут")).font(.caption).foregroundStyle(.secondary) }.frame(maxWidth:.infinity).padding(.vertical,32)
            }.buttonStyle(.bordered)
            Divider()
            Text(uiText("Or paste a YouTube link", "Или ссылка YouTube")).font(.headline)
            HStack { TextField("https://www.youtube.com/watch?v=…",text:$url).textFieldStyle(.roundedBorder); Button(uiText("Add", "Добавить")) { model.youtube(url,separate:separate) }.disabled(url.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty) }
            Text(uiText("If YouTube restricts the download, use a local audio file.", "YouTube может ограничивать загрузку. В этом случае используй аудиофайл.")).font(.caption).foregroundStyle(.secondary)
            Toggle(uiText("Separate stems on import", "Сразу разделить на партии"),isOn:$separate).toggleStyle(.checkbox)
        }.padding(28).frame(width:530)
    }
}

struct ExportSheet: View {
    @ObservedObject var model: AppModel
    @Binding var isPresented: Bool
    @State private var format = "wav"
    @State private var loopOnly = false
    var body: some View {
        VStack(alignment:.leading,spacing:20) {
            Text(uiText("Save your backing track", "Сохранить твой минус")).font(.title2).fontWeight(.semibold)
            Text(uiText("The export uses your current stems, levels, key and speed.", "Текущие партии, громкость, тональность и скорость попадут в экспорт.")).foregroundStyle(.secondary)
            Picker(uiText("Format", "Формат"),selection:$format) { Text(uiText("WAV · 24-bit / 44.1 kHz", "WAV · 24 бит / 44,1 кГц")).tag("wav"); Text(uiText("MP3 · 320 kbps", "MP3 · 320 кбит/с")).tag("mp3") }
            Toggle(uiText("A–B loop only", "Только фрагмент A–B"),isOn:$loopOnly).toggleStyle(.checkbox)
            HStack { Button(uiText("Cancel", "Отмена")) { isPresented = false }.keyboardShortcut(.cancelAction); Spacer(); Button(uiText("Save backing track…", "Сохранить минус…")) { isPresented = false; model.exportMix(format,loopOnly:loopOnly) }.buttonStyle(.borderedProminent).keyboardShortcut(.defaultAction) }
            Divider()
            Text(uiText("Original stems", "Отдельные исходные партии")).font(.headline)
            LazyVGrid(columns:[GridItem(.adaptive(minimum:120))]) { ForEach(model.activeTracks) { track in Button(stemNames[track.id] ?? track.id) { isPresented = false; model.saveStem(track.id) } } }
        }.padding(28).frame(width:510)
    }
}

struct MetadataSheet: View {
    @ObservedObject var model: AppModel
    let project: Project
    @Binding var isPresented: Bool
    @State private var title = ""
    @State private var bpm = 120.0
    @State private var root = 0
    @State private var mode = "major"
    var body: some View {
        VStack(alignment:.leading,spacing:20) {
            Text(uiText("Song and original key", "Песня и исходная тональность")).font(.title2)
            Form {
                TextField(uiText("Title", "Название"),text:$title)
                TextField(uiText("Original BPM", "Исходный BPM"),value:$bpm,format:.number.precision(.fractionLength(1)))
                Picker(uiText("Root", "Тоника"),selection:$root) { ForEach(0..<12,id:\.self) { Text(["C","C♯","D","E♭","E","F","F♯","G","A♭","A","B♭","B"][$0]).tag($0) } }
                Picker(uiText("Mode", "Лад"),selection:$mode) { Text(uiText("Major", "Мажор")).tag("major"); Text(uiText("Minor", "Минор")).tag("minor") }
            }.textFieldStyle(.roundedBorder)
            Text(uiText("Check the estimated key and tempo against the original recording.", "Автоматическая оценка может ошибаться. Здесь задаются тональность и темп исходной записи.")).font(.caption).foregroundStyle(.secondary)
            HStack { Button(uiText("Cancel", "Отмена")) { isPresented = false }.keyboardShortcut(.cancelAction); Spacer(); Button(uiText("Save", "Сохранить")) { model.editMetadata(title:title,bpm:bpm,root:root,mode:mode); isPresented = false }.buttonStyle(.borderedProminent).disabled(title.isEmpty || bpm < 20 || bpm > 400) }
        }.padding(28).frame(width:480).onAppear { title = project.title; bpm = project.analysis.bpm ?? 120; root = project.analysis.root ?? 0; mode = project.analysis.mode ?? "major" }
    }
}

struct LoopSheet: View {
    @ObservedObject var model: AppModel
    let project: Project
    @Binding var isPresented: Bool
    @State private var a = 0.0
    @State private var b = 0.0
    var body: some View {
        VStack(alignment:.leading,spacing:20) {
            Text(uiText("A–B loop", "Фрагмент A–B")).font(.title2)
            Text(uiText("Times in seconds from the original recording. Duration \(String(format:"%.2f",project.duration)) s.", "Время в секундах исходной песни. Длина: \(String(format:"%.2f",project.duration)) с.")).font(.caption).foregroundStyle(.secondary)
            Form { TextField(uiText("Start A", "Начало A"),value:$a,format:.number.precision(.fractionLength(2))); TextField(uiText("End B", "Конец B"),value:$b,format:.number.precision(.fractionLength(2))) }.textFieldStyle(.roundedBorder)
            HStack { Button(uiText("Cancel", "Отмена")) { isPresented = false }.keyboardShortcut(.cancelAction); Spacer(); Button(uiText("Loop", "Повторять")) { model.setLoopRange(a,b); isPresented = false }.buttonStyle(.borderedProminent).disabled(a < 0 || b <= a+0.1 || b > project.duration) }
        }.padding(28).frame(width:430).onAppear { a = project.settings.loop_a; b = project.settings.loop_b > 0 ? project.settings.loop_b : project.duration }
    }
}
