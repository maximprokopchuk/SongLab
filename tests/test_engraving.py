import json
import math
import os
import struct
import xml.etree.ElementTree as ET

import numpy as np
import pytest
import soundfile as sf

from songlab import audio, engraving, notation, storage, worker
from songlab.jobs import Job


def project(duration=20, stems=None):
    p = storage.create("Full song test")
    p.update(duration=duration, analysis={"bpm": 120}, stems=[{"id": s} for s in (stems or engraving.ORDER)])
    storage.save(p)
    return p


def save(p, stem, notes):
    from songlab.neural_notes import ENGINE, GUITAR_ENGINE
    notation.save(p["id"], stem, {"stem": stem, "notes": notes, "tuning": notation.default_tuning(stem),
                                "capo": 0, "max_fret": 24, "start": 0, "end": p["duration"],
                                "model": GUITAR_ENGINE if stem == 'guitar' else 'Dettato 2.0.1 · drums' if stem == 'drums' else ENGINE})


def event(pitch=64, start=0, end=1, id="0"):
    return {"id": id, "pitch": pitch, "start": start, "end": end, "velocity": 90}


def test_complete_song_with_sustains_chords_and_silent_tail():
    p = project(289.2, ["guitar"])
    save(p, "guitar", [event(40, 1.5, 5), event(64, 1.5, 5, "1"), event(67, 270, 271, "2")])
    p, parts = engraving.documents(p["id"])
    xml, bars = engraving.musicxml(p, parts)
    root = ET.fromstring(xml)
    measures = root.findall("./part/measure")
    assert bars == 145 and len(measures) == 145  # Full duration, not the last detected note.
    assert root.findall(".//note/chord")
    assert root.findall(".//note/tie[@type='start']") and root.findall(".//note/tie[@type='stop']")
    assert root.findall(".//technical/string") and root.findall(".//technical/fret")
    assert any(n.attrib.get("id", "").startswith("P1-s1-n0") for n in measures[2].findall("note"))
    assert all(n.find("rest") is not None for n in measures[-1].findall("note"))
    # Each voice fills exactly one bar; backups do not move outside it.
    for measure in measures:
        cursor = 0
        for node in measure:
            if node.tag == "backup":
                cursor -= int(node.findtext("duration"))
            if node.tag == "note" and node.find("chord") is None:
                cursor += int(node.findtext("duration"))
            assert 0 <= cursor <= 16
        assert cursor == 16


def test_real_engraver_all_parts_native_images_and_cache():
    p = project()
    for stem in engraving.ORDER:
        save(p, stem, [event(36 if stem == "drums" else (28 if stem == "bass" else 64), 0, .4),
                       event(42 if stem == "drums" else 67, 18, 19, "last")])
    result = engraving.render(Job("engrave"), p["id"])
    assert len(result["parts"]) == 6 and all(part["ready"] for part in result["parts"])
    assert result["pages"][0]["first_bar"] == 1 and result["pages"][-1]["last_bar"] == 10
    from pathlib import Path
    for page in result["pages"]:
        data = Path(page["path"]).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", data[16:24])
        assert width == page["width"] * 2 and height == page["height"] * 2
        svg = Path(page["path"]).with_suffix(".svg").read_text()
        assert "<path" in svg and "<use" in svg and "𝄽" not in svg  # Embedded glyph outlines.
        assert all(0 <= h["x"] <= page["width"] and 0 <= h["y"] <= page["height"] for h in page["hits"])
    assert any(h["note_id"] == "last" and h["time"] >= 18 for page in result["pages"] for h in page["hits"])
    assert engraving.render(Job("cached"), p["id"]) == result
    p = storage.load(p["id"]); p["settings"]["semitones"] = 2; storage.save(p)
    assert engraving.render(Job("changed"), p["id"])["id"] != result["id"]


def test_batch_all_six_whole_song_and_existing_edits_preserved(monkeypatch):
    p = project()
    directory = storage.project_dir(p["id"])
    for stem in audio.STEMS:
        (directory / f"{stem}.wav").touch()
    save(p, "guitar", [event(id="manual-edit")])
    original = notation.transcription_path(p["id"], "guitar").read_bytes()
    calls = []
    def fake_transcribe(job, pid, options):
        calls.append(options)
        assert options["start"] == 0 and options["end"] == 20
        save(p, options["stem"], [event(start=18, end=19)])
        return notation.view(pid, options["stem"])
    monkeypatch.setattr(notation, "transcribe", fake_transcribe)
    result = worker.execute(Job("batch"), "transcribe_all", {"project_id": p["id"]})
    assert {c["stem"] for c in calls} == set(audio.STEMS) - {"guitar"}
    assert len(result["project"]["transcriptions"]) == 6
    assert notation.transcription_path(p["id"], "guitar").read_bytes() == original
    assert len(result["engraving"]["parts"]) == 6 and result["score"] is None


@pytest.mark.parametrize('reason',['fragment','engine'])
def test_batch_recomputes_incomplete_or_outdated_recognition(monkeypatch,reason):
    p = project(20, ["guitar"])
    (storage.project_dir(p["id"]) / "guitar.wav").touch()
    save(p, "guitar", [event()])
    data = json.loads(notation.transcription_path(p["id"], "guitar").read_text())
    data.update({'start':2,'end':4} if reason == 'fragment' else {'model':'outdated engine'})
    notation.save(p["id"], "guitar", data)
    _, parts = engraving.documents(p["id"])
    assert parts[0]["full"] == (reason != 'fragment')
    calls = []
    def fake(job, pid, options):
        calls.append(options); save(p, "guitar", [event(start=18, end=19)])
    monkeypatch.setattr(notation, "transcribe", fake)
    notation.transcribe_all(Job("complete"), p["id"], {})
    assert len(calls) == 1 and calls[0]["start"] == 0 and calls[0]["end"] == 20
    assert engraving.documents(p["id"])[1][0]["full"]


def test_empty_drums_and_drum_pitch_does_not_transpose():
    p = project(2)
    sf.write(storage.project_dir(p["id"]) / "drums.wav", np.zeros(44100), 22050)
    data = notation.transcribe(Job("drums"), p["id"], {"stem": "drums"})
    assert data["notes"] == [] and "Dettato" in data["model"]
    save(p, "drums", [event(36)])
    p = storage.load(p["id"]); p["settings"]["semitones"] = 7; storage.save(p)
    assert notation.view(p["id"], "drums")["notes"][0]["pitch"] == 36


def test_multitrack_midi_and_musicxml_exports():
    import pretty_midi
    p = project()
    for stem in engraving.ORDER:
        save(p, stem, [event(36 if stem == "drums" else 64, 18, 19)])
    p = storage.load(p["id"]); p["settings"].update(tempo=.5, semitones=2); storage.save(p)
    midi = pretty_midi.PrettyMIDI(str(engraving.export(p["id"], "all", "mid")))
    assert len(midi.instruments) == 6
    for instrument in midi.instruments:
        assert abs(instrument.notes[0].start - 36) < .02
        assert instrument.notes[0].pitch == (36 if instrument.is_drum else 66)
    xml = ET.parse(engraving.export(p["id"], "all", "musicxml"))
    assert len(xml.findall("./part")) == 6 and len(xml.findall("./part/measure")) == 60
    assert xml.find(".//clef/sign[.='TAB']") is not None
    path = worker.execute(Job("export"), "export_notation", {"project_id":p["id"],"stem":"drums","format":"mid"})["path"]
    assert pretty_midi.PrettyMIDI(path).instruments[0].is_drum


def test_native_practice_events_do_not_render_or_mutate_pages(monkeypatch):
    p = project(289.2)
    save(p, "guitar", [event(start=287, end=289, id="late")])
    before = notation.transcription_path(p["id"], "guitar").read_bytes()
    def forbidden(*args, **kwargs):
        raise AssertionError("Practice playback must not generate page images")
    monkeypatch.setattr(engraving, "render", forbidden)
    result = worker.execute(Job("practice"), "practice_document", {"project_id":p["id"]})
    assert len(result["parts"]) == 6 and "pages" not in result
    guitar = next(part for part in result["parts"] if part["stem"] == "guitar")
    assert guitar["notes"][0]["id"] == "late" and guitar["notes"][0]["end"] == 289
    assert guitar["ready"] and all(not part["ready"] for part in result["parts"] if part["stem"] != "guitar")
    assert worker.practice_document(p["id"])["id"] == result["id"]
    assert notation.transcription_path(p["id"], "guitar").read_bytes() == before


@pytest.mark.skipif(os.environ.get("SONGLAB_AI_TESTS") != "1", reason="Real local model integration")
def test_real_whole_song_inference_keeps_old_chunk_boundaries():
    p = project(30, ["guitar"])
    sr = 22050
    y = np.zeros(sr*30, dtype=np.float32)
    for start, end, pitch in [(1, 2, 64), (22.7, 24.2, 67), (24.5, 25.5, 69), (28, 29, 71)]:
        t = np.arange(int((end-start)*sr))/sr
        signal = .2 * np.sin(2*np.pi*440*2**((pitch-69)/12)*t)
        signal[:220] *= np.linspace(0, 1, 220); signal[-220:] *= np.linspace(1, 0, 220)
        a = int(start*sr); y[a:a+len(signal)] += signal
    sf.write(storage.project_dir(p["id"]) / "guitar.wav", y, sr)
    data = notation.transcribe(Job("full"), p["id"], {"stem":"guitar"})
    for start, pitch in [(1, 64), (22.7, 67), (24.5, 69), (28, 71)]:
        assert any(n["pitch"] == pitch and abs(n["start"]-start) < .25 for n in data["notes"]), (start, data["notes"])
    assert all(40 <= n["pitch"] <= 88 for n in data["notes"])
    assert data["start"] == 0 and data["end"] == 30
