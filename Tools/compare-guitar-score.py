"""Compare local SongLab note JSON against an explicitly supplied MusicXML export.

Does not import the reference into a project, train a model, or upload any data.
The optional time map must come from score/audio alignment, not estimated notes.
"""
import argparse
import hashlib
import json
from pathlib import Path

from songlab.quality import read_score, reference_notes, metrics

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('score', type=Path)
parser.add_argument('notes', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('--parts', nargs='+', required=True)
parser.add_argument('--time-map', type=Path)
args = parser.parse_args()
score = read_score(args.score)
alignment = json.loads(args.time_map.read_text()) if args.time_map else None
reference = reference_notes(score, args.parts, alignment)
data = json.loads(args.notes.read_text())
notes = data['notes'] if isinstance(data, dict) else data
report = {'reference_sha256': hashlib.sha256(args.score.read_bytes()).hexdigest(),
          'prediction_sha256': hashlib.sha256(args.notes.read_bytes()).hexdigest(),
          'parts': {key:score[key]['name'] for key in args.parts},
          'alignment': {k:v for k,v in alignment.items() if k not in ('score_time','audio_time')} if alignment else None,
          'onset_50ms': metrics(reference, notes),
          'onset_100ms': metrics(reference, notes, tolerance=.1),
          'offset_100ms': metrics(reference, notes, tolerance=.1, offsets=True), 'windows': []}
end = max([n['end'] for n in reference+notes], default=0)
for a in range(0, int(end)+1, 20):
    ref = [n for n in reference if a <= n['start'] < a+20]
    est = [n for n in notes if a <= n['start'] < a+20]
    report['windows'].append(dict(start=a, end=min(end,a+20), **metrics(ref,est,tolerance=.1)))
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2))
print(json.dumps({k:v for k,v in report.items() if k != 'windows'},ensure_ascii=False,indent=2))
