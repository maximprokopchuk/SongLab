import AppKit
import SwiftUI

struct PracticeHit {
    let rect: CGRect
    let atom: PracticeAtom
    let stem: String
    let time: Double
}

enum PracticePainter {
    static func drumLane(_ pitch: Int) -> Int {
        if [35,36].contains(pitch) { return 4 }
        if [37,38,39,40].contains(pitch) { return 3 }
        if [41,43,45,47,48,50].contains(pitch) { return 2 }
        if [42,44,46].contains(pitch) { return 1 }
        return 0
    }
    static let ink = NSColor(calibratedWhite:0.12,alpha:1)
    static let mutedInk = NSColor(calibratedWhite:0.48,alpha:1)
    static let grid = NSColor(calibratedWhite:0.75,alpha:1)
    static let blue = NSColor(calibratedRed:0.12,green:0.43,blue:0.85,alpha:1)
    static func text(_ value: String, x: CGFloat, y: CGFloat, size: CGFloat, color: NSColor = ink, bold: Bool = false, centered: Bool = false) {
        let attributes: [NSAttributedString.Key:Any] = [.font:NSFont.monospacedDigitSystemFont(ofSize:size,weight:bold ? .semibold:.regular),.foregroundColor:color]
        let string = value as NSString, width = string.size(withAttributes:attributes).width
        string.draw(at:CGPoint(x:centered ? x-width/2:x,y:y),withAttributes:attributes)
    }
    static func line(_ a: CGPoint, _ b: CGPoint, color: NSColor = grid, width: CGFloat = 0.8) {
        let p=NSBezierPath(); p.move(to:a); p.line(to:b); p.lineWidth=width; color.setStroke(); p.stroke()
    }
    static func hits(_ layout: PracticeLayout) -> [PracticeHit] {
        var result: [PracticeHit] = []
        for row in layout.rows { for lane in row.lanes {
            let part=layout.parts[lane.partIndex]
            for cell in row.cells { for atom in cell.measure.atoms[lane.partIndex] {
                let x=cell.x(Double(atom.tick)), time=atom.event.start
                if let top=lane.tabTop {
                    let y: CGFloat
                    if part.family == "drums" { y=lane.rect.minY+top+CGFloat(drumLane(atom.event.pitch))*layout.gap }
                    else if let string=atom.event.string, string>0 && string<=part.tuning.count, atom.event.fret != nil { y=lane.rect.minY+top+CGFloat(string-1)*layout.gap }
                    else { y=lane.rect.minY+top+CGFloat(part.tuning.count)*layout.gap+5 }
                    result.append(PracticeHit(rect:CGRect(x:x-13,y:y-10,width:26,height:20),atom:atom,stem:part.stem,time:time))
                }
                for (i,staff) in lane.staves.enumerated() {
                    if part.family == "piano" && (atom.event.staff.map { $0 != i+1 } ?? ((atom.event.pitch>=60) != (i==0))) { continue }
                    let y=lane.rect.minY+staff.y(atom.event.written_pitch ?? atom.event.pitch,gap:layout.gap)
                    result.append(PracticeHit(rect:CGRect(x:x-12,y:y-10,width:24,height:20),atom:atom,stem:part.stem,time:time))
                }
            } }
        } }
        return result
    }
    static func rhythm(_ groups: [(Int,[PracticeAtom])], cell: PracticeCell, y: CGFloat, gap: CGFloat, color: NSColor) {
        for (tick,atoms) in groups {
            let length=atoms.map { $0.rhythm(cell.measure.quarter) }.max() ?? 4, x=cell.x(Double(tick))
            if length>=16 { continue }
            line(CGPoint(x:x,y:y-16),CGPoint(x:x,y:y+11),color:color,width:1.2)
            if length>=8 { let p=NSBezierPath(ovalIn:CGRect(x:x-4,y:y+8,width:8,height:5)); p.lineWidth=1.1; color.setStroke(); p.stroke() }
            let flags=length<=1 ? 2:(length<=3 ? 1:0)
            let neighbors=groups.filter { $0.0/cell.measure.quarter == tick/cell.measure.quarter && ($0.1.map { $0.rhythm(cell.measure.quarter) }.max() ?? 4)<=3 }
            for flag in 0..<flags {
                let yy=y+11-CGFloat(flag)*5
                if let next=neighbors.first(where: { $0.0>tick }), flag==0 || (next.1.map { $0.rhythm(cell.measure.quarter) }.max() ?? 4)<=1 {
                    line(CGPoint(x:x,y:yy),CGPoint(x:cell.x(Double(next.0)),y:yy),color:color,width:3)
                } else if neighbors.contains(where: { $0.0<tick }) {
                    if flag>0 { line(CGPoint(x:x-7,y:yy),CGPoint(x:x,y:yy),color:color,width:3) }
                } else {
                    let p=NSBezierPath(); p.move(to:CGPoint(x:x,y:yy)); p.curve(to:CGPoint(x:x+8,y:yy-12),controlPoint1:CGPoint(x:x+10,y:yy-2),controlPoint2:CGPoint(x:x+11,y:yy-8)); p.lineWidth=1.5; color.setStroke(); p.stroke()
                }
            }
            if atoms.contains(where: { ($0.event.dots ?? 0)>0 }) || (atoms.allSatisfy { $0.event.note_type == nil } && [3,6,12].contains(length)) { color.setFill(); NSBezierPath(ovalIn:CGRect(x:x+5,y:y+2,width:3,height:3)).fill() }
        }
    }
    static func draw(_ layout: PracticeLayout, dirty: CGRect, position: Double, muted: Set<String> = [], loop: ClosedRange<Double>? = nil, selected: String? = nil) {
        NSColor.white.setFill(); dirty.fill()
        let currentBar=layout.bar(at:position)?.measure.number ?? 0
        for row in layout.rows where row.rect.intersects(dirty) {
            let top=row.rect.minY+36, bottom=row.rect.maxY-8
            if let cell=row.cells.first(where: { $0.measure.number == currentBar }) {
                blue.withAlphaComponent(0.055).setFill(); CGRect(x:cell.rect.minX,y:top-8,width:cell.rect.width,height:bottom-top+8).fill()
            }
            for cell in row.cells {
                text(cell.measure.label,x:cell.rect.minX+8,y:row.rect.minY,size:13,color:cell.measure.number == currentBar ? blue:mutedInk,bold:true)
                text(clockText(cell.measure.start),x:cell.rect.minX+36,y:row.rect.minY+1,size:10,color:mutedInk)
                text("\(cell.measure.beats)/\(cell.measure.beatType)",x:cell.rect.minX+76,y:row.rect.minY+1,size:10,color:mutedInk)
                if let loop {
                    let a=max(cell.measure.start,loop.lowerBound), b=min(cell.measure.end,loop.upperBound)
                    if b>a { let x=cell.x(cell.measure.tick(a)); blue.withAlphaComponent(0.08).setFill(); CGRect(x:x,y:top,width:cell.x(cell.measure.tick(b))-x,height:bottom-top).fill() }
                }
                for tick in cell.measure.beatTicks {
                    let x=cell.x(Double(tick))
                    line(CGPoint(x:x,y:top-6),CGPoint(x:x,y:bottom),color:NSColor(calibratedWhite:0.94,alpha:1),width:0.6)
                    text(String(tick/max(1,cell.measure.quarter*4/cell.measure.beatType)+1),x:x,y:row.rect.minY+19,size:9,color:mutedInk,centered:true)
                }
            }
            for lane in row.lanes {
                let part=layout.parts[lane.partIndex], color=muted.contains(part.stem) ? mutedInk:ink
                text(String(part.displayName.prefix(17)),x:22,y:lane.rect.minY+5,size:12,color:color,bold:true)
                text(part.stringed ? (layout.mode == "notes" ? uiText("Notes", "Ноты"):"TAB"):(part.family == "drums" ? "BD / SN / HH":uiText("Notes", "Ноты")),x:22,y:lane.rect.minY+23,size:9,color:mutedInk)
                for cell in row.cells {
                    let atoms=cell.measure.atoms[lane.partIndex]
                    let groups=Dictionary(grouping:atoms,by:\.tick).sorted { $0.key<$1.key }.map { ($0.key,$0.value) }
                    if let tab=lane.tabTop {
                        let drum=part.family == "drums", strings=drum ? 5:part.tuning.count, y=lane.rect.minY+tab
                        for string in 0..<strings {
                            let yy=y+CGFloat(string)*layout.gap
                            line(CGPoint(x:cell.rect.minX,y:yy),CGPoint(x:cell.rect.maxX,y:yy),color:grid)
                            if cell.measure.number == row.cells.first?.measure.number {
                                text(drum ? ["CYM","HH","TOM","SN","BD"][string]:noteName(part.tuning[strings-1-string]+part.capo),x:78,y:yy-6,size:9,color:mutedInk,centered:true)
                            }
                        }
                        line(CGPoint(x:cell.rect.minX,y:y),CGPoint(x:cell.rect.minX,y:y+CGFloat(strings-1)*layout.gap),color:color,width:1)
                        line(CGPoint(x:cell.rect.maxX,y:y),CGPoint(x:cell.rect.maxX,y:y+CGFloat(strings-1)*layout.gap),color:color,width:1)
                        if atoms.isEmpty {
                            ScoreGlyphs.draw("E4E3",at:CGPoint(x:cell.rect.midX-6,y:y+layout.gap),gap:layout.gap*0.75,color:color)
                        } else {
                            for (_,group) in groups {
                                var used=Set<Int>()
                                for atom in group.sorted(by: { $0.event.velocity>$1.event.velocity }) {
                                    let x=cell.x(Double(atom.tick)), event=atom.event
                                    if drum {
                                        let yy=y+CGFloat(drumLane(event.pitch))*layout.gap
                                        if drumLane(event.pitch)<=1 { line(CGPoint(x:x-4,y:yy-4),CGPoint(x:x+4,y:yy+4),color:color,width:1.5); line(CGPoint(x:x-4,y:yy+4),CGPoint(x:x+4,y:yy-4),color:color,width:1.5) }
                                        else { color.setFill(); NSBezierPath(ovalIn:CGRect(x:x-5,y:yy-3,width:10,height:6)).fill() }
                                    } else if let string=event.string, let fret=event.fret, string>0 && string<=strings {
                                        guard used.insert(string).inserted else { continue }
                                        let yy=y+CGFloat(string-1)*layout.gap, value=event.dead == true ? "×":(atom.continued ? "(\(fret))":String(fret))
                                        let f=(atom.event.grace == true || atom.continued) ? layout.fontSize*0.75:layout.fontSize
                                        let width=max(layout.fontSize,CGFloat(value.count)*f*0.65+4)
                                        NSColor.white.setFill(); CGRect(x:x-width/2,y:yy-f*0.6,width:width,height:f*1.25).fill()
                                        text(value,x:x,y:yy-f*0.64,size:f,color:event.id == selected ? blue:color,bold:false,centered:true)
                                    } else {
                                        text(noteName(event.pitch),x:x,y:y+CGFloat(strings)*layout.gap-2,size:9,color:.systemRed,centered:true)
                                    }
                                }
                            }
                            let rhythmY=y+CGFloat(strings-1)*layout.gap+30
                            rhythm(groups,cell:cell,y:rhythmY,gap:layout.gap,color:color)
                            for (tick,events) in groups {
                                let marks=Set(events.flatMap { $0.event.techniques ?? [] })
                                let x=cell.x(Double(tick))
                                var labels:[String]=[]
                                if marks.contains("palm-mute") { labels.append("P.M.") }
                                if marks.contains("vibrato") { labels.append("∿") }
                                if marks.contains(where: { $0.contains("harmonic") }) { labels.append("◇") }
                                if marks.contains("slide:start") { labels.append("/ gl.") }
                                if marks.contains(where: { $0.hasPrefix("bend:") }) { labels.append("↗"+marks.filter { $0.hasPrefix("bend:") }.sorted().first!.dropFirst(5)) }
                                if marks.contains("hammer-on:start") { labels.append("H") }
                                if marks.contains("pull-off:start") { labels.append("P") }
                                if marks.contains(where: { $0.hasPrefix("tap") }) { labels.append("T") }
                                if let n=events.compactMap({$0.event.tuplet}).first, n>1 { text(String(n),x:x,y:rhythmY+16,size:10,color:color,centered:true) }
                                text(labels.joined(separator:" "),x:x,y:y-30,size:10,color:color,centered:true)
                            }
                        }
                    }
                    for (staffIndex,staff) in lane.staves.enumerated() {
                        let staffTop=lane.rect.minY+staff.top, gap=layout.gap
                        for i in 0..<5 { line(CGPoint(x:cell.rect.minX,y:staffTop+CGFloat(i)*gap),CGPoint(x:cell.rect.maxX,y:staffTop+CGFloat(i)*gap)) }
                        for x in [cell.rect.minX,cell.rect.maxX] { line(CGPoint(x:x,y:staffTop),CGPoint(x:x,y:staffTop+4*gap),color:color,width:1) }
                        if cell.measure.number == row.cells.first?.measure.number {
                            ScoreGlyphs.draw(staff.bass ? "E062":"E050",at:CGPoint(x:70,y:staffTop+(staff.bass ? 1:3)*gap),gap:gap*0.9,color:color)
                        }
                        let notes=atoms.filter { part.family != "piano" || ($0.event.staff.map { $0 == staffIndex+1 } ?? (($0.event.pitch>=60)==(staffIndex==0))) }
                        if notes.isEmpty { ScoreGlyphs.draw("E4E3",at:CGPoint(x:cell.rect.midX-6,y:staffTop+gap),gap:gap*0.75,color:color) }
                        for (tick,events) in Dictionary(grouping:notes,by:\.tick).sorted(by: { $0.key<$1.key }) {
                            let x=cell.x(Double(tick)), minLength=events.map { $0.rhythm(cell.measure.quarter) }.min() ?? 4
                            var ys: [CGFloat]=[]
                            for atom in events {
                                let yy=lane.rect.minY+staff.y(atom.event.written_pitch ?? atom.event.pitch,gap:gap); ys.append(yy)
                                if yy>staffTop+4*gap { var ledger=staffTop+5*gap; while ledger<=yy+1 { line(CGPoint(x:x-9,y:ledger),CGPoint(x:x+9,y:ledger),color:color,width:1); ledger += gap } }
                                if yy<staffTop { var ledger=staffTop-gap; while ledger>=yy-1 { line(CGPoint(x:x-9,y:ledger),CGPoint(x:x+9,y:ledger),color:color,width:1); ledger -= gap } }
                                let glyph=atom.rhythm(cell.measure.quarter)>=16 ? "E0A2":(atom.rhythm(cell.measure.quarter)>=8 ? "E0A3":"E0A4")
                                ScoreGlyphs.draw(glyph,at:CGPoint(x:x-gap*0.45,y:yy),gap:gap*0.8,color:atom.event.id == selected ? blue:color)
                                if [1,3,6,8,10].contains((atom.event.pitch%12+12)%12) { ScoreGlyphs.draw("E262",at:CGPoint(x:x-19,y:yy),gap:gap*0.75,color:color) }
                                if atom.continued { let p=NSBezierPath(); p.move(to:CGPoint(x:x-10,y:yy+10)); p.curve(to:CGPoint(x:x+4,y:yy+10),controlPoint1:CGPoint(x:x-7,y:yy+17),controlPoint2:CGPoint(x:x+1,y:yy+17)); color.setStroke(); p.lineWidth=1; p.stroke() }
                            }
                            if minLength<16, let hi=ys.min(),let low=ys.max() {
                                line(CGPoint(x:x+6,y:low),CGPoint(x:x+6,y:hi-28),color:color,width:1.2)
                                for flag in 0..<(minLength<=1 ? 2:(minLength<=3 ? 1:0)) {
                                    let yy=hi-28+CGFloat(flag)*5
                                    let p=NSBezierPath(); p.move(to:CGPoint(x:x+6,y:yy)); p.curve(to:CGPoint(x:x+13,y:yy+13),controlPoint1:CGPoint(x:x+20,y:yy+4),controlPoint2:CGPoint(x:x+17,y:yy+9)); color.setStroke(); p.lineWidth=1.3; p.stroke()
                                }
                            }
                        }
                    }
                }
            }
            line(CGPoint(x:layout.labelWidth+20,y:bottom+8),CGPoint(x:layout.size.width-20,y:bottom+8),color:NSColor(calibratedWhite:0.9,alpha:1),width:0.5)
        }
        if let cursor=layout.cursor(at:position),cursor.intersects(dirty) {
            blue.setFill(); cursor.fill()
            let p=NSBezierPath(); p.move(to:CGPoint(x:cursor.midX-5,y:cursor.minY-5)); p.line(to:CGPoint(x:cursor.midX+5,y:cursor.minY-5)); p.line(to:CGPoint(x:cursor.midX,y:cursor.minY)); p.close(); p.fill()
        }
    }
}

final class PracticeCanvas: NSView {
    override var isFlipped: Bool { true }
    override var acceptsFirstResponder: Bool { true }
    var scoreLayout: PracticeLayout?
    var hits: [PracticeHit]=[]
    var position=0.0
    var muted=Set<String>()
    var loop: ClosedRange<Double>?
    var selected: String?
    var onSeek: ((Double)->Void)?
    var onEdit: ((String,String)->Void)?
    func configure(_ layout: PracticeLayout) { scoreLayout=layout; hits=PracticePainter.hits(layout); setFrameSize(layout.size); needsDisplay=true }
    override func draw(_ dirtyRect: NSRect) { if let scoreLayout { PracticePainter.draw(scoreLayout,dirty:dirtyRect,position:position,muted:muted,loop:loop,selected:selected) } }
    func setPosition(_ value: Double) {
        guard let layout=scoreLayout else { position=value; return }
        let old=layout.cursor(at:position), new=layout.cursor(at:value)
        if layout.row(at:position)?.index != layout.row(at:value)?.index || layout.bar(at:position)?.measure.number != layout.bar(at:value)?.measure.number {
            if let row=layout.row(at:position) { setNeedsDisplay(row.rect) }; if let row=layout.row(at:value) { setNeedsDisplay(row.rect) }
        } else { if let old { setNeedsDisplay(old.insetBy(dx:-7,dy:-7)) }; if let new { setNeedsDisplay(new.insetBy(dx:-7,dy:-7)) } }
        position=value
    }
    override func mouseDown(with event: NSEvent) {
        window?.makeFirstResponder(self)
        let point=convert(event.locationInWindow,from:nil)
        if let hit=hits.filter({ $0.rect.insetBy(dx:-3,dy:-3).contains(point) }).min(by: { abs($0.rect.midY-point.y)<abs($1.rect.midY-point.y) }) {
            onSeek?(hit.time); if event.clickCount>1 { onEdit?(hit.stem,hit.atom.event.id) }; return
        }
        guard let layout=scoreLayout, let row=layout.rows.first(where: { $0.rect.contains(point) }), let cell=row.cells.first(where: { point.x >= $0.rect.minX && point.x <= $0.rect.maxX }) else { return }
        let ticks=cell.measure.ticks
        let a=ticks.last(where: { cell.x(Double($0))<=point.x }) ?? 0, b=ticks.first(where: { cell.x(Double($0))>=point.x }) ?? cell.measure.length
        let fraction=max(0,min(1,(point.x-cell.x(Double(a)))/max(1,cell.x(Double(b))-cell.x(Double(a)))))
        onSeek?(max(0,min(layout.duration,cell.measure.time(Double(a)+Double(b-a)*Double(fraction)))))
    }
    override func keyDown(with event: NSEvent) {
        guard let layout=scoreLayout else { return }
        if event.keyCode == 123 || event.keyCode == 124 { onSeek?(max(0,min(layout.duration,position+(event.keyCode == 123 ? -1:1)*60/layout.bpm))) }
        else { super.keyDown(with:event) }
    }
}

private final class PracticeScrollView: NSScrollView {
    var onWidth: ((CGFloat)->Void)?
    var onManualScroll: (()->Void)?
    private var lastWidth: CGFloat=0
    override func layout() { super.layout(); let width=contentView.bounds.width; if width>100 && abs(lastWidth-width)>0.5 { lastWidth=width; onWidth?(width) } }
    override func scrollWheel(with event: NSEvent) { onManualScroll?(); super.scrollWheel(with:event) }
}

struct NativePracticeView: NSViewRepresentable {
    let document: PracticeDocument
    let selected: String
    let mode: String
    let zoom: CGFloat
    let position: Double
    let playing: Bool
    let follow: Bool
    let jumpBar: Int
    let jumpToken: Int
    let onSeek: (Double)->Void
    let onEdit: (String,String)->Void
    let onManualScroll: ()->Void
    func makeCoordinator() -> Coordinator { Coordinator() }
    func makeNSView(context: Context) -> NSScrollView {
        let scroll=PracticeScrollView(); scroll.hasVerticalScroller=true; scroll.hasHorizontalScroller=true; scroll.autohidesScrollers=true; scroll.scrollerStyle = .overlay
        scroll.drawsBackground=true; scroll.backgroundColor = .white; scroll.borderType = .noBorder
        scroll.documentView=context.coordinator.canvas
        context.coordinator.scroll=scroll
        scroll.onWidth={ [weak coordinator=context.coordinator] _ in coordinator?.rebuild() }
        return scroll
    }
    func updateNSView(_ scroll: NSScrollView, context: Context) {
        let c=context.coordinator; c.value=self; c.canvas.onSeek=onSeek; c.canvas.onEdit=onEdit
        (scroll as? PracticeScrollView)?.onManualScroll=onManualScroll
        c.rebuild(); c.canvas.setPosition(position)
        let muted=Set(document.project.settings.muted)
        let loop=document.project.settings.loop && document.project.settings.loop_b>document.project.settings.loop_a ? document.project.settings.loop_a...document.project.settings.loop_b:nil
        if c.canvas.muted != muted || c.canvas.loop != loop { c.canvas.muted=muted; c.canvas.loop=loop; c.canvas.needsDisplay=true }
        if c.lastJump != jumpToken { c.lastJump=jumpToken; c.reveal(document.bars.flatMap { $0.indices.contains(jumpBar-1) ? $0[jumpBar-1].audio_start:nil } ?? Double(max(0,jumpBar-1))*240/(document.project.analysis.bpm ?? 120),force:true) }
        else if follow { c.reveal(position,force:false) }
    }
    final class Coordinator {
        let canvas=PracticeCanvas(frame:.zero)
        weak var scroll: NSScrollView?
        var value: NativePracticeView?
        var key=""
        var lastJump=0
        var lastRow = -1
        var rebuilding=false
        func rebuild() {
            guard !rebuilding, let value,let scroll else { return }
            let width=max(420,scroll.contentView.bounds.width)
            let next="\(value.document.id):\(value.selected):\(value.mode):\(value.zoom):\(Int(width))"
            guard next != key else { return }; key=next; rebuilding=true
            canvas.configure(PracticeLayout(document:value.document,selected:value.selected,viewport:width,zoom:value.zoom,mode:value.mode))
            rebuilding=false; lastRow = -1
        }
        func reveal(_ position: Double, force: Bool) {
            guard let scroll,let layout=canvas.scoreLayout,let row=layout.row(at:position),let cursor=layout.cursor(at:position) else { return }
            let visible=scroll.contentView.bounds
            var target=visible.origin
            if force || row.index != lastRow || !visible.intersects(row.rect) { target.y=max(0,min(row.rect.minY-12,max(0,canvas.bounds.height-visible.height))); lastRow=row.index }
            if cursor.minX<visible.minX+8 || cursor.maxX>visible.maxX-12 { target.x=max(0,min(cursor.midX-visible.width*0.4,max(0,canvas.bounds.width-visible.width))) }
            if abs(target.x-visible.minX)>1 || abs(target.y-visible.minY)>1 { scroll.contentView.scroll(to:target); scroll.reflectScrolledClipView(scroll.contentView) }
        }
    }
}
