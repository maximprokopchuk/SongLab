import Foundation
import AVFoundation
import AudioToolbox
import QuartzCore

final class StemPlayer {
    private let engine = AVAudioEngine()
    private let mixer = AVAudioMixerNode()
    private let pitch = AVAudioUnitTimePitch()
    private let click = AVAudioPlayerNode()
    private let offline: Bool
    private var nodes: [String:AVAudioPlayerNode] = [:]
    private var files: [String:AVAudioFile] = [:]
    private var buffers: [AVAudioPCMBuffer] = []
    private var startClock = 0.0, startPosition = 0.0, duration = 0.0
    private var loopA = 0.0, loopB = 0.0
    private var looping = false
    private var countStart = 0.0, countPeriod = 0.5, countBeats = 0
    private(set) var ratio = 1.0
    private(set) var isPlaying = false
    var isLooping: Bool { looping && isPlaying }
    var position = 0.0
    var master: Float = 0.75 { didSet { engine.mainMixerNode.outputVolume = master } }
    var countdown: Int? {
        let t=CACurrentMediaTime()
        guard isPlaying, countBeats>0, t<startClock else { return nil }
        return max(1,min(countBeats,Int(ceil((startClock-max(t,countStart))/countPeriod))))
    }
    private let limiter = AVAudioUnitEffect(audioComponentDescription: AudioComponentDescription(
        componentType:kAudioUnitType_Effect, componentSubType:kAudioUnitSubType_PeakLimiter,
        componentManufacturer:kAudioUnitManufacturer_Apple, componentFlags:0, componentFlagsMask:0))
    init(offline: Bool = false) {
        self.offline=offline
        for node in [mixer,pitch,click,limiter] as [AVAudioNode] { engine.attach(node) }
        let format=AVAudioFormat(standardFormatWithSampleRate:44100,channels:2)!
        engine.connect(mixer,to:pitch,format:format)
        engine.connect(pitch,to:engine.mainMixerNode,format:format)
        engine.connect(click,to:engine.mainMixerNode,format:format)
        engine.connect(engine.mainMixerNode,to:limiter,format:format)
        engine.connect(limiter,to:engine.outputNode,format:format)
        if offline { try? engine.enableManualRenderingMode(.offline,format:format,maximumFrameCount:4096) }
        engine.mainMixerNode.outputVolume=master
        pitch.overlap=8
    }
    func load(_ project: Project, original: Bool) throws {
        pause(); engine.stop(); engine.reset()
        for node in nodes.values { engine.detach(node) }
        nodes.removeAll(); files.removeAll(); buffers.removeAll()
        duration=project.duration; setRate(project.settings.tempo); setPitch(project.settings.semitones)
        for id in (original ? ["original"] : project.tracks.map(\.id)) {
            let file=try AVAudioFile(forReading:project.audioURL(id,original:original)), node=AVAudioPlayerNode()
            engine.attach(node); engine.connect(node,to:mixer,format:file.processingFormat)
            nodes[id]=node; files[id]=file
        }
        position=min(position,duration); update(project,original:original,solo:[])
    }
    func update(_ project: Project, original: Bool, solo: Set<String>) {
        for (id,node) in nodes {
            let muted = !original && (project.settings.muted.contains(id) || (!solo.isEmpty && !solo.contains(id)))
            node.volume=muted ? 0 : Float(original ? 1:(project.settings.gains[id] ?? 1))
        }
    }
    func setRate(_ value: Double) {
        // Re-anchor the source timeline before changing the time-pitch unit.
        let now=CACurrentMediaTime(), p=current()
        if isPlaying && now >= startClock { startPosition=p; startClock=now }
        ratio=max(0.25,min(2,value)); pitch.rate=Float(ratio)
    }
    func setPitch(_ semitones: Int) { pitch.pitch=Float(max(-12,min(12,semitones))*100) }
    func current() -> Double {
        guard isPlaying else { return position }
        let raw=startPosition+max(0,CACurrentMediaTime()-startClock)*ratio
        if looping, raw>=loopB { return loopA+(raw-loopB).truncatingRemainder(dividingBy:loopB-loopA) }
        return min(duration,raw)
    }
    func pause() {
        position=current(); isPlaying=false; countBeats=0
        for node in nodes.values { node.stop() }; click.stop(); buffers.removeAll()
    }
    func seek(_ value: Double) { pause(); position=max(0,min(duration,value)) }
    private func buffer(_ file: AVAudioFile, start: Double, end: Double) throws -> AVAudioPCMBuffer? {
        let rate=file.processingFormat.sampleRate
        let a=min(file.length,max(0,AVAudioFramePosition(start*rate))), b=min(file.length,max(a,AVAudioFramePosition(end*rate)))
        guard b>a, b-a<=Int64(UInt32.max), let result=AVAudioPCMBuffer(pcmFormat:file.processingFormat,frameCapacity:AVAudioFrameCount(b-a)) else { return nil }
        file.framePosition=a; try file.read(into:result,frameCount:AVAudioFrameCount(b-a)); return result
    }
    private func clicks(beats: Int, period: Double, meter: Int) -> AVAudioPCMBuffer {
        let format=AVAudioFormat(standardFormatWithSampleRate:44100,channels:2)!
        let n=max(1,Int(ceil(Double(beats)*period*44100)))
        let result=AVAudioPCMBuffer(pcmFormat:format,frameCapacity:AVAudioFrameCount(n))!; result.frameLength=AVAudioFrameCount(n)
        for c in 0..<2 {
            let samples=result.floatChannelData![c]; samples.initialize(repeating:0,count:n)
            for beat in 0..<beats {
                let offset=Int(Double(beat)*period*44100), frequency=beat % max(1,meter) == 0 ? 1500.0:1000.0
                for i in 0..<min(1600,n-offset) { samples[offset+i]=Float(0.25*sin(2*Double.pi*frequency*Double(i)/44100)*exp(-Double(i)/220)) }
            }
        }
        return result
    }
    func play(settings: MixSettings, bpm: Double = 120, beats: Int = 4, beatType: Int = 4, audioScale: Double = 1, countIn: Bool = true) throws {
        guard !nodes.isEmpty, duration>0 else { return }
        pause(); engine.reset(); setRate(settings.tempo); setPitch(settings.semitones)
        if position>=duration-0.02 { position=0 }
        loopA=max(0,settings.loop_a); loopB=min(duration,settings.loop_b); looping=settings.loop && loopB>loopA+0.1
        if looping && (position<loopA || position>=loopB) { position=loopA }
        for (id,node) in nodes {
            guard let file=files[id] else { continue }
            if looping {
                if let initial=try buffer(file,start:position,end:loopB),let repeated=try buffer(file,start:loopA,end:loopB) {
                    buffers += [initial,repeated]; node.scheduleBuffer(initial,at:nil,options:[]); node.scheduleBuffer(repeated,at:nil,options:[.loops])
                }
            } else {
                let first=min(file.length,AVAudioFramePosition(position*file.processingFormat.sampleRate)), count=max(0,file.length-first)
                if count>0 { node.scheduleSegment(file,startingFrame:first,frameCount:AVAudioFrameCount(count),at:nil) }
            }
        }
        countPeriod=60/max(20,bpm)*4/Double(max(1,beatType))*max(0.2,audioScale)/ratio
        countBeats=countIn ? max(0,min(2,settings.count_in ?? 1))*max(1,beats):0
        let intro=Double(countBeats)*countPeriod, delay=offline ? 0:0.06
        if countBeats>0 { let b=clicks(beats:countBeats,period:countPeriod,meter:beats); buffers.append(b); click.scheduleBuffer(b,at:nil) }
        engine.prepare(); if !engine.isRunning { try engine.start() }
        countStart=CACurrentMediaTime()+delay; startClock=countStart+intro; startPosition=position
        if countBeats>0 { click.play(at:offline ? nil:AVAudioTime(hostTime:mach_absolute_time()+AVAudioTime.hostTime(forSeconds:delay))) }
        // All stems share a single host/sample start, including the silent count-in interval.
        let start=offline ? AVAudioTime(sampleTime:AVAudioFramePosition(intro*44100),atRate:44100):AVAudioTime(hostTime:mach_absolute_time()+AVAudioTime.hostTime(forSeconds:delay+intro))
        for node in nodes.values { node.play(at:start) }; isPlaying=true
    }
    func stop() { pause(); engine.stop(); engine.reset(); position=0 }
    #if SONGLAB_TESTS
    func offlineSamples(_ count: Int) throws -> [Float] {
        let buffer=AVAudioPCMBuffer(pcmFormat:engine.manualRenderingFormat,frameCapacity:4096)!
        var result:[Float]=[], retries=0
        while result.count<count && retries<100 {
            let status=try engine.renderOffline(AVAudioFrameCount(min(4096,count-result.count)),to:buffer)
            if status == .success,let data=buffer.floatChannelData { result.append(contentsOf:UnsafeBufferPointer(start:data[0],count:Int(buffer.frameLength))); retries=0 } else { retries+=1 }
        }
        return result
    }
    #endif
}
