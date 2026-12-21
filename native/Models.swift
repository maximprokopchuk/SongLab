import Foundation
import SwiftUI

var stemNames: [String:String] { ["vocals":uiText("Vocals", "Вокал"), "guitar":uiText("Guitar", "Гитара"), "bass":uiText("Bass", "Бас"), "drums":uiText("Drums", "Ударные"), "piano":uiText("Piano", "Клавиши"), "other":uiText("Other", "Остальное"), "original":uiText("Original", "Оригинал")] }
let stemIcons = ["vocals":"mic", "guitar":"guitars", "bass":"waveform", "drums":"circle.grid.2x2", "piano":"pianokeys", "other":"waveform.path", "original":"music.note"]
let accent = Color(red: 0.93, green: 0.71, blue: 0.50)
func stemColor(_ id: String) -> Color {
    switch id {
    case "vocals": return Color(red: 0.76, green: 0.64, blue: 0.85)
    case "guitar": return accent
    case "bass": return Color(red: 0.56, green: 0.73, blue: 0.84)
    case "drums": return Color(red: 0.65, green: 0.77, blue: 0.58)
    case "piano": return Color(red: 0.85, green: 0.78, blue: 0.52)
    default: return Color(red: 0.61, green: 0.75, blue: 0.72)
    }
}
func clockText(_ value: Double) -> String {
    let seconds = max(0, Int(value.isFinite ? value : 0))
    return String(format: "%d:%02d", seconds / 60, seconds % 60)
}
func noteName(_ pitch: Int) -> String {
    let names = ["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"]
    return names[(pitch % 12 + 12) % 12] + "\(pitch / 12 - 1)"
}
struct Stem: Codable, Identifiable {
    var id: String
    var label: String?
    var file: String?
    var waveform: [Double]?
}
struct Analysis: Codable {
    var key: String?
    var root: Int?
    var mode: String?
    var bpm: Double?
    var confidence: Double?
    var estimated: Bool?
}
struct MixSettings: Codable {
    var semitones: Int
    var tempo: Double
    var gains: [String: Double]
    var muted: [String]
    var loop_a: Double
    var loop_b: Double
    var loop: Bool
    var count_in: Int? = nil
    var metronome: Bool? = nil
}
struct TranscriptionSummary: Codable { var count: Int; var file: String; var full: Bool? }
struct Project: Codable, Identifiable {
    var id: String
    var title: String
    var created: Double
    var duration: Double
    var stems: [Stem]
    var analysis: Analysis
    var settings: MixSettings
    var transcriptions: [String: TranscriptionSummary]
    var directory: String
    var waveform: [Double]?
    var render: [String: String]?
    var audio_revision: Double?
    var score_import: ImportedSummary? = nil
    var tracks: [Stem] { stems.isEmpty ? [Stem(id: "original", label: uiText("Original", "Оригинал"), file: "original.wav", waveform: waveform)] : stems }
    func audioURL(_ stem: String, original: Bool = false) -> URL {
        URL(fileURLWithPath: directory).appendingPathComponent(original ? "original.wav" : "\(stem).wav")
    }
    func keyName(original: Bool = false) -> String {
        guard let root = analysis.root else { return analysis.key ?? uiText("Key —", "Тональность —") }
        let shift = settings.semitones
        let names = ["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"]
        return names[((root + shift) % 12 + 12) % 12] + (analysis.mode == "minor" ? uiText(" minor", " минор") : uiText(" major", " мажор"))
    }
}
struct NoteEvent: Codable, Identifiable {
    var id: String
    var start: Double
    var end: Double
    var pitch: Int
    var velocity: Int
    var locked: Bool?
    var string: Int?
    var fret: Int?
    var bar: Int? = nil
    var offset: Double? = nil
    var length: Double? = nil
    var written_pitch: Int? = nil
    var staff: Int? = nil
    var note_type: String? = nil
    var dots: Int? = nil
    var grace: Bool? = nil
    var dead: Bool? = nil
    var techniques: [String]? = nil
    var tie_start: Bool? = nil
    var tie_stop: Bool? = nil
    var tuplet: Int? = nil
}
struct EngravedPart: Codable, Identifiable {
    var stem: String
    var count: Int
    var ready: Bool
    var full: Bool
    var id: String { stem }
}
struct EngravedPage: Codable, Identifiable {
    var number: Int
    var path: String
    var width: Double
    var height: Double
    var first_bar: Int
    var last_bar: Int
    var hits: [EngravedHit]
    var id: Int { number }
}
struct EngravedHit: Codable, Identifiable {
    var id: String
    var note_id: String
    var stem: String
    var x: Double
    var y: Double
    var time: Double
}
struct EngravedScore: Codable {
    var id: String
    var pages: [EngravedPage]
    var bars: Int
    var duration: Double
    var selected: String
    var parts: [EngravedPart]
    var musicxml: String
}
struct ScoreDocument: Codable {
    var engraving: EngravedScore
    var project: Project
}
struct PracticePart: Codable, Identifiable {
    var stem: String
    var notes: [NoteEvent]
    var tuning: [Int]
    var capo: Int
    var max_fret: Int
    var ready: Bool
    var full: Bool
    var semitones: Int?
    var start: Double?
    var end: Double?
    var model: String?
    var name: String? = nil
    var kind: String? = nil
    var audio_stem: String? = nil
    var clefs: [String:ScoreClef]? = nil
    var id: String { stem }
    var family: String { kind ?? stem }
    var displayName: String { name ?? stemNames[stem] ?? stem }
    var stringed: Bool { family == "guitar" || family == "bass" }
    var hasTab: Bool { notes.contains { $0.string != nil && $0.fret != nil } }

}
struct PracticeDocument: Codable {
    var id: String
    var project: Project
    var parts: [PracticePart]
    var bars: [ScoreBar]? = nil
    var sync: ScoreSync? = nil
    var source_name: String? = nil
    var score_duration: Double? = nil
}
struct ImportedSummary: Codable { var name: String; var parts: Int; var bars: Int }
struct ScoreClef: Codable { var sign: String; var octave: Int }
struct SyncAnchor: Codable, Identifiable { var score: Double; var audio: Double; var id: Double { score } }
struct ScoreSync: Codable { var anchors: [SyncAnchor]; var method: String }
struct BarPoint: Codable { var offset: Double; var score: Double; var audio: Double }
struct ScoreBar: Codable {
    var index: Int; var number: String; var beat: Double; var length: Double
    var beats: Int; var beat_type: Int; var bpm: Double
    var start: Double; var end: Double; var audio_start: Double; var audio_end: Double
    var points: [BarPoint]? = nil
    func scoreTime(_ offset: Double) -> Double {
        guard let points,points.count>=2 else { return start+(end-start)*offset/length }
        let a=points.last(where: { $0.offset<=offset }) ?? points[0]
        let b=points.first(where: { $0.offset>offset }) ?? points.last!
        return a.score+(b.score-a.score)*(offset-a.offset)/max(0.00001,b.offset-a.offset)
    }
}
func decode<T: Decodable>(_ type: T.Type, _ value: Any) throws -> T {
    try JSONDecoder().decode(type, from: JSONSerialization.data(withJSONObject: value))
}
func encodeObject<T: Encodable>(_ value: T) throws -> Any { try JSONSerialization.jsonObject(with: JSONEncoder().encode(value)) }
