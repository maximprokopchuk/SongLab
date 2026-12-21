"""MIDI export with UTF-8 track names and independent overlapping same-pitch voices."""
def write(path, parts, bpm, ratio=1):
    import mido
    output=mido.MidiFile(type=1,ticks_per_beat=960,charset='utf-8')
    tempo=mido.bpm2tempo(bpm)
    output.tracks.append(mido.MidiTrack([mido.MetaMessage('set_tempo',tempo=tempo)]))
    channels=iter(i for i in range(16) if i!=9)
    for part in parts:
        voices=[]
        for note in sorted(part['notes'],key=lambda n:(n['start'],n['pitch'],n['end'])):
            if not 0<=note['pitch']<=127 or note['end']<=note['start']: continue
            voice=next((v for v in voices if v['ends'].get(note['pitch'],-1)<=note['start']),None)
            if voice is None:
                try: channel=9 if part['drums'] else next(channels)
                except StopIteration: raise ValueError('MIDI допускает 15 мелодических каналов: экспортируйте партии отдельно')
                voice=dict(ends={},channel=channel,events=[]);voices.append(voice)
            for kind,time in [('note_on',note['start']),('note_off',note['end'])]:
                tick=round(mido.second2tick(time/ratio,960,tempo))
                voice['events'].append((tick,kind,note))
            voice['ends'][note['pitch']]=note['end']
        for i,voice in enumerate(voices):
            track=mido.MidiTrack();output.tracks.append(track)
            track.append(mido.MetaMessage('track_name',name=part['name']+(f' · {i+1}' if i else '')))
            track.append(mido.Message('program_change',channel=voice['channel'],program=part['program']))
            clock=0
            for tick,kind,note in sorted(voice['events'],key=lambda e:(e[0],e[1]=='note_on',e[2]['pitch'])):
                track.append(mido.Message(kind,channel=voice['channel'],note=note['pitch'],velocity=max(1,min(127,note['velocity'])) if kind=='note_on' else 0,time=max(0,tick-clock)));clock=tick
    output.save(str(path))
