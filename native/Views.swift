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
        }.accessibilityLabel("Звуковая волна")
    }
}

struct MainView: View {
    @ObservedObject var model: AppModel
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
                Button { model.showImport = true } label: { Label("Добавить песню",systemImage:"plus").frame(maxWidth:.infinity) }
                    .controlSize(.large).padding(.horizontal,14).padding(.bottom,19).disabled(model.busy || !model.ready)
                List(selection:$model.selectedID) {
                    Section("Библиотека · \(model.projects.count)") {
                        ForEach(model.projects) { p in
                            HStack(spacing:10) {
                                Image(systemName:"music.note").foregroundStyle(stemColor("drums")).frame(width:24)
                                VStack(alignment:.leading,spacing:4) {
                                    Text(p.title).font(.system(size:12,weight:.medium)).lineLimit(2)
                                    Text("\(clockText(p.duration)) · \(p.stems.isEmpty ? "аудиофайл" : "6 партий")").font(.caption2).foregroundStyle(.secondary)
                                }
                            }.padding(.vertical,5).tag(p.id)
                            .contextMenu { Button("Удалить проект…",role:.destructive) { model.deleteProject(p.id) } }
                        }
                    }
                }.listStyle(.sidebar).disabled(model.busy)
                VStack(alignment:.leading,spacing:7) {
                    Label("Всё на твоём Mac",systemImage:"checkmark.shield").font(.caption)
                    Text("Без подписки и API-ключей").font(.caption2).foregroundStyle(.secondary)
                }.frame(maxWidth:.infinity,alignment:.leading).padding(18)
            }.navigationSplitViewColumnWidth(min:200,ideal:225,max:280)
        } detail: {
            VStack(spacing:0) {
                if model.busy || !model.ready {
                    HStack(spacing:14) {
                        ProgressView(value:model.progress).frame(maxWidth:200)
                        Text(model.message).font(.caption).lineLimit(2)
                        Spacer()
                        if model.busy { Button("Отменить",action:model.cancel) }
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
                Button { model.openData() } label: { Image(systemName:"folder") }.help("Папка песен и проектов")
            }
        }
        .onChange(of:model.selectedID) { _,value in model.select(value) }
        .onChange(of:model.tab) { _,tab in if tab == "score" { model.loadScore() } }
        .sheet(isPresented:$model.showImport) { ImportSheet(model:model) }
        .sheet(isPresented:$showExport) { ExportSheet(model:model,isPresented:$showExport) }
        .sheet(isPresented:$showMetadata) { if let p = model.project { MetadataSheet(model:model,project:p,isPresented:$showMetadata) } }
        .sheet(isPresented:$showLoop) { if let p = model.project { LoopSheet(model:model,project:p,isPresented:$showLoop) } }
        .alert("SongLab",isPresented:Binding(get:{model.error != nil},set:{if !$0 {model.error = nil}})) {
            Button("Понятно",role:.cancel) { model.error = nil }
        } message: { Text(model.error ?? "") }
        .onDrop(of:[UTType.fileURL],isTargeted:$dropping) { providers in
            guard !model.busy, !model.notesDirty, let first = providers.first else { return false }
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
        Picker("Рабочая область",selection:$model.tab) {
            Text("Микшер").tag("mixer"); Text("Ноты и табы").tag("score")
        }.pickerStyle(.segmented).frame(width:260).disabled(model.busy)
    }
    private func songHeader(_ p: Project) -> some View {
        HStack(alignment:.center) {
            VStack(alignment:.leading,spacing:10) {
                Text("ТВОЯ СЕССИЯ").font(.system(size:9,weight:.semibold)).tracking(2).foregroundStyle(accent)
                Text(p.title).font(.system(size:28,weight:.semibold)).lineLimit(2)
                HStack(spacing:12) {
                    Text(clockText(p.duration))
                    Text("·").foregroundStyle(.tertiary)
                    Button(p.keyName(original:model.original)) { showMetadata = true }.buttonStyle(.plain)
                    Text("·").foregroundStyle(.tertiary)
                    Button("\(Int(((p.analysis.bpm ?? 120)*(model.original ? 1:p.settings.tempo)).rounded())) BPM") { showMetadata = true }.buttonStyle(.plain)
                    if p.analysis.estimated == true { Text("≈ авто").foregroundStyle(.tertiary) }
                }.font(.caption).foregroundStyle(.secondary)
            }
            Spacer()
            VStack(alignment:.trailing,spacing:11) {
                Button("Экспорт минуса",systemImage:"square.and.arrow.up") { showExport = true }.controlSize(.large).disabled(model.busy || p.duration <= 0)
                Toggle("Оригинал",isOn:Binding(get:{model.original},set:model.setOriginal)).toggleStyle(.switch).font(.caption).disabled(model.busy)
            }
        }
    }
    private var welcome: some View {
        VStack(alignment:.leading,spacing:24) {
            Spacer(minLength:10)
            Text("МЕСТО ДЛЯ ТВОЕЙ МУЗЫКИ").font(.system(size:10,weight:.semibold)).tracking(2).foregroundStyle(accent)
            Text("Разбери песню.\nСыграй по-своему.").font(.system(size:46,weight:.semibold,design:.rounded)).lineSpacing(1)
            Text("Убери гитару и играй под минус. Оставь вокал для разбора.\nМеняй тональность, замедляй и находи свои ноты.").font(.body).foregroundStyle(.secondary).lineSpacing(6)
            HStack(spacing:20) {
                Button("Добавить песню",systemImage:"plus") { model.showImport = true }.buttonStyle(.borderedProminent).controlSize(.large)
                Button("Попробовать демо",action:model.demo).controlSize(.large)
            }.disabled(model.busy || !model.ready)
            VStack(spacing:12) {
                ForEach(0..<4) { row in
                    WaveformView(peaks:(0..<150).map { index in abs(sin(Double(index)*0.27+Double(row)*2)*cos(Double(index)*0.083-Double(row))) },color:stemColor(["vocals","guitar","bass","drums"][row]))
                        .frame(height:24).opacity(row == 1 ? 0.2:1)
                }
            }.padding(26).background(Color(nsColor:.controlBackgroundColor)).clipShape(RoundedRectangle(cornerRadius:12)).padding(.top,10)
            HStack(spacing:40) {
                feature("01","Раздели","6 групп инструментов")
                feature("02","Настрой","Тональность, темп и баланс")
                feature("03","Сыграй","Минус, ноты и табы")
            }
            Spacer(minLength:10)
        }.padding(48).frame(maxWidth:1050,maxHeight:.infinity,alignment:.leading)
    }
    private func feature(_ number: String,_ title: String,_ subtitle: String) -> some View {
        VStack(alignment:.leading,spacing:8) { HStack { Text(number).foregroundStyle(accent); Text(title).fontWeight(.medium) }; Text(subtitle).font(.caption).foregroundStyle(.secondary) }
    }
    private func mixerPanel(_ p: Project) -> some View {
        VStack(alignment:.leading,spacing:18) {
            HStack(spacing:28) {
                VStack(alignment:.leading,spacing:9) {
                    Text("ТРАНСПОНИРОВАНИЕ").font(.caption2).foregroundStyle(.secondary)
                    HStack(spacing:13) {
                        Button { model.pendingPitch = max(-12,model.pendingPitch-1) } label: { Image(systemName:"minus") }
                        Text(String(format:"%+d",model.pendingPitch)).font(.title2).monospacedDigit().frame(width:40)
                        Button { model.pendingPitch = min(12,model.pendingPitch+1) } label: { Image(systemName:"plus") }
                        Text("полутонов").font(.caption).foregroundStyle(.secondary)
                    }
                }
                Divider().frame(height:46)
                VStack(alignment:.leading,spacing:9) {
                    Text("СКОРОСТЬ").font(.caption2).foregroundStyle(.secondary)
                    HStack { Slider(value:$model.pendingSpeed,in:50...150,step:5).frame(minWidth:100,maxWidth:185); Text("\(Int(model.pendingSpeed))%").monospacedDigit().frame(width:43) }
                }
                Spacer(minLength:0)
                Button(model.changedAudio ? "Применить изменения":"Применено ✓",action:model.applyAudio).disabled(!model.changedAudio)
            }.padding(18).background(Color(nsColor:.controlBackgroundColor)).clipShape(RoundedRectangle(cornerRadius:10))
            HStack {
                Text("ПАРТИИ · \(p.stems.count) / 6").font(.caption2).tracking(1).foregroundStyle(.secondary)
                Spacer()
                Button("Без гитары") { model.preset("guitar") }
                Button("Без вокала") { model.preset("vocals") }
                Button("Сбросить") { model.preset(nil) }
            }.font(.caption)
            if p.stems.isEmpty {
                HStack { VStack(alignment:.leading,spacing:7) { Text("Песня готова к разделению").font(.headline); Text("Выдели инструменты, чтобы управлять каждой партией.").foregroundStyle(.secondary) }; Spacer(); Button("Разделить на партии",action:model.separate).buttonStyle(.borderedProminent) }.padding(18).background(accent.opacity(0.08)).clipShape(RoundedRectangle(cornerRadius:10))
            }
            ForEach(p.tracks) { track in NativeStemRow(model:model,track:track) }
            Text("Разделение может оставлять призвуки. Несколько гитар обычно попадают в одну партию.").font(.caption).foregroundStyle(.secondary)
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
            Button("M") { model.mute(track.id) }.tint(muted ? stemColor(track.id):nil).buttonStyle(.bordered).help("Выключить партию")
            Button("S") { model.soloStem(track.id) }.tint(model.solo.contains(track.id) ? stemColor(track.id):nil).buttonStyle(.bordered).help("Соло")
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
                Button { model.seek(0) } label: { Image(systemName:"backward.end.fill") }.help("В начало")
                Button(action:model.togglePlay) { Image(systemName:model.playing ? "pause.fill":"play.fill").frame(width:21,height:20) }.buttonStyle(.borderedProminent).controlSize(.large).disabled(model.busy)
                Text(clockText(model.position/model.player.ratio)).font(.system(.caption,design:.monospaced)).frame(width:40)
                Slider(value:$model.position,in:0...max(0.01,model.project?.duration ?? 1),onEditingChanged:model.editingSeek).disabled(model.busy)
                Text(clockText((model.project?.duration ?? 0)/model.player.ratio)).font(.system(.caption,design:.monospaced)).foregroundStyle(.secondary)
                Image(systemName:"speaker.wave.2").foregroundStyle(.secondary)
                Slider(value:$model.master,in:0...1).frame(width:75).onChange(of:model.master) { _,_ in model.updateMix() }
            }
            HStack(spacing:12) {
                Toggle("Повтор",isOn:Binding(get:{model.project?.settings.loop ?? false},set:model.setLoop)).toggleStyle(.checkbox)
                Button("A · \(clockText(model.project?.settings.loop_a ?? 0))") { model.mark("A") }.help("Начало в текущей позиции")
                Text("—").foregroundStyle(.tertiary)
                Button("B · \(clockText((model.project?.settings.loop_b ?? 0) > 0 ? model.project!.settings.loop_b : (model.project?.duration ?? 0)))") { model.mark("B") }.help("Конец в текущей позиции")
                Button("Уточнить") { showLoop = true }
                Spacer()
                Text(model.original ? "Исходная запись":"Пробел — играть / пауза").foregroundStyle(.tertiary)
            }.font(.caption).disabled(model.busy)
        }.padding(.horizontal,24).padding(.vertical,16).background(.bar)
    }
}

struct ImportSheet: View {
    @ObservedObject var model: AppModel
    @State private var url = ""
    @State private var separate = true
    var body: some View {
        VStack(alignment:.leading,spacing:22) {
            HStack { Text("Добавь свою песню").font(.title2).fontWeight(.semibold); Spacer(); Button("Закрыть") { model.showImport = false }.keyboardShortcut(.cancelAction) }
            Button { model.chooseFile(separate:separate) } label: {
                VStack(spacing:13) { Image(systemName:"arrow.up.document").font(.system(size:32)); Text("Выбрать аудиофайл").font(.headline); Text("MP3, WAV, FLAC, M4A · до 500 МБ и 30 минут").font(.caption).foregroundStyle(.secondary) }.frame(maxWidth:.infinity).padding(.vertical,32)
            }.buttonStyle(.bordered)
            Divider()
            Text("Или ссылка YouTube").font(.headline)
            HStack { TextField("https://www.youtube.com/watch?v=…",text:$url).textFieldStyle(.roundedBorder); Button("Добавить") { model.youtube(url,separate:separate) }.disabled(url.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty) }
            Text("YouTube может ограничивать загрузку. В этом случае используй аудиофайл.").font(.caption).foregroundStyle(.secondary)
            Toggle("Сразу разделить на партии",isOn:$separate).toggleStyle(.checkbox)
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
            Text("Сохранить твой минус").font(.title2).fontWeight(.semibold)
            Text("Текущие партии, громкость, тональность и скорость попадут в экспорт.").foregroundStyle(.secondary)
            Picker("Формат",selection:$format) { Text("WAV · 24 бит / 44,1 кГц").tag("wav"); Text("MP3 · 320 кбит/с").tag("mp3") }
            Toggle("Только фрагмент A–B",isOn:$loopOnly).toggleStyle(.checkbox)
            HStack { Button("Отмена") { isPresented = false }.keyboardShortcut(.cancelAction); Spacer(); Button("Сохранить минус…") { isPresented = false; model.exportMix(format,loopOnly:loopOnly) }.buttonStyle(.borderedProminent).keyboardShortcut(.defaultAction) }
            Divider()
            Text("Отдельные исходные партии").font(.headline)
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
            Text("Песня и исходная тональность").font(.title2)
            Form {
                TextField("Название",text:$title)
                TextField("Исходный BPM",value:$bpm,format:.number.precision(.fractionLength(1)))
                Picker("Тоника",selection:$root) { ForEach(0..<12,id:\.self) { Text(["C","C♯","D","E♭","E","F","F♯","G","A♭","A","B♭","B"][$0]).tag($0) } }
                Picker("Лад",selection:$mode) { Text("Мажор").tag("major"); Text("Минор").tag("minor") }
            }.textFieldStyle(.roundedBorder)
            Text("Автоматическая оценка может ошибаться. Здесь задаются тональность и темп исходной записи.").font(.caption).foregroundStyle(.secondary)
            HStack { Button("Отмена") { isPresented = false }.keyboardShortcut(.cancelAction); Spacer(); Button("Сохранить") { model.editMetadata(title:title,bpm:bpm,root:root,mode:mode); isPresented = false }.buttonStyle(.borderedProminent).disabled(title.isEmpty || bpm < 20 || bpm > 400) }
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
            Text("Фрагмент A–B").font(.title2)
            Text("Время в секундах исходной песни. Длина: \(String(format:"%.2f",project.duration)) с.").font(.caption).foregroundStyle(.secondary)
            Form { TextField("Начало A",value:$a,format:.number.precision(.fractionLength(2))); TextField("Конец B",value:$b,format:.number.precision(.fractionLength(2))) }.textFieldStyle(.roundedBorder)
            HStack { Button("Отмена") { isPresented = false }.keyboardShortcut(.cancelAction); Spacer(); Button("Повторять") { model.setLoopRange(a,b); isPresented = false }.buttonStyle(.borderedProminent).disabled(a < 0 || b <= a+0.1 || b > project.duration) }
        }.padding(28).frame(width:430).onAppear { a = project.settings.loop_a; b = project.settings.loop_b > 0 ? project.settings.loop_b : project.duration }
    }
}
