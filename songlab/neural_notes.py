"""Offline note inference for separated stems. Model weights never download at runtime."""
import os
from pathlib import Path

import numpy as np

from . import storage

ENGINE = "Dettato 2.0.1 · transcriber + evidence"
GUITAR_ENGINE = "Dettato 2.0.1 · stereo consensus v1"
_pitched = None
_drums = None


def weights():
    root = Path(os.environ.get("SONGLAB_MODELS", str(storage.MODELS))) / "dettato"
    os.environ["DETTATO_WEIGHTS"] = str(root)
    return root


def device():
    import torch
    return "mps" if torch.backends.mps.is_available() else "cpu"


def pitched_models():
    global _pitched
    if _pitched is None:
        import torch
        from dettato.transcriber import Transcriber
        from dettato.evidence import EvidenceRepairer
        weights()
        torch.set_num_threads(min(6, os.cpu_count() or 2))
        target = device()
        _pitched = Transcriber.from_pretrained(target), EvidenceRepairer.from_pretrained(target)
    return _pitched


def drum_model():
    global _drums
    if _drums is None:
        from dettato.drums import DrumTranscriber
        weights()
        _drums = DrumTranscriber.from_pretrained(device())
    return _drums


def merge_duplicates(notes):
    """Merge two-head estimates of the same event, preserving separate reattacks.

    Onsets must be within 30 ms AND intervals must overlap by >80% of the longer
    duration. A quick same-pitch reattack has little overlap and stays separate.
    This is for an already separated stem, not independent voices in a full mix.
    """
    result = []
    recent = {}
    for event in sorted(notes, key=lambda n: (n["start"], n["pitch"])):
        candidates = recent.setdefault(event["pitch"], [])
        candidates[:] = [n for n in candidates if event["start"] - n["start"] <= .03]
        prior = next((n for n in candidates if min(n["end"], event["end"]) - max(n["start"], event["start"]) >
                      .8 * max(n["end"] - n["start"], event["end"] - event["start"])), None)
        if prior is not None:
            prior["start"] = min(prior["start"], event["start"])
            prior["end"] = max(prior["end"], event["end"])
            prior["confidence"] = max(prior.get("confidence", 0), event.get("confidence", 0))
        else:
            item = dict(event)
            result.append(item)
            candidates.append(item)
    return result


def pitched(job, samples, sr, low, high, sensitivity=.5):
    import soxr
    job.report(4, "Загрузка локальной модели Dettato…")
    transcriber, repairer = pitched_models()
    x = soxr.resample(samples, sr, 16000, quality="HQ").astype(np.float32) if sr != 16000 else samples
    duration = len(x) / 16000
    original = transcriber.windows
    highest = 5.0
    passes = 0

    def windows(audio, *args, **kwargs):
        nonlocal highest, passes
        passes += 1
        for batch in original(audio, *args, **kwargs):
            seconds = min(duration, max(0, (max(batch[0]) - 64000) / 16000 + 8))
            highest = max(highest, min(85, 8 + seconds / max(.1, duration) * 77))
            job.report(highest, f"Dettato · {'уточнение' if passes > 1 else 'ноты'} · {seconds:.0f} / {duration:.0f} с")
            yield batch

    def check_model(module, inputs):
        job.report(90, "Проверка и исправление нот по аудио…")

    transcriber.windows = windows
    hook = repairer.model.register_forward_pre_hook(check_model)
    old_thresholds = repairer.keep_th, repairer.insert_th
    repairer.keep_th = float(np.clip(.4 + (sensitivity - .5) * .8, .1, .9))
    repairer.insert_th = float(np.clip(.6 + (sensitivity - .5) * .8, .1, .95))
    try:
        repaired, _, _ = repairer(transcriber, x)
    finally:
        transcriber.windows = original
        hook.remove()
        repairer.keep_th, repairer.insert_th = old_thresholds
    job.check()
    notes = []
    for start, end, pitch, confidence in zip(repaired["onset"], repaired["offset"], repaired["pitch"], repaired["score"]):
        start, end, pitch = max(0, float(start)), min(duration, float(end)), int(pitch)
        if end > start and low <= pitch <= high:
            notes.append({"start": start, "end": end, "pitch": pitch, "velocity": 90,
                          "confidence": float(confidence), "locked": False})
    return merge_duplicates(notes)


def consensus(streams, minimum=.7):
    """One event per stream can support a candidate; keep two agreeing streams.

    This verifies pitch/attack consistency, not performer identity. Scores are
    model scores, not calibrated probabilities. Never merge same-stream reattacks.
    """
    groups = []
    by_pitch = {}
    for stream, notes in enumerate(streams):
        used = set()
        for event in sorted(notes, key=lambda n: (n['start'], n['pitch'])):
            candidates = [(abs(event['start']-groups[i][0][1]['start']), i) for i in by_pitch.get(event['pitch'], [])
                          for g in [groups[i]]
                          if i not in used and all(s != stream for s, _ in g)
                          and event['pitch'] == g[0][1]['pitch'] and abs(event['start']-g[0][1]['start']) <= .04
                          and min(event['end'],g[0][1]['end']) > max(event['start'],g[0][1]['start'])]
            if candidates:
                _, index = min(candidates)
                groups[index].append((stream,event)); used.add(index)
            else:
                by_pitch.setdefault(event['pitch'], []).append(len(groups))
                groups.append([(stream,event)])
    result = []
    for group in groups:
        if len(group) < 2:
            continue
        score = float(np.mean([n['confidence'] for _, n in group]))
        if score < minimum:
            continue
        event = dict(group[0][1])
        event.update(start=float(np.median([n['start'] for _,n in group])),
                     end=float(np.median([n['end'] for _,n in group])), confidence=score)
        if event['end'] > event['start']:
            result.append(event)
    return sorted(result,key=lambda n:(n['start'],n['pitch']))


def guitar(job, samples, sr, low, high, sensitivity=.5):
    minimum = float(np.clip(.7 + sensitivity - .5, .4, .95))
    mono = samples.mean(axis=1)
    # Mono recordings do not gain evidence by being inferred three identical times.
    difference = np.mean(np.abs(samples[:,0]-samples[:,-1]))
    level = np.mean(np.abs(samples))
    if samples.shape[1] == 1 or difference < max(1e-7, level*.01):
        return [n for n in pitched(job,mono,sr,low,high,.5) if n['confidence'] >= minimum]
    streams = []
    class PassJob:
        def __init__(self,index,label): self.index,self.label=index,label
        def check(self): job.check()
        def report(self,progress,message):
            job.report((self.index+progress/100)*100/3,f"Гитара · {self.label} · {message}")
    for i,(signal,label) in enumerate([(mono,'сведение'),(samples[:,0],'левый канал'),(samples[:,1],'правый канал')]):
        job.check()
        streams.append([] if np.max(np.abs(signal),initial=0) < 1e-5 else pitched(PassJob(i,label),signal,sr,low,high,.5))
    return consensus(streams,minimum)


def drums(job, samples, sr):
    job.report(5, "Загрузка модели ударных Dettato…")
    model = drum_model()
    # Bounded windows with context keep memory and cancellation predictable on Macs.
    result = []
    duration = len(samples) / sr
    for start in np.arange(0, duration, 20):
        job.report(10 + 80 * start / max(.1, duration), f"Ударные Dettato · {start:.0f} / {duration:.0f} с")
        a, b = max(0, start - 2), min(duration, start + 22)
        for hit in model.transcribe(samples[int(a * sr):int(b * sr)], sr):
            onset = a + hit["onset"]
            if start <= onset < min(duration, start + 20):
                result.append({"start": onset, "end": min(duration, a + hit["offset"]), "pitch": int(hit["pitch"]),
                               "velocity": max(1, min(127, round(hit["velocity"] * 127))), "locked": False})
    return result


def transcribe(job, project_id, options):
    import soundfile as sf
    from . import notation
    project = storage.load(project_id)
    stem = options["stem"]
    start = float(options.get("start", 0))
    end = min(float(options.get("end", 0)) or project["duration"], project["duration"])
    if start < 0 or end <= start:
        raise ValueError("Укажите непустой фрагмент")
    source = storage.project_dir(project_id) / f"{stem}.wav"
    if not source.exists():
        raise ValueError("Сначала разделите песню на партии")
    with sf.SoundFile(source) as file:
        sr = file.samplerate
        file.seek(int(start * sr))
        samples = file.read(int((end - start) * sr), dtype="float32", always_2d=True)
    tuning = options.get("tuning", notation.default_tuning(stem))
    capo = options.get("capo", 0)
    low, high = (min(tuning) + capo, max(tuning) + capo + options.get("max_fret", 24)) if stem in ("guitar", "bass") else (21, 108)
    silent = not samples.size or np.max(np.abs(samples)) < 1e-5
    if silent:
        events = []
    elif stem == 'guitar':
        events = guitar(job,samples,sr,low,high,options.get('sensitivity',.5))
    else:
        mono = samples.mean(axis=1)
        events = drums(job,mono,sr) if stem == 'drums' else pitched(job,mono,sr,low,high,options.get('sensitivity',.5))
    for index, event in enumerate(sorted(events, key=lambda n: (n["start"], n["pitch"]))):
        event.update(id=str(index), start=round(event["start"] + start, 4), end=min(end, round(event["end"] + start, 4)))
    data = {"stem": stem, "notes": events, "tuning": tuning, "capo": capo, "max_fret": options.get("max_fret", 24),
            "start": start, "end": end, "model": "Dettato 2.0.1 · drums" if stem == "drums" else GUITAR_ENGINE if stem == 'guitar' else ENGINE, "draft": True}
    job.check()
    notation.save(project_id, stem, data)
    job.report(96, f"Распознано {len(events)} нот · Dettato")
    return notation.view(project_id, stem)
