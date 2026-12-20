import Foundation
import AVFoundation
import AudioToolbox
import QuartzCore

final class StemPlayer {
    private let engine = AVAudioEngine()
    private let offline: Bool
    private var nodes: [String: AVAudioPlayerNode] = [:]
    private var files: [String: AVAudioFile] = [:]
    private var buffers: [AVAudioPCMBuffer] = []
    private var startClock = 0.0
    private var startPosition = 0.0
    private var duration = 0.0
    private var loopA = 0.0, loopB = 0.0
    private var looping = false
    private(set) var ratio = 1.0
    private(set) var isPlaying = false
    var isLooping: Bool { looping && isPlaying }
    var position = 0.0
    var master: Float = 0.75 { didSet { engine.mainMixerNode.outputVolume = master } }
    private let limiter = AVAudioUnitEffect(audioComponentDescription: AudioComponentDescription(
        componentType: kAudioUnitType_Effect, componentSubType: kAudioUnitSubType_PeakLimiter,
        componentManufacturer: kAudioUnitManufacturer_Apple, componentFlags: 0, componentFlagsMask: 0))

    init(offline: Bool = false) {
        self.offline = offline
        engine.attach(limiter)
        engine.connect(engine.mainMixerNode, to: limiter, format: nil)
        engine.connect(limiter, to: engine.outputNode, format: nil)
        if offline, let format = AVAudioFormat(standardFormatWithSampleRate:44100,channels:2) {
            try? engine.enableManualRenderingMode(.offline,format:format,maximumFrameCount:4096)
        }
        engine.mainMixerNode.outputVolume = master
    }
    func load(_ project: Project, original: Bool) throws {
        pause(); engine.stop()
        for node in nodes.values { engine.detach(node) }
        nodes.removeAll(); files.removeAll(); buffers.removeAll()
        duration = project.duration; ratio = original ? 1 : project.settings.tempo
        let ids = original ? ["original"] : project.tracks.map(\.id)
        for id in ids {
            let file = try AVAudioFile(forReading: project.audioURL(id, original: original))
            let node = AVAudioPlayerNode()
            engine.attach(node); engine.connect(node, to: engine.mainMixerNode, format: file.processingFormat)
            nodes[id] = node; files[id] = file
        }
        position = min(position, duration)
        update(project, original: original, solo: [])
    }
    func update(_ project: Project, original: Bool, solo: Set<String>) {
        for (id, node) in nodes {
            let muted = !original && (project.settings.muted.contains(id) || (!solo.isEmpty && !solo.contains(id)))
            node.volume = muted ? 0 : Float(original ? 1 : (project.settings.gains[id] ?? 1))
        }
    }
    func current() -> Double {
        guard isPlaying else { return position }
        let raw = startPosition + max(0, CACurrentMediaTime() - startClock) * ratio
        if looping, raw >= loopB { return loopA + (raw - loopB).truncatingRemainder(dividingBy: loopB - loopA) }
        return min(duration, raw)
    }
    func pause() {
        position = current(); isPlaying = false
        for node in nodes.values { node.stop() }
        buffers.removeAll()
    }
    func seek(_ value: Double) { pause(); position = max(0, min(duration, value)) }
    private func buffer(_ file: AVAudioFile, start: Double, end: Double) throws -> AVAudioPCMBuffer? {
        let rate = file.processingFormat.sampleRate
        let first = min(file.length, max(0, AVAudioFramePosition(start * rate)))
        let last = min(file.length, max(first, AVAudioFramePosition(end * rate)))
        guard last > first, last-first <= Int64(UInt32.max),
              let result = AVAudioPCMBuffer(pcmFormat: file.processingFormat, frameCapacity: AVAudioFrameCount(last-first)) else { return nil }
        file.framePosition = first; try file.read(into: result, frameCount: AVAudioFrameCount(last-first))
        return result
    }
    func play(settings: MixSettings) throws {
        guard !nodes.isEmpty, duration > 0 else { return }
        pause()
        if position >= duration - 0.02 { position = 0 }
        loopA = max(0, settings.loop_a); loopB = min(duration, settings.loop_b)
        looping = settings.loop && loopB > loopA + 0.1
        if looping && (position < loopA || position >= loopB) { position = loopA }
        for (id, node) in nodes {
            guard let file = files[id] else { continue }
            if looping {
                if let initial = try buffer(file, start: position/ratio, end: loopB/ratio),
                   let repeated = try buffer(file, start: loopA/ratio, end: loopB/ratio) {
                    buffers += [initial, repeated]
                    node.scheduleBuffer(initial, at: nil, options: [])
                    node.scheduleBuffer(repeated, at: nil, options: [.loops])
                }
            } else {
                let first = min(file.length, AVAudioFramePosition(position/ratio*file.processingFormat.sampleRate))
                let count = max(0, file.length-first)
                if count > 0 { node.scheduleSegment(file, startingFrame: first, frameCount: AVAudioFrameCount(count), at: nil) }
            }
        }
        engine.prepare()
        if !engine.isRunning { try engine.start() }
        let delay = 0.06
        let hostTime = mach_absolute_time() + AVAudioTime.hostTime(forSeconds: delay)
        startClock = CACurrentMediaTime() + delay; startPosition = position
        for node in nodes.values { node.play(at: offline ? nil : AVAudioTime(hostTime: hostTime)) }
        isPlaying = true
    }
    func stop() { pause(); engine.stop(); position = 0 }
    #if SONGLAB_TESTS
    func offlineSamples(_ count: Int) throws -> [Float] {
        guard let buffer = AVAudioPCMBuffer(pcmFormat:engine.manualRenderingFormat,frameCapacity:4096) else { return [] }
        var result: [Float] = []
        var retries = 0
        while result.count < count && retries < 100 {
            let frames = AVAudioFrameCount(min(4096,count-result.count))
            let status = try engine.renderOffline(frames,to:buffer)
            if status == .success, let data = buffer.floatChannelData { result.append(contentsOf:UnsafeBufferPointer(start:data[0],count:Int(buffer.frameLength))); retries = 0 }
            else { retries += 1 }
        }
        return result
    }
    #endif
}
