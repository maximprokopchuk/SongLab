"""Compare local engines against annotated WAV files; never uploads recordings.

PYTHONPATH=. python Tools/benchmark-transcription.py DATA_DIRECTORY report.json
Each NAME.json has GuitarSet-style notes: onset_s, offset_s, midi; NAME.wav/.audio
contains the corresponding mono recording. Use SONGLAB_MODELS for local weights.
"""
import argparse
import json
import tempfile
from pathlib import Path

import mir_eval
import numpy as np
import soundfile as sf

from songlab import notation, storage
from songlab.jobs import Job

parser = argparse.ArgumentParser()
parser.add_argument("directory", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--limit", type=int, default=0)
args = parser.parse_args()


def measure(reference, estimated):
    ref = np.array([[n["onset_s"], n["offset_s"], round(n["midi"])] for n in reference])
    est = np.array([[n["start"], n["end"], n["pitch"]] for n in estimated]).reshape(-1, 3)
    def evaluate(offset):
        return mir_eval.transcription.precision_recall_f1_overlap(ref[:, :2], 440 * 2 ** ((ref[:, 2] - 69) / 12),
            est[:, :2], 440 * 2 ** ((est[:, 2] - 69) / 12), offset_ratio=offset)
    precision, recall, f1, _ = evaluate(None)
    return {"onset_f1": f1, "offset_f1": evaluate(.2)[2], "precision": precision, "recall": recall,
            "notes": len(est), "reference_notes": len(ref)}


results = []
with tempfile.TemporaryDirectory(prefix="SongLab-benchmark-") as temporary:
    storage.PROJECTS = Path(temporary)
    for i, metadata in enumerate(sorted(args.directory.glob("*.json"))):
        if args.limit and i >= args.limit:
            break
        info = json.loads(metadata.read_text())
        source = metadata.with_suffix(".wav")
        source = source if source.exists() else metadata.with_suffix(".audio")
        signal, sr = sf.read(source, dtype="float32")
        if signal.ndim > 1:
            signal = signal.mean(axis=1)
        for variant in ("clean", "overdrive"):
            y = signal if variant == "clean" else (.35 * np.tanh(12 * signal)).astype(np.float32)
            item = storage.create(metadata.stem)
            item.update(duration=len(y) / sr, analysis={"bpm": info.get("tempo_bpm", 120)})
            storage.save(item)
            sf.write(storage.project_dir(item["id"]) / "guitar.wav", y, sr, subtype="FLOAT")
            result = {"case": metadata.stem + "-" + variant}
            for engine in ("basic-pitch", "dettato"):
                score = notation.transcribe(Job("benchmark"), item["id"], {"stem": "guitar", "engine": engine})
                result[engine] = measure(info["notes"], score["notes"])
            results.append(result)
            print(json.dumps(result), flush=True)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(results, indent=2))
