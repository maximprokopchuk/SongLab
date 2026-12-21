"""Generate a small, synthetic practice session for offscreen documentation shots."""
import json
import math
import random

rng = random.Random(37)
def envelope(index):
    peaks = []
    for i in range(768):
        beat = i % (6 + index * 2)
        phrase = (1 + math.sin(i / 23 + index)) / 3 + .3
        peaks.append(round(phrase * (.35 + rng.random()) / (1 + beat * .2), 3))
    return peaks

stems = [dict(id=name, waveform=envelope(i)) for i, name in
         enumerate(('vocals', 'guitar', 'bass', 'drums', 'piano', 'other'))]
bars = [dict(index=i, number=str(i + 1), beat=4*i, length=4, beats=4,
             beat_type=4, bpm=120, start=2*i, end=2*i+2, audio_start=2*i, audio_end=2*i+2)
        for i in range(16)]
parts = []
for name, label, family, pattern in (
    ('lead', 'Lead guitar', 'guitar', [(2,5),(2,8),(1,5),(1,7),(1,8),(1,7),(2,8),(2,5)]),
    ('rhythm', 'Rhythm guitar', 'guitar', [(6,0),(5,2),(4,2),(3,0),(2,0),(3,0),(4,2),(5,2)]),
    ('bass', 'Bass', 'bass', [(4,0),(4,0),(4,3),(4,0),(3,2),(3,0),(4,3),(4,0)])):
    tuning = [28,33,38,43] if family=='bass' else [40,45,50,55,59,64]
    notes = []
    for i in range(len(bars)*8):
        string, fret = pattern[i % 8]
        if (i // 8) % 4 in (1,3):
            fret += 2
        notes.append(dict(id=f'{name}-{i}', start=i*.25, end=(i+1)*.25,
                          pitch=tuning[-string]+fret, velocity=93, string=string,
                          fret=fret, bar=i//8, offset=(i%8)*.5, length=.5))
    parts.append(dict(stem=name, name=label, kind=family, audio_stem=family,
                      notes=notes, tuning=tuning, capo=0, max_fret=24, ready=True, full=True))
project = dict(id='a'*32, title='Em · Night Train', created=0, duration=32, stems=stems,
               waveform=envelope(1), analysis=dict(bpm=120, root=4, mode='minor'),
               settings=dict(semitones=0, tempo=.75, gains={'drums':.85,'bass':.7,'piano':.65},
                             muted=['guitar'], loop_a=0, loop_b=8, loop=True, count_in=1),
               score_import=dict(name='Night Train.musicxml', parts=len(parts), bars=len(bars)),
               transcriptions={}, directory='')
print(json.dumps(dict(id='preview', project=project, parts=parts, bars=bars,
                      source_name='Night Train.musicxml', score_duration=32,
                      sync=dict(method='manual', anchors=[dict(score=t,audio=t) for t in (0,24)]))))
