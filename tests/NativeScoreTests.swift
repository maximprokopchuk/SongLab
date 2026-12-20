import AppKit

@main struct NativeScoreTests {
    static func main() throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("SongLab-score-test-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at:root,withIntermediateDirectories:true)
        defer { try? FileManager.default.removeItem(at:root) }
        let document: EngravedScore
        if CommandLine.arguments.count > 1 {
            document = try JSONDecoder().decode(EngravedScore.self,from:Data(contentsOf:URL(fileURLWithPath:CommandLine.arguments[1])))
        } else {
            let image = NSImage(size:NSSize(width:800,height:1000)); image.lockFocus()
            NSColor.white.setFill(); NSRect(x:0,y:0,width:800,height:1000).fill()
            NSColor.black.setFill()
            for i in 0..<5 { NSRect(x:40,y:400+i*20,width:720,height:2).fill() }
            NSBezierPath(ovalIn:NSRect(x:120,y:418,width:22,height:16)).fill()
            image.unlockFocus()
            let png = root.appendingPathComponent("page.png")
            let bitmap = NSBitmapImageRep(data:image.tiffRepresentation!)!
            try bitmap.representation(using:.png,properties:[:])!.write(to:png)
            document = EngravedScore(id:"native-test",pages:(1...3).map {
                EngravedPage(number:$0,path:png.path,width:800,height:1000,first_bar:($0-1)*4+1,last_bar:$0*4,hits:[])
            },bars:12,duration:24,selected:"all",parts:[],musicxml:"")
        }
        let target = CommandLine.arguments.count > 2 ? URL(fileURLWithPath:CommandLine.arguments[2]) : root.appendingPathComponent("score.pdf")
        try ScorePDF.write(document,title:"SongLab · полная партитура",to:target)
        guard let pdf = CGPDFDocument(target as CFURL), let page = pdf.page(at:1) else { fatalError("Invalid PDF") }
        precondition(pdf.numberOfPages == document.pages.count)
        let width = 595, height = 842
        let context = CGContext(data:nil,width:width,height:height,bitsPerComponent:8,bytesPerRow:width*4,
                                space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
        context.setFillColor(NSColor.white.cgColor); context.fill(CGRect(x:0,y:0,width:width,height:height))
        context.drawPDFPage(page)
        let bytes = context.data!.assumingMemoryBound(to:UInt8.self)
        let dark = stride(from:0,to:width*height*4,by:4).filter { bytes[$0] < 100 && bytes[$0+1] < 100 && bytes[$0+2] < 100 }.count
        precondition(dark > 300,"PDF lost the notation")
        if CommandLine.arguments.count > 3 {
            let image = NSBitmapImageRep(cgImage:context.makeImage()!)
            try image.representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:CommandLine.arguments[3]))
        }
        print("Native score checks passed: \(pdf.numberOfPages) PDF pages, visible notation; no GUI")
    }
}
