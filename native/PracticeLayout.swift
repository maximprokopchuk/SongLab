import AppKit

struct PracticeAtom {
    let event: NoteEvent
    let tick: Int
    let length: Int
    let continued: Bool
}
struct PracticeMeasure {
    let number: Int
    let atoms: [[PracticeAtom]]
    let ticks: [Int]
    let minimumWidth: CGFloat
}
struct PracticeCell {
    let measure: PracticeMeasure
    let rect: CGRect
    let positions: [Int:CGFloat]
    func x(_ tick: Double) -> CGFloat {
        let t = max(0,min(16,tick))
        let keys = measure.ticks
        let a = keys.last(where: { Double($0) <= t }) ?? 0
        let b = keys.first(where: { Double($0) >= t }) ?? 16
        let left = positions[a] ?? rect.minX+14
        let right = positions[b] ?? rect.maxX-12
        return a == b ? left : left+(right-left)*CGFloat((t-Double(a))/Double(b-a))
    }
}
struct PracticeStaff {
    let bass: Bool
    let octave: Int
    let offset: CGFloat
    let height: CGFloat
    let top: CGFloat
    func y(_ pitch: Int, gap: CGFloat) -> CGFloat {
        let reference = bass ? 43 : 64
        return top+4*gap-CGFloat(PracticeLayout.diatonic(pitch+octave)-PracticeLayout.diatonic(reference))*gap/2
    }
}
struct PracticeLane {
    let partIndex: Int
    let rect: CGRect
    let tabTop: CGFloat?
    let staves: [PracticeStaff]
}
struct PracticeRow {
    let index: Int
    let rect: CGRect
    let cells: [PracticeCell]
    let lanes: [PracticeLane]
}
struct PracticeLayout {
    let parts: [PracticePart]
    let rows: [PracticeRow]
    let size: CGSize
    let fontSize: CGFloat
    let gap: CGFloat
    let labelWidth: CGFloat
    let bpm: Double
    let duration: Double
    let totalBars: Int
    let mode: String
    static func diatonic(_ midi: Int) -> Int { (midi/12-1)*7+[0,0,1,1,2,3,3,4,4,5,5,6][(midi%12+12)%12] }
    init(document: PracticeDocument, selected: String, viewport: CGFloat, zoom: CGFloat = 1, mode: String = "tabs") {
        let order = ["guitar","bass","drums","vocals","piano","other","original"]
        let parts = document.parts.filter { $0.ready && (selected == "all" ? !$0.notes.isEmpty:$0.stem == selected) }.sorted { (order.firstIndex(of:$0.stem) ?? 99)<(order.firstIndex(of:$1.stem) ?? 99) }
        self.parts = parts; self.mode = mode
        let font = 17*max(0.85,min(1.4,zoom)), gap = 18*max(0.85,min(1.4,zoom))
        fontSize = font; self.gap = gap; labelWidth = 94
        let bpm = max(20,min(400,document.project.analysis.bpm ?? 120)), duration = document.project.duration
        self.bpm = bpm; self.duration = duration
        let count = max(1,Int(ceil(duration*bpm/240))); totalBars = count
        var contents = Array(repeating:Array(repeating:[PracticeAtom](),count:parts.count),count:count)
        for (index,part) in parts.enumerated() {
            for note in part.notes where note.start.isFinite && note.end.isFinite && note.end > note.start && note.start < duration {
                let a = max(0,min(count*16-1,Int((note.start*bpm/15).rounded())))
                let b = max(a+1,min(count*16,Int((note.end*bpm/15).rounded())))
                for bar in a/16...min(count-1,(b-1)/16) {
                    let begin = max(a,bar*16), end = min(b,(bar+1)*16)
                    contents[bar][index].append(PracticeAtom(event:note,tick:begin-bar*16,length:end-begin,continued:begin>a))
                }
            }
        }
        var measures: [PracticeMeasure] = []
        for number in 0..<count {
            let ticks = Set(contents[number].flatMap { $0.map(\.tick) }+[0,4,8,12,16]).sorted()
            var width: CGFloat = 28
            for (a,b) in zip(ticks,ticks.dropFirst()) { width += max(font*1.55,CGFloat(b-a)*10) }
            measures.append(PracticeMeasure(number:number,atoms:contents[number],ticks:ticks,minimumWidth:max(205*zoom,width)))
        }
        let width = max(max(420,viewport), (measures.map(\.minimumWidth).max() ?? 205)+labelWidth+40)
        let usable = width-labelWidth-40
        var rowGroups: [[PracticeMeasure]] = [], group: [PracticeMeasure] = [], occupied: CGFloat = 0
        for measure in measures {
            if !group.isEmpty && occupied+measure.minimumWidth > usable { rowGroups.append(group); group=[]; occupied=0 }
            group.append(measure); occupied += measure.minimumWidth
        }
        if !group.isEmpty { rowGroups.append(group) }
        var rows: [PracticeRow] = [], y: CGFloat = 16
        for (index,group) in rowGroups.enumerated() {
            let extra = (usable-group.reduce(CGFloat.zero) { $0+$1.minimumWidth })/CGFloat(group.count)
            var cells: [PracticeCell] = [], x: CGFloat = labelWidth+20
            for measure in group {
                let w = measure.minimumWidth+extra, inner = w-28
                let weights = zip(measure.ticks,measure.ticks.dropFirst()).map { max(font*1.55,CGFloat($1-$0)*10) }
                let sum = weights.reduce(0,+)
                var positions: [Int:CGFloat] = [0:x+16], current = x+16
                for (i,tick) in measure.ticks.dropFirst().enumerated() { current += inner*weights[i]/max(1,sum); positions[tick]=current }
                cells.append(PracticeCell(measure:measure,rect:CGRect(x:x,y:y,width:w,height:0),positions:positions)); x += w
            }
            var lanes: [PracticeLane] = [], laneY = y+36
            for (partIndex,part) in parts.enumerated() {
                let atoms = group.flatMap { $0.atoms[partIndex] }
                var local: CGFloat = 12, staves: [PracticeStaff] = []
                let showNotes = !part.stringed || mode != "tabs"
                if showNotes && part.stem != "drums" {
                    let sets = part.stem == "piano" ? [atoms.filter { $0.event.pitch>=60 },atoms.filter { $0.event.pitch<60 }] : [atoms]
                    for (staffIndex,events) in sets.enumerated() {
                        let pitches = events.map { $0.event.pitch }.sorted()
                        let bass = part.stem == "piano" ? staffIndex == 1 : (part.stem == "bass" || (pitches.isEmpty ? false : pitches[pitches.count/2]<55))
                        let octave = part.stringed ? 12 : 0
                        let ref = bass ? 43 : 64
                        let positions = pitches.map { 4*gap-CGFloat(Self.diatonic($0+octave)-Self.diatonic(ref))*gap/2 }
                        let upper = max(32,32-(positions.min() ?? 0)), lower = max(20,(positions.max() ?? 4*gap)-4*gap+18)
                        let height = upper+4*gap+lower
                        staves.append(PracticeStaff(bass:bass,octave:octave,offset:local,height:height,top:local+upper))
                        local += height+8
                    }
                }
                var tabTop: CGFloat?
                if part.stringed && mode != "notes" { tabTop = local+14; local += CGFloat(part.tuning.count-1)*gap+70 }
                if part.stem == "drums" { tabTop = local+12; local += 4*gap+68 }
                let height = max(90,local+8)
                lanes.append(PracticeLane(partIndex:partIndex,rect:CGRect(x:20,y:laneY,width:width-40,height:height),tabTop:tabTop,staves:staves))
                laneY += height+10
            }
            let height = max(130,laneY-y+8)
            let finalized = cells.map { PracticeCell(measure:$0.measure,rect:CGRect(x:$0.rect.minX,y:y,width:$0.rect.width,height:height),positions:$0.positions) }
            rows.append(PracticeRow(index:index,rect:CGRect(x:20,y:y,width:width-40,height:height),cells:finalized,lanes:lanes))
            y += height+24
        }
        self.rows=rows; size=CGSize(width:width,height:max(100,y))
    }
    func row(at position: Double) -> PracticeRow? {
        let bar = min(totalBars-1,max(0,Int(position*bpm/240)))
        return rows.first { $0.cells.contains(where: { $0.measure.number == bar }) }
    }
    func cursor(at position: Double) -> CGRect? {
        guard let row=row(at:position) else { return nil }
        let beat = min(Double(totalBars*16)-0.0001,max(0,position*bpm/15)), bar=Int(beat/16)
        guard let cell=row.cells.first(where: { $0.measure.number == bar }) else { return nil }
        return CGRect(x:cell.x(beat-Double(bar*16))-1,y:row.rect.minY+26,width:2,height:row.rect.height-26)
    }
}
