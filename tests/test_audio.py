import os
import shutil

import numpy as np
import pytest
import soundfile as sf

from songlab import audio, notation, storage
from songlab.jobs import Job


def tone(pitch=69, duration=2, sr=44100):
    t = np.arange(int(sr * duration)) / sr
    y = (0.18 * np.sin(2 * np.pi * 440 * 2 ** ((pitch - 69) / 12) * t)).astype(np.float32)
    return np.stack((y, y), axis=1)


def fixture_project():
    p = storage.create("Signal test")
    p["duration"] = 2
    p["analysis"] = {"bpm": 120}
    directory = storage.project_dir(p["id"])
    sf.write(directory / "original.wav", tone(), 44100)
    storage.save(p)
    return p, directory


def frequency(y, sr=44100):
    y = y[int(.25 * sr):int(1.5 * sr)]
    power = np.abs(np.fft.rfft(y * np.hanning(len(y))))
    return np.fft.rfftfreq(len(y), 1 / sr)[power.argmax()]


def test_independent_pitch_and_tempo():
    p, directory = fixture_project()
    rendered = audio.render(Job("render"), p["id"], 3, 0.8)
    y, sr = sf.read(directory / rendered["render"]["original"])
    assert abs(len(y) / sr - 2 / .8) < .02
    assert abs(frequency(y[:, 0]) / 440 - 2 ** (3 / 12)) < .015
    assert rendered["settings"]["semitones"] == 3


def test_export_respects_muting_gain_and_range():
    p, directory = fixture_project()
    sf.write(directory / "guitar.wav", tone(69), 44100, subtype="FLOAT")
    sf.write(directory / "bass.wav", tone(45), 44100, subtype="FLOAT")
    p["stems"] = [{"id": "guitar"}, {"id": "bass"}]
    storage.save(p)
    result = audio.export_mix(Job("export"), p["id"], {"bass": .5}, ["guitar"], "wav", .5, 1.5)
    y, sr = sf.read(directory / result["file"])
    expected = tone(45)[int(.5 * sr):int(1.5 * sr)] * .5
    assert len(y) == sr
    assert np.max(np.abs(y - expected)) < 1e-5
    mp3 = audio.export_mix(Job("export"), p["id"], {}, [], "mp3")
    assert (directory / mp3["file"]).stat().st_size > 1000


def test_playable_chords_and_out_of_range_notes():
    notes = [{"id": str(i), "start": 0, "end": 1, "pitch": pitch} for i, pitch in enumerate([40, 47, 52, 55, 59, 64])]
    result = notation.tabulate(notes)
    assert len({note["string"] for note in result}) == 6
    for note in result:
        assert notation.STANDARD[6 - note["string"]] + note["fret"] == note["pitch"]
    low = notation.tabulate([{"pitch": 20, "start": 0, "end": 1}])[0]
    assert low["string"] is None
    capo = notation.tabulate([{"pitch": 66, "start": 0, "end": 1}], capo=2)[0]
    assert notation.STANDARD[6-capo["string"]] + capo["fret"] + 2 == 66


def test_notation_exports_preserve_pitch_and_times():
    import pretty_midi
    from music21 import converter
    p, directory = fixture_project()
    data = {"stem": "guitar", "notes": [{"id": "0", "pitch": 64, "start": .5, "end": 1,
              "velocity": 90, "locked": False}], "tuning": notation.STANDARD, "capo": 0, "max_fret": 24}
    notation.save(p["id"], "guitar", data)
    p = storage.load(p["id"])
    p["settings"].update(semitones=2, tempo=.5)
    storage.save(p)
    midi = pretty_midi.PrettyMIDI(str(notation.export(p["id"], "guitar", "mid")))
    note = midi.instruments[0].notes[0]
    assert note.pitch == 66
    assert abs(note.start-1) < .01 and abs(note.end-2) < .01
    score = converter.parse(str(notation.export(p["id"], "guitar", "musicxml")))
    assert score.recurse().notes[0].pitch.midi == 66
    assert "F#4" in notation.export(p["id"], "guitar", "txt").read_text()


@pytest.mark.skipif(os.environ.get("SONGLAB_AI_TESTS") != "1", reason="Set SONGLAB_AI_TESTS=1 for real-model integration")
def test_real_demucs_and_basic_pitch():
    import pretty_midi
    p, directory = fixture_project()
    # A short real inference verifies packaged models and all six output channels.
    separated = audio.separate(Job("separate"), p["id"])
    assert len(separated["stems"]) == 6
    stems = [sf.read(directory / f"{name}.wav")[0] for name in audio.STEMS]
    original = sf.read(directory / "original.wav")[0]
    assert np.max(np.abs(sum(stems)-original)) < 1e-5
    assert all(np.isfinite(stem).all() for stem in stems)
    result = notation.transcribe(Job("transcribe"), p["id"], {"stem": "original", "end": 2, "engine":"basic-pitch"})
    assert any(note["pitch"] == 69 for note in result["notes"])
