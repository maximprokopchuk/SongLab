"""Read a pitched MusicXML reference without counting duplicated TAB cue staves."""
from pathlib import Path
import xml.etree.ElementTree as ET


def read_score(path):
    root = ET.parse(path).getroot()
    if root.findall('.//repeat'):
        raise ValueError('Unfold MusicXML repeats before evaluating')
    if root.findall('.//transpose'):
        raise ValueError('Export MusicXML in concert pitch without transpose declarations')
    names = {p.get('id'): p.findtext('part-name') for p in root.findall('part-list/score-part')}
    result = {}
    for part in root.findall('part'):
        divisions, beats, beat_type = 1, 4, 4
        base = 0.0
        events, bars, tempos, active = [], [], [], {}
        for measure in part.findall('measure'):
            cursor, furthest, previous = 0.0, 0.0, 0.0
            bars.append({'number': int(measure.get('number')), 'beat': base})
            for child in measure:
                if child.tag == 'attributes':
                    divisions = int(child.findtext('divisions', divisions))
                    for time in child.findall('time')[:1]:
                        beats, beat_type = int(time.findtext('beats')), int(time.findtext('beat-type'))
                elif child.tag == 'direction':
                    sound = child.find('sound')
                    if sound is not None and sound.get('tempo'):
                        tempos.append((base + cursor, float(sound.get('tempo'))))
                elif child.tag in ('backup', 'forward'):
                    cursor += (-1 if child.tag == 'backup' else 1) * int(child.findtext('duration')) / divisions
                    furthest = max(furthest, cursor)
                elif child.tag == 'note':
                    duration = int(child.findtext('duration', '0')) / divisions
                    onset = previous if child.find('chord') is not None else cursor
                    if child.find('chord') is None:
                        previous = cursor
                        cursor += duration
                    furthest = max(furthest, onset + duration)
                    pitch = child.find('pitch')
                    if pitch is None or child.findtext('staff', '1') != '1' or child.find('cue') is not None:
                        continue
                    midi = (int(pitch.findtext('octave')) + 1) * 12 + {'C':0,'D':2,'E':4,'F':5,'G':7,'A':9,'B':11}[pitch.findtext('step')] + int(pitch.findtext('alter', '0'))
                    on, off = base + onset, base + onset + duration
                    key = (child.findtext('voice', '1'), midi)
                    ties = {e.get('type') for e in child.findall('tie')}
                    if 'stop' in ties and key in active and abs(active[key]['end_beat'] - on) < .001:
                        event = active[key]
                        event['end_beat'] = off
                    else:
                        event = {'beat':on, 'end_beat':off, 'pitch':midi, 'bar':bars[-1]['number'],
                                 'dead': child.findtext('notehead') == 'x',
                                 'harmonic': child.find('.//harmonic') is not None,
                                 'bend': child.find('.//bend') is not None,
                                 'voice': key[0]}
                        events.append(event)
                    if 'start' in ties:
                        active[key] = event
                    else:
                        active.pop(key, None)
            base += max(furthest, beats * 4 / beat_type)
        result[part.get('id')] = {'name':names[part.get('id')], 'events':events, 'bars':bars, 'tempos':tempos, 'beats':base}
    tempos = sorted({t for p in result.values() for t in p['tempos']})
    if not tempos or tempos[0][0] != 0:
        tempos.insert(0, (0, 120))
    def seconds(beat):
        value = 0.0
        for i, (start, bpm) in enumerate(tempos):
            if beat <= start:
                break
            end = min(beat, tempos[i+1][0]) if i+1 < len(tempos) else beat
            value += (end-start)*60/bpm
        return value
    for part in result.values():
        for event in part['events']:
            event.update(start=seconds(event['beat']), end=seconds(event['end_beat']))
        for bar in part['bars']:
            bar['start'] = seconds(bar['beat'])
        part['seconds'] = seconds(part['beats'])
    return result


def reference_notes(score, parts, time_map=None):
    import numpy as np
    def seconds(value):
        return float(np.interp(value, time_map['score_time'], time_map['audio_time'])) if time_map else value
    events = []
    for key in parts:
        for n in score[key]['events']:
            if not n['dead'] and n['end'] > n['start']:
                events.append(dict(n, start=seconds(n['start']), end=seconds(n['end'])))
    # A separated guitar stem has no performer identities: simultaneous unisons
    # across the two reference parts count once. This does not evaluate fingering.
    union = []
    for n in sorted(events, key=lambda n: (n['start'], n['pitch'])):
        prior = next((x for x in reversed(union[-30:]) if x['pitch'] == n['pitch'] and abs(n['start']-x['start']) < .01), None)
        if prior:
            prior['end'] = max(prior['end'], n['end'])
        else:
            union.append(dict(n))
    return union


def metrics(reference, estimated, tolerance=.05, offsets=False):
    import numpy as np
    import mir_eval
    def arrays(notes):
        intervals = np.array([[n['start'], n['end']] for n in notes], dtype=float).reshape(-1, 2)
        pitches = np.array([440 * 2**((n['pitch']-69)/12) for n in notes])
        return intervals, pitches
    ri, rp = arrays(reference); ei, ep = arrays(estimated)
    matched = mir_eval.transcription.match_notes(ri, rp, ei, ep, onset_tolerance=tolerance,
                                               offset_ratio=.2 if offsets else None)
    count = len(matched)
    precision = count/len(estimated) if estimated else 0
    recall = count/len(reference) if reference else 0
    return dict(precision=precision, recall=recall, f1=2*count/(len(reference)+len(estimated)) if reference or estimated else 0,
                matched=count, extra=len(estimated)-count, missing=len(reference)-count,
                reference_notes=len(reference), estimated_notes=len(estimated))
