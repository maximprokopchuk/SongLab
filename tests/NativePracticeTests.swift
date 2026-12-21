import AppKit

@main struct NativePracticeTests {
    static func fixture() -> PracticeDocument {
        var parts: [PracticePart]=[]
        for stem in ["guitar","bass","drums","vocals","piano","other"] {
            let tuning=stem == "bass" ? [28,33,38,43]:[40,45,50,55,59,64]
            var notes: [NoteEvent]=[]
            for i in 0..<90 {
                let start=Double(i)*0.25, string=i%tuning.count+1, fret=[0,2,3,5,7,5,3,2][i%8]
                let pitch=stem == "drums" ? [36,38,42][i%3]:(stem == "guitar" || stem == "bass" ? tuning[tuning.count-string]+fret:48+i%30)
                notes.append(NoteEvent(id:"\(i)",start:start,end:start+(i%7 == 0 ? 1.25:0.22),pitch:pitch,velocity:85,locked:false,string:string,fret:fret))
                if stem == "guitar" && i%4 == 0 { notes.append(NoteEvent(id:"c\(i)",start:start,end:start+0.45,pitch:52,velocity:80,locked:false,string:4,fret:2)) }
            }
            notes.append(NoteEvent(id:"last",start:298,end:299,pitch:64,velocity:90,locked:false,string:1,fret:0))
            parts.append(PracticePart(stem:stem,notes:notes,tuning:tuning,capo:0,max_fret:24,ready:true,full:true))
        }
        let p=Project(id:String(repeating:"a",count:32),title:"SongLab · rehearsal",created:0,duration:300,stems:parts.map { Stem(id:$0.stem) },analysis:Analysis(bpm:120),settings:MixSettings(semitones:0,tempo:1,gains:[:],muted:[],loop_a:0,loop_b:300,loop:false),transcriptions:[:],directory:"")
        return PracticeDocument(id:"native-practice",project:p,parts:parts)
    }
    static func main() throws {
        let document=CommandLine.arguments.count>1 ? try JSONDecoder().decode(PracticeDocument.self,from:Data(contentsOf:URL(fileURLWithPath:CommandLine.arguments[1]))):fixture()
        for width in [CGFloat(520),760,1000,1500] { for zoom in [CGFloat(0.85),1,1.4] { for mode in ["tabs","both","notes"] { for selected in ["all"]+document.parts.map(\.stem) {
            let layout=PracticeLayout(document:document,selected:selected,viewport:width,zoom:zoom,mode:mode)
            precondition(layout.fontSize>=14 && layout.size.width.isFinite && layout.size.height.isFinite)
            precondition(layout.rows.flatMap { $0.cells.map { $0.measure.number } } == Array(0..<layout.totalBars))
            for row in layout.rows {
                precondition(row.rect.maxX<=layout.size.width && row.rect.maxY<=layout.size.height)
                for cell in row.cells {
                    precondition(cell.rect.width>0 && cell.rect.maxX<=layout.size.width)
                    precondition((0..<cell.measure.length).allSatisfy { cell.x(Double($0))<cell.x(Double($0+1)) })
                }
            }
            let hits=PracticePainter.hits(layout)
            precondition(hits.allSatisfy { $0.rect.midX>=0 && $0.rect.midX<=layout.size.width && $0.rect.midY>=0 && $0.rect.midY<=layout.size.height })
            precondition(layout.cursor(at:document.project.duration-0.01) != nil)
            // Repeated sizing must be idempotent, regardless of the document's height.
            let repeated=PracticeLayout(document:document,selected:selected,viewport:width,zoom:zoom,mode:mode)
            precondition(repeated.size==layout.size)
        } } } }
        let layout=PracticeLayout(document:document,selected:"all",viewport:960,mode:"tabs")
        let coordinator=NativePracticeView.Coordinator(), scroll=NSScrollView(frame:NSRect(x:0,y:0,width:960,height:600))
        scroll.documentView=coordinator.canvas; coordinator.scroll=scroll
        coordinator.canvas.configure(layout); coordinator.reveal(document.project.duration-0.1,force:true)
        precondition(scroll.contentView.bounds.intersects(layout.row(at:document.project.duration-0.1)!.rect))
        coordinator.value=NativePracticeView(document:document,selected:"all",mode:"tabs",zoom:1,position:0,playing:false,follow:true,jumpBar:1,jumpToken:0,onSeek:{_ in},onEdit:{_,_ in},onManualScroll:{})
        for width in [CGFloat(760),1000,760,1000] {
            scroll.setFrameSize(CGSize(width:width,height:600)); coordinator.rebuild()
            let first=coordinator.canvas.scoreLayout!.size
            for _ in 0..<20 { coordinator.rebuild(); precondition(coordinator.canvas.scoreLayout!.size==first) }
        }
        if CommandLine.arguments.count>2 {
            let image=NSImage(size:NSSize(width:960,height:700)); image.lockFocusFlipped(true)
            PracticePainter.draw(layout,dirty:CGRect(x:0,y:0,width:960,height:700),position:1.2)
            image.unlockFocus()
            let rep=NSBitmapImageRep(data:image.tiffRepresentation!)!
            try rep.representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:CommandLine.arguments[2]))
        }
        print("Native practice checks passed: adaptive rows, every imported part, all bars, hit bounds, cursor and scrolling; no GUI")
    }
}
