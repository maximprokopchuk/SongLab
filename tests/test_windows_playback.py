"""Exercise the production streaming DSP without opening an audio device."""
import os
import numpy as np
import pytest
import soundfile as sf
pytestmark=pytest.mark.skipif(not os.environ.get('SONGLAB_SOUNDTOUCH'),reason='SoundTouch DLL/dylib required')
from songlab.windows.playback import RenderSession,SR


def project(tmp_path,duration=2):
    t=np.arange(round(SR*duration))/SR;y=np.repeat((.1*np.sin(2*np.pi*440*t))[:,None],2,axis=1).astype('float32')
    for name,value in [('guitar',y),('bass',-y),('original',y)]:sf.write(tmp_path/f'{name}.wav',value,SR,subtype='FLOAT')
    return dict(directory=str(tmp_path),duration=duration,stems=[dict(id='guitar'),dict(id='bass')],analysis=dict(bpm=120),settings=dict(tempo=1,semitones=0,gains={},muted=['bass'],loop=False,loop_a=.25,loop_b=.75,count_in=1))


def render(p,**kwargs):
    session=RenderSession(p,**kwargs);chunks=[]
    try:
        for _ in range(3000):
            value,_,_=session.pull();chunks.append(value)
            if session.done:break
        assert session.done
        return np.concatenate(chunks)
    finally:session.close()


def frequency(pcm):
    y=pcm[SR//2:SR,0];spectrum=np.abs(np.fft.rfft(y*np.hanning(len(y))))
    return np.fft.rfftfreq(len(y),1/SR)[spectrum.argmax()]


def test_tempo_pitch_duration_alignment_and_mute(tmp_path):
    p=project(tmp_path);p['settings']['muted']=[]
    cancelled=render(p,count_in=False)
    assert np.abs(cancelled).max()<1e-5
    p['settings']['muted']=['bass'];p['settings']['tempo']=.5
    slow=render(p,count_in=False)
    assert abs(len(slow)/SR-4)<.05 and abs(frequency(slow)-440)<8
    p['settings']['semitones']=12
    raised=render(p,count_in=False)
    assert abs(len(raised)/SR-4)<.05 and abs(frequency(raised)-880)<16
    original=render(p,count_in=False,original=True)
    assert abs(frequency(original)-880)<16


def test_count_in_loop_and_live_changes(tmp_path):
    p=project(tmp_path)
    counted=render(p,count_in=True)
    assert np.abs(counted[10000:18000]).max()<1e-5
    assert np.sqrt(np.mean(counted[SR*2+10000:SR*2+20000]**2))>.01
    p['settings']['loop']=True
    session=RenderSession(p,count_in=False)
    try:
        for _ in range(100):session.pull()
        position=session.position;session.configure(.75,2)
        assert session.position==position
        chunks=[]
        for _ in range(100):
            pcm,pos,_=session.pull();chunks.append(pcm);assert .25<=pos<.75
        assert not session.done and np.isfinite(np.concatenate(chunks)).all()
        assert np.sqrt(np.mean(chunks[-1]**2))>.01
    finally:session.close()
