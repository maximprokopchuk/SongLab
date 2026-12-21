import os
import shutil

import numpy as np
import pytest
import soundfile as sf

from songlab import audio, storage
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
    rendered = audio.export_mix(Job("export"), p["id"],{},[],"wav",tempo=.8,semitones=3)
    y, sr = sf.read(directory / rendered["file"])
    assert abs(len(y) / sr - 2 / .8) < .02
    assert abs(frequency(y[:, 0]) / 440 - 2 ** (3 / 12)) < .015
    assert storage.load(p["id"])["settings"]["semitones"] == 0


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


@pytest.mark.skipif(os.environ.get("SONGLAB_AI_TESTS") != "1", reason="Set SONGLAB_AI_TESTS=1 for Demucs integration")
def test_real_demucs():
    p,directory=fixture_project()
    separated=audio.separate(Job("separate"),p['id'])
    assert len(separated['stems'])==6
    stems=[sf.read(directory/f'{name}.wav')[0] for name in audio.STEMS]
    assert np.max(np.abs(sum(stems)-sf.read(directory/'original.wav')[0]))<1e-5
    assert all(np.isfinite(s).all() for s in stems)
