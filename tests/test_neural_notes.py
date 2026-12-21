import os

import numpy as np
import pytest
import soundfile as sf

from songlab import neural_notes, notation, storage
from songlab.jobs import Job


def note(start, end, pitch=64):
    return {"start":start,"end":end,"pitch":pitch,"velocity":90,"confidence":.8}


def test_same_event_dual_heads_merge_but_reattacks_and_chords_remain():
    source=[note(0, .4),note(.008,.408),note(.09,.18,67),note(.12,.21,67),note(.3,.6)]
    result=neural_notes.merge_duplicates(source)
    assert len(result)==4
    assert result[0]["start"]==0 and result[0]["end"]==.408
    assert len([n for n in result if n["pitch"]==67])==2  # 30 ms reattack, little overlap
    assert source[0]["end"]==.4


def test_stereo_consensus_rejects_solo_hallucinations_and_preserves_reattacks():
    mono=[note(0,.09),note(.1,.2),note(.5,.8,71)]
    left=[note(.01,.1),note(.11,.21),note(.7,.9,67)]
    right=[note(.02,.11),note(.12,.22),note(.71,.91,67)]
    result=neural_notes.consensus([mono,left,right])
    assert [n['pitch'] for n in result] == [64,64,67]
    assert result[0]['start'] == .01 and result[1]['start'] == .11
    assert len(neural_notes.consensus([mono])) == 0


def test_stereo_inference_handles_phase_cancellation(monkeypatch):
    signal=np.column_stack([np.ones(100),-np.ones(100)])
    def fake(job,samples,sr,low,high,sensitivity):
        return [] if np.max(np.abs(samples)) == 0 else [note(.01,.5)]
    monkeypatch.setattr(neural_notes,'pitched',fake)
    result=neural_notes.guitar(Job('phase'),signal,100,40,88)
    assert len(result)==1 and result[0]['pitch']==64


def test_neural_transcription_saves_base_pitch_range_and_bounds(monkeypatch):
    p=storage.create("Neural transcription test");p["duration"]=2;storage.save(p)
    t=np.arange(44100*2)/44100
    sf.write(storage.project_dir(p["id"])/"guitar.wav",.1*np.sin(2*np.pi*330*t),44100)
    calls=[]
    def fake(job, samples, sr, low, high, sensitivity):
        calls.append((len(samples),sr,low,high))
        return [note(.01,.5),note(1.7,2)]
    monkeypatch.setattr(neural_notes,"pitched",fake)
    result=notation.transcribe(Job("notes"),p["id"],{"stem":"guitar","tuning":[38,45,50,55,59,64]})
    assert calls==[(88200,44100,38,88)]
    assert result["model"].startswith("Dettato") and result["end"]==2
    assert [n["id"] for n in result["notes"]]==["0","1"]


@pytest.mark.skipif(os.environ.get("SONGLAB_AI_TESTS")!="1",reason="Real packaged model check")
def test_real_dettato_repairs_and_preserves_a_known_note():
    p=storage.create("Dettato actual model");p["duration"]=3;storage.save(p)
    sr=22050;t=np.arange(sr*3)/sr
    y=np.zeros_like(t);active=(t>=.4)&(t<2.6)
    y[active]=.15*np.sin(2*np.pi*440*t[active])
    sf.write(storage.project_dir(p["id"])/"guitar.wav",y,sr)
    result=notation.transcribe(Job("neural"),p["id"],{"stem":"guitar"})
    assert result["model"].startswith("Dettato")
    assert any(n["pitch"]==69 and abs(n["start"]-.4)<.15 and n["end"]>2.3 for n in result["notes"])
