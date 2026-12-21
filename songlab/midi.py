"""MIDI channel allocation that preserves overlapping notes of the same pitch."""


def write(path, parts, bpm, ratio=1):
    import pretty_midi
    output = pretty_midi.PrettyMIDI(initial_tempo=bpm, resolution=960)
    melodic_channels = 0
    for part in parts:
        voices = []
        for n in sorted(part['notes'], key=lambda n: (n['start'], n['pitch'], n['end'])):
            if not 0 <= n['pitch'] <= 127 or n['end'] <= n['start']:
                continue
            # Note-off is ambiguous when the same key overlaps on one channel.
            voice = next((v for v in voices if v['ends'].get(n['pitch'], -1) <= n['start']), None)
            if voice is None:
                name = part['name'] + (f" · {len(voices)+1}" if voices else '')
                voice = {'ends': {}, 'instrument': pretty_midi.Instrument(part['program'], is_drum=part['drums'], name=name)}
                voices.append(voice)
                if not part['drums']:
                    melodic_channels += 1
                    if melodic_channels > 15:
                        raise ValueError('MIDI допускает 15 мелодических каналов: экспортируйте партии отдельно')
            voice['instrument'].notes.append(pretty_midi.Note(n['velocity'],n['pitch'],n['start']/ratio,n['end']/ratio))
            voice['ends'][n['pitch']] = n['end']
        output.instruments.extend(v['instrument'] for v in voices)
    output.write(str(path))
