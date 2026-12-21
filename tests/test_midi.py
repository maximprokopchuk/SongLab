import pretty_midi
import pytest
from songlab.midi import write


def test_overlapping_same_pitch_round_trips_without_changing_durations(tmp_path):
    notes=[dict(start=0,end=3,pitch=64,velocity=90),dict(start=.5,end=1,pitch=64,velocity=80),
           dict(start=1.1,end=2,pitch=64,velocity=70),dict(start=.6,end=2.2,pitch=67,velocity=90)]
    target=tmp_path/'overlap.mid'
    write(target,[dict(name='Guitar',program=24,drums=False,notes=notes)],120)
    data=pretty_midi.PrettyMIDI(str(target))
    assert len(data.instruments)==2
    actual=sorted((n.pitch,n.start,n.end) for i in data.instruments for n in i.notes)
    expected=sorted((n['pitch'],n['start'],n['end']) for n in notes)
    for a,b in zip(actual,expected):
        assert a[0]==b[0] and abs(a[1]-b[1])<.001 and abs(a[2]-b[2])<.001


def test_midi_channel_exhaustion_does_not_silently_reuse_channels(tmp_path):
    parts=[dict(name=str(i),program=i,drums=False,notes=[dict(start=0,end=2,pitch=64,velocity=90)]) for i in range(16)]
    with pytest.raises(ValueError,match='15'):
        write(tmp_path/'too-many.mid',parts,120)
