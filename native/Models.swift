import Foundation
import SwiftUI

let stemNames = ["vocals":"Вокал", "guitar":"Гитара", "bass":"Бас", "drums":"Ударные", "piano":"Клавиши", "other":"Остальное", "original":"Оригинал"]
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
    var tracks: [Stem] { stems.isEmpty ? [Stem(id: "original", label: "Оригинал", file: "original.wav", waveform: waveform)] : stems }
    func audioURL(_ stem: String, original: Bool = false) -> URL {
        URL(fileURLWithPath: directory).appendingPathComponent(original ? "original.wav" : (render?[stem] ?? "\(stem).wav"))
    }
    func keyName(original: Bool = false) -> String {
        guard let root = analysis.root else { return analysis.key ?? "Тональность —" }
        let shift = original ? 0 : settings.semitones
        let names = ["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"]
        return names[((root + shift) % 12 + 12) % 12] + (analysis.mode == "minor" ? " minor" : " major")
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
}
struct Score: Codable {
    var stem: String
    var notes: [NoteEvent]
    var tuning: [Int]
    var capo: Int
    var max_fret: Int
    var semitones: Int?
    var start: Double?
    var end: Double?
    var draft: Bool?
    var barCount: Int { max(1, Int(ceil((notes.map(\.end).max() ?? 0) * 2 / 4))) }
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
    var score: Score?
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
    var id: String { stem }
    var stringed: Bool { stem == "guitar" || stem == "bass" }
    var score: Score { Score(stem:stem,notes:notes,tuning:tuning,capo:capo,max_fret:max_fret,semitones:semitones,start:start,end:end,draft:true) }
}
struct PracticeDocument: Codable {
    var id: String
    var project: Project
    var parts: [PracticePart]
}
struct TuningChoice: Identifiable {
    var id: String
    var name: String
    var notes: [Int]
}
let tunings: [TuningChoice] = [
    .init(id: "standard", name: "Standard · E A D G B E", notes: [40,45,50,55,59,64]),
    .init(id: "dropd", name: "Drop D · D A D G B E", notes: [38,45,50,55,59,64]),
    .init(id: "dropc", name: "Drop C · C G C F A D", notes: [36,43,48,53,57,62]),
    .init(id: "dstandard", name: "D Standard", notes: [38,43,48,53,57,62]),
    .init(id: "bass", name: "Bass · E A D G", notes: [28,33,38,43]),
    .init(id: "seven", name: "7-string · B E A D G B E", notes: [35,40,45,50,55,59,64])
]
func decode<T: Decodable>(_ type: T.Type, _ value: Any) throws -> T {
    try JSONDecoder().decode(type, from: JSONSerialization.data(withJSONObject: value))
}
func encodeObject<T: Encodable>(_ value: T) throws -> Any { try JSONSerialization.jsonObject(with: JSONEncoder().encode(value)) }
