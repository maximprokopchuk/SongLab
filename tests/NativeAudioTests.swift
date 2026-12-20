import Foundation
import AVFoundation

@main struct NativeAudioTests {
    static func main() throws {
        let fixture = CommandLine.arguments.count > 1 ? URL(fileURLWithPath:CommandLine.arguments[1]) : try makeFixture()
        var p = try JSONDecoder().decode(Project.self,from:Data(contentsOf:fixture))
        precondition(p.tracks.count == 2 && p.analysis.bpm == 120)
        precondition(clockText(125) == "2:05")
        let audio = StemPlayer(offline:true)
        try audio.load(p,original:false)
        try audio.play(settings:p.settings)
        let cancelled = try audio.offlineSamples(22050)
        precondition(cancelled.count == 22050)
        let peak = cancelled.map { abs($0) }.max() ?? 1
        precondition(peak < 0.0001,"Stems did not start in sample alignment: \(peak)")
        audio.stop()
        p.settings.muted = ["bass"]
        try audio.load(p,original:false)
        audio.update(p,original:false,solo:[])
        try audio.play(settings:p.settings)
        let solo = try audio.offlineSamples(22050)
        precondition((solo.map { abs($0) }.max() ?? 0) > 0.01,"Mute removed the wrong signal")
        audio.stop()
        p.settings.loop = true; p.settings.loop_a = 0.25; p.settings.loop_b = 0.75
        try audio.load(p,original:false)
        audio.update(p,original:false,solo:[])
        try audio.play(settings:p.settings)
        let loop = try audio.offlineSamples(88200)
        precondition(loop.count == 88200)
        let tail = loop.suffix(22050)
        let power = tail.reduce(0.0) { $0 + Double($1*$1) } / Double(tail.count)
        precondition(power > 0.0001,"Loop stopped after the source ended")
        audio.stop()
        print("Native audio checks passed: aligned stems, mute, continuous loop; no GUI or device playback")
    }
    static func makeFixture() throws -> URL {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("SongLab-test-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at:root,withIntermediateDirectories:true)
        let format = AVAudioFormat(standardFormatWithSampleRate:44100,channels:2)!
        let buffer = AVAudioPCMBuffer(pcmFormat:format,frameCapacity:44100)!
        buffer.frameLength = 44100
        for (name,sign) in [("guitar",1.0),("bass",-1.0),("original",0.0)] {
            for channel in 0..<2 { for frame in 0..<44100 {
                buffer.floatChannelData![channel][frame] = Float(sin(Double(frame)/44100*2*Double.pi*440)*0.1*sign)
            } }
            try AVAudioFile(forWriting:root.appendingPathComponent("\(name).wav"),settings:format.settings).write(from:buffer)
        }
        let object: [String:Any] = ["id":String(repeating:"0",count:32),"title":"Native test","created":0,"duration":1,
            "stems":[["id":"guitar"],["id":"bass"]],"analysis":["bpm":120],"transcriptions":[:],"directory":root.path,
            "settings":["semitones":0,"tempo":1,"gains":[:],"muted":[],"loop_a":0,"loop_b":1,"loop":false]]
        let path = root.appendingPathComponent("project.json")
        try JSONSerialization.data(withJSONObject:object).write(to:path)
        return path
    }
}
