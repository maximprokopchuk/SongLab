"""Local neural transcription, playable tab assignment, editable note events, MIDI/MusicXML."""
import copy
import itertools
import json
import math

import numpy as np

from . import audio, storage

STANDARD = [40, 45, 50, 55, 59, 64]  # low to high; conventional string 1 is the highest


def default_tuning(stem):
    return [28, 33, 38, 43] if stem == "bass" else STANDARD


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


def transcription_path(project_id, stem):
    if stem not in audio.STEMS + ["original"]:
        raise ValueError("Неизвестная дорожка")
    return storage.project_dir(project_id) / f"notes-{stem}.json"


def transcribe(job, project_id, options):
    from . import neural_notes
    return neural_notes.transcribe(job, project_id, options)


def transcribe_all(job, project_id, options):
    project = storage.load(project_id)
    stems = [stem for stem in audio.STEMS if (storage.project_dir(project_id) / f"{stem}.wav").exists()]
    if not stems:
        raise ValueError("Сначала разделите песню на партии")

    class PartJob:
        def __init__(self, index, stem):
            self.index, self.stem = index, stem
        def check(self):
            job.check()
        def report(self, progress, message):
            job.report(100 * (self.index + progress / 100) / len(stems),
                       f"Партия {self.index + 1}/{len(stems)} · {self.stem} · {message}")

    for index, stem in enumerate(stems):
        job.check()
        path = transcription_path(project_id, stem)
        if path.exists() and not options.get("replace", False):
            previous = json.loads(path.read_text())
            from .neural_notes import ENGINE, GUITAR_ENGINE
            current = GUITAR_ENGINE if stem == 'guitar' else 'Dettato 2.0.1 · drums' if stem == 'drums' else ENGINE
            if previous.get('model') == current and previous.get("start", 0) <= .05 and previous.get("end", project["duration"]) >= project["duration"] - .05:
                continue
        part_options = {"stem": stem, "sensitivity": options.get("sensitivity", .5), "start": 0,
                        "end": project["duration"], "tuning": default_tuning(stem)}
        if stem == "guitar":
            part_options.update(tuning=options.get("tuning", STANDARD), capo=options.get("capo", 0))
        transcribe(PartJob(index, stem), project_id, part_options)
    return storage.load(project_id)


def save(project_id, stem, data):
    path = transcription_path(project_id, stem)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False))
    temp.replace(path)
    with storage.LOCK:
        project = storage.load(project_id)
        project["transcriptions"][stem] = {"count": len(data["notes"]), "file": path.name,
                                           "full": data.get("start", 0) <= .05 and data.get("end", project["duration"]) >= project["duration"] - .05}
        storage.save(project)


def view(project_id, stem):
    data = json.loads(transcription_path(project_id, stem).read_text())
    semitones = 0 if stem == "drums" else storage.load(project_id)["settings"]["semitones"]
    notes = copy.deepcopy(data["notes"])
    for event in notes:
        event["pitch"] += semitones
        if semitones:
            event["locked"] = False
    data["notes"] = tabulate(notes, data["tuning"], data["capo"], data["max_fret"]) if stem in ("guitar", "bass", "original") else notes
    return {**data, "semitones": semitones}


def edit(project_id, stem, changes):
    path = transcription_path(project_id, stem)
    data = json.loads(path.read_text())
    semitones = 0 if stem == "drums" else storage.load(project_id)["settings"]["semitones"]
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
