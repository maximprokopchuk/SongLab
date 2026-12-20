"""Local neural transcription, playable tab assignment, editable note events, MIDI/MusicXML."""
import copy
import itertools
import json
import math
from pathlib import Path

import numpy as np

from . import audio, storage

STANDARD = [40, 45, 50, 55, 59, 64]  # low to high; conventional string 1 is the highest
_pitch_model = None


def tabulate(notes, tuning=None, capo=0, max_fret=24):
    tuning = tuning or STANDARD
    result = copy.deepcopy(notes)
    groups = []
    for note in sorted(result, key=lambda x: (x["start"], x["pitch"])):
        if not groups or note["start"] - groups[-1][0]["start"] > 0.045:
            groups.append([])
        groups[-1].append(note)
    previous_position = 3.0
    for group in groups:
        choices = []
        for note in group:
            candidates = []
            for index, open_pitch in enumerate(tuning):
                fret = note["pitch"] - open_pitch - capo
                if 0 <= fret <= max_fret:
                    candidates.append((len(tuning) - index, int(fret)))
            if note.get("locked") and (note.get("string"), note.get("fret")) in candidates:
                candidates = [(note["string"], note["fret"])]
            candidates.sort(key=lambda p: abs(p[1] - previous_position) + p[1] * 0.08)
            choices.append(candidates[:4] or [None])
        best, best_score = None, float("inf")
        # Bound dense/polyphonic passages; unassignable notes remain visible for correction.
        for combination in itertools.islice(itertools.product(*choices), 4096):
            positions = [position for position in combination if position]
            if len({position[0] for position in positions}) != len(positions):
                continue
            frets = [p[1] for p in positions if p[1] > 0]
            center = float(np.mean(frets)) if frets else previous_position
            spread = max(frets) - min(frets) if frets else 0
            score = spread * 2 + abs(center - previous_position) + center * 0.1
            if score < best_score:
                best, best_score = combination, score
        if best is None:
            # Keep as many notes as possible rather than silently dropping a dense chord.
            used = set()
            best = []
            for candidates in choices:
                position = next((p for p in candidates if p and p[0] not in used), None)
                best.append(position)
                if position:
                    used.add(position[0])
        for note, position in zip(group, best):
            note["string"], note["fret"] = position if position else (None, None)
        frets = [p[1] for p in best if p and p[1]]
        if frets:
            previous_position = float(np.mean(frets))
    return result


def model():
    global _pitch_model
    if _pitch_model is None:
        import basic_pitch
        from basic_pitch.inference import Model
        path = next(Path(basic_pitch.__file__).parent.rglob("*.onnx"))
        _pitch_model = Model(str(path))
    return _pitch_model


def transcription_path(project_id, stem):
    if stem not in audio.STEMS + ["original"]:
        raise ValueError("Неизвестная дорожка")
    return storage.project_dir(project_id) / f"notes-{stem}.json"


def transcribe(job, project_id, options):
    from basic_pitch.inference import predict
    import soundfile as sf
    project = storage.load(project_id)
    directory = storage.project_dir(project_id)
    stem = options["stem"]
    source = directory / f"{stem}.wav"
    if not source.exists():
        raise ValueError("Сначала разделите песню на партии")
    start = float(options.get("start", 0))
    end = float(options.get("end", 0)) or project["duration"]
    if end <= start or start >= project["duration"]:
        raise ValueError("Укажите непустой фрагмент для распознавания")
    job.report(5, "Загрузка локальной модели Basic Pitch…")
    pitch_model = model()
    notes = []
    # Short chunks bound memory and expose cancellation. Overlap avoids edge note loss.
    starts = list(np.arange(start, end, 23.0))
    clip = directory / "transcription-input.wav"
    try:
        for index, offset in enumerate(starts):
            job.report(10 + 80 * index / len(starts), f"Распознавание нот · фрагмент {index + 1} из {len(starts)}")
            with sf.SoundFile(source) as file:
                file.seek(int(offset * file.samplerate))
                chunk = file.read(int(min(25.0, end - offset) * file.samplerate), dtype="float32")
                sf.write(clip, chunk, file.samplerate)
            _, _, events = predict(str(clip), model_or_model_path=pitch_model,
                                   onset_threshold=options.get("sensitivity", 0.5), frame_threshold=0.3,
                                   minimum_note_length=90, minimum_frequency=27.5, maximum_frequency=2093,
                                   multiple_pitch_bends=False, melodia_trick=True)
            for onset, stop, pitch, amplitude, bends in events:
                begin = float(onset + offset)
                if index > 0 and begin < offset + 1.0:
                    # The preceding 25 s chunk owns these overlapping onsets.
                    continue
                if index < len(starts) - 1 and begin >= offset + 24:
                    continue
                finish = min(end, float(stop + offset))
                if finish > begin and begin < end:
                    notes.append({"start": round(begin, 4), "end": round(finish, 4), "pitch": int(pitch),
                                  "velocity": max(1, min(127, int(amplitude * 127))), "locked": False})
    finally:
        clip.unlink(missing_ok=True)
    notes.sort(key=lambda note: (note["start"], note["pitch"]))
    # Merge repeated estimates of the same sustained pitch near a chunk boundary.
    dedup = []
    for event in notes:
        prior = next((n for n in reversed(dedup[-25:])
                      if n["pitch"] == event["pitch"] and abs(n["start"] - event["start"]) < 0.1), None)
        if prior:
            prior["end"] = max(prior["end"], event["end"])
        else:
            dedup.append(event)
    for index, event in enumerate(dedup):
        event["id"] = str(index)
    data = {"stem": stem, "notes": dedup, "tuning": options.get("tuning", STANDARD),
            "capo": options.get("capo", 0), "max_fret": options.get("max_fret", 24),
            "start": start, "end": end, "model": "Basic Pitch 0.4 · ONNX", "draft": True}
    save(project_id, stem, data)
    job.report(95, f"Построение табулатуры · {len(dedup)} нот")
    return view(project_id, stem)


def save(project_id, stem, data):
    path = transcription_path(project_id, stem)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False))
    temp.replace(path)
    with storage.LOCK:
        project = storage.load(project_id)
        project["transcriptions"][stem] = {"count": len(data["notes"]), "file": path.name}
        storage.save(project)


def view(project_id, stem):
    data = json.loads(transcription_path(project_id, stem).read_text())
    semitones = storage.load(project_id)["settings"]["semitones"]
    notes = copy.deepcopy(data["notes"])
    for event in notes:
        event["pitch"] += semitones
        if semitones:
            event["locked"] = False
    data["notes"] = tabulate(notes, data["tuning"], data["capo"], data["max_fret"])
    return {**data, "semitones": semitones}


def edit(project_id, stem, changes):
    path = transcription_path(project_id, stem)
    data = json.loads(path.read_text())
    semitones = storage.load(project_id)["settings"]["semitones"]
    if "tuning" in changes:
        data["tuning"] = changes["tuning"]
    for key in ("capo", "max_fret"):
        if key in changes:
            data[key] = changes[key]
    if "notes" in changes:
        data["notes"] = changes["notes"]
        for event in data["notes"]:
            event["pitch"] -= semitones
            # An edited position only remains locked in the original pitch.
            if semitones:
                event["locked"] = False
    save(project_id, stem, data)
    return view(project_id, stem)


def export(project_id, stem, fmt):
    import pretty_midi
    data = view(project_id, stem)
    project = storage.load(project_id)
    tempo_ratio = project["settings"]["tempo"]
    bpm = float(project["analysis"].get("bpm", 120)) * tempo_ratio
    directory = storage.project_dir(project_id) / "exports"
    directory.mkdir(exist_ok=True)
    target = directory / f"SongLab-{stem}.{fmt}"
    if fmt == "mid":
        midi = pretty_midi.PrettyMIDI(initial_tempo=bpm)
        instrument = pretty_midi.Instrument(program=24 if stem == "guitar" else 0)
        for event in data["notes"]:
            if 0 <= event["pitch"] <= 127:
                instrument.notes.append(pretty_midi.Note(velocity=event["velocity"], pitch=event["pitch"],
                                        start=event["start"] / tempo_ratio, end=event["end"] / tempo_ratio))
        midi.instruments.append(instrument)
        midi.write(str(target))
    elif fmt == "musicxml":
        from music21 import stream, note, meter, tempo, metadata
        score = stream.Score()
        score.metadata = metadata.Metadata(title=project["title"], composer="SongLab · automatic draft")
        part = stream.Part()
        part.append(meter.TimeSignature("4/4"))
        part.append(tempo.MetronomeMark(number=bpm))
        # Independent voices preserve polyphony, overlapping releases and rests.
        voices = []
        for event in data["notes"]:
            if not 0 <= event["pitch"] <= 127:
                continue
            start_beat = round(event["start"] * project["analysis"].get("bpm", 120) / 60 * 4) / 4
            end_beat = round(event["end"] * project["analysis"].get("bpm", 120) / 60 * 4) / 4
            length = max(0.25, end_beat - start_beat)
            voice = next((v for v in voices if v[1] <= start_beat + 1e-5), None)
            if voice is None:
                voice = [stream.Voice(id=str(len(voices) + 1)), 0]
                voices.append(voice)
            item = note.Note(event["pitch"], quarterLength=length)
            item.volume.velocity = event["velocity"]
            voice[0].insert(start_beat, item)
            voice[1] = start_beat + length
        for voice, _ in voices:
            part.insert(0, voice)
        score.insert(0, part)
        score.makeNotation(inPlace=True)
        score.write("musicxml", fp=str(target))
    elif fmt == "txt":
        lines = [project["title"], f"SongLab · {stem} · черновик", "Строй (низ → верх): " + str(data["tuning"]),
                 f"Каподастр: {data['capo']} · Транспонирование: {data['semitones']:+d}",
                 "Сетка 1/16, размер 4/4. Ритм и аппликатуру нужно проверить.", ""]
        grid = {}
        base_bpm = project["analysis"].get("bpm", 120)
        for event in data["notes"]:
            tick = int(round(event["start"] * base_bpm / 60 * 4))
            if event.get("string"):
                grid[(tick, event["string"])] = event["fret"]
        last_tick = max((key[0] for key in grid), default=0)
        for block_start in range(0, last_tick + 1, 64):
            lines.append(f"Такт {block_start // 16 + 1} · {block_start / 4 * 60 / bpm:.2f} с")
            for string in range(1, len(data["tuning"]) + 1):
                pitch = data["tuning"][-string] + data["capo"]
                label = pretty_midi.note_number_to_name(pitch)
                row = f"{label:>3}|"
                for tick in range(block_start, block_start + 64):
                    fret = grid.get((tick, string))
                    row += str(fret).ljust(3, "-") if fret is not None else "---"
                    if (tick + 1) % 16 == 0:
                        row += "|"
                lines.append(row)
            lines.append("")
        lines += ["", "Точные события (до округления ритма):", "Время   Нота  Струна  Лад  Длительность"]
        for n in data["notes"]:
            lines.append(f"{n['start'] / tempo_ratio:7.2f} {pretty_midi.note_number_to_name(n['pitch']):5} "
                         f"{str(n.get('string') or '—'):>6} {str(n.get('fret') if n.get('fret') is not None else '—'):>4} "
                         f"{(n['end'] - n['start']) / tempo_ratio:.2f}")
        target.write_text("\n".join(lines))
    else:
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    return target
