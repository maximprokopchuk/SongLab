import AppKit

enum ScorePDF {
    static func draw(_ page: EngravedPage, title: String, in bounds: CGRect) {
        NSColor.white.setFill(); bounds.fill()
        let attributes: [NSAttributedString.Key:Any] = [.font:NSFont.systemFont(ofSize:12,weight:.medium),.foregroundColor:NSColor.black]
        (title as NSString).draw(in:CGRect(x:bounds.minX+24,y:bounds.maxY-32,width:bounds.width-48,height:20),withAttributes:attributes)
        let caption = uiText("SongLab · bars \(page.first_bar)–\(page.last_bar) · automatic draft · 4/4", "SongLab · такты \(page.first_bar)–\(page.last_bar) · автоматический черновик · 4/4")
        (caption as NSString).draw(in:CGRect(x:bounds.minX+24,y:bounds.minY+12,width:bounds.width-48,height:15),
                                 withAttributes:[.font:NSFont.systemFont(ofSize:8),.foregroundColor:NSColor.darkGray])
        guard let image = NSImage(contentsOfFile:page.path) else { return }
        let scale = min((bounds.width-40)/CGFloat(page.width),(bounds.height-80)/CGFloat(page.height))
        let size = CGSize(width:CGFloat(page.width)*scale,height:CGFloat(page.height)*scale)
        let rect = CGRect(x:bounds.midX-size.width/2,y:bounds.maxY-45-size.height,width:size.width,height:size.height)
        image.draw(in:rect,from:.zero,operation:.sourceOver,fraction:1,respectFlipped:true,hints:[.interpolation:NSImageInterpolation.high])
    }
    static func write(_ document: EngravedScore, title: String, to url: URL) throws {
        guard !document.pages.isEmpty, document.pages.allSatisfy({ NSImage(contentsOfFile:$0.path) != nil }) else { throw CocoaError(.fileReadCorruptFile) }
        let temporary = url.deletingLastPathComponent().appendingPathComponent(".SongLab-\(UUID().uuidString).pdf")
        defer { try? FileManager.default.removeItem(at:temporary) }
        var box = CGRect(x:0,y:0,width:595,height:842)
        guard let context = CGContext(temporary as CFURL,mediaBox:&box,nil) else { throw CocoaError(.fileWriteUnknown) }
        for page in document.pages {
            context.beginPDFPage(nil)
            NSGraphicsContext.saveGraphicsState()
            NSGraphicsContext.current = NSGraphicsContext(cgContext:context,flipped:false)
            draw(page,title:title,in:box)
            NSGraphicsContext.restoreGraphicsState()
            context.endPDFPage()
        }
        context.closePDF()
        if FileManager.default.fileExists(atPath:url.path) { _ = try FileManager.default.replaceItemAt(url,withItemAt:temporary) }
        else { try FileManager.default.moveItem(at:temporary,to:url) }
    }
}

final class EngravedPrintView: NSView {
    let document: EngravedScore
    let title: String
    let pageSize = CGSize(width:595,height:842)
    init(document: EngravedScore, title: String) {
        self.document = document; self.title = title
        super.init(frame:NSRect(x:0,y:0,width:595,height:CGFloat(document.pages.count)*842))
    }
    required init?(coder: NSCoder) { fatalError("init(coder:) is not supported") }
    override func knowsPageRange(_ range: NSRangePointer) -> Bool { range.pointee = NSRange(location:1,length:document.pages.count); return true }
    override func rectForPage(_ page: Int) -> NSRect { NSRect(x:0,y:CGFloat(page-1)*pageSize.height,width:pageSize.width,height:pageSize.height) }
    override func draw(_ dirtyRect: NSRect) {
        for (index,page) in document.pages.enumerated() {
            let rect = rectForPage(index+1)
            if rect.intersects(dirtyRect) { ScorePDF.draw(page,title:title,in:rect) }
        }
    }
}
