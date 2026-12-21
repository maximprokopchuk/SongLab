import json
import zipfile
import xml.etree.ElementTree as ET
import pytest
from songlab import scores,storage
from songlab.jobs import Job


def note(pitch='E',octave=4,duration=4,extra='',technical='<string>1</string><fret>0</fret>',notations=''):
    return f'<note>{extra}<pitch><step>{pitch}</step><octave>{octave}</octave></pitch><duration>{duration}</duration><voice>1</voice><type>quarter</type><notations><technical>{technical}</technical>{notations}</notations></note>'


def fixture_xml():
    n=note(technical='<string>1</string><fret>0</fret><other-technical>palm mute</other-technical><harmonic><artificial/></harmonic><bend><bend-alter>2</bend-alter></bend>',notations='<slide type="start"/><ornaments><wavy-line type="start"/></ornaments>')
    parts=''.join(f'<score-part id="P{i}"><part-name>{name}</part-name><midi-instrument id="I{i}"><midi-channel>{i}</midi-channel><midi-program>31</midi-program></midi-instrument></score-part>' for i,name in [(1,'Ритм'),(2,'Соло')])
    content=f'<measure number="1"><attributes><divisions>4</divisions><time><beats>3</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line><clef-octave-change>-1</clef-octave-change></clef></attributes><direction><sound tempo="120"/></direction>{n}{note("G",4,4,extra="<chord/>",technical="<string>2</string><fret>8</fret>")}<note><rest/><duration>8</duration></note></measure><measure number="2"><attributes><time><beats>6</beats><beat-type>8</beat-type></time></attributes><direction><sound tempo="60"/></direction>{note("A",4,12)}</measure>'
    return '<score-partwise version="4.0"><part-list>'+parts+'</part-list>'+''.join(f'<part id="P{i}">{content}</part>' for i in [1,2])+'</score-partwise>'


def imported(tmp_path):
    p=storage.create('Authored score');storage.update(p['id'],duration=10,analysis={'bpm':120})
    path=tmp_path/'score.musicxml';path.write_text(fixture_xml());scores.import_score(Job('import'),p['id'],path)
    return p['id'],path


def test_two_guitars_exact_meter_tempo_and_techniques(tmp_path):
    pid,_=imported(tmp_path);d=scores.document(pid)
    assert [p['name'] for p in d['parts']]==['Ритм','Соло']
    assert [p['kind'] for p in d['parts']]==['guitar','guitar']
    assert [b['length'] for b in d['bars']]==[3,3]
    assert [b['beat_type'] for b in d['bars']]==[4,8]
    assert d['score_duration']==4.5
    first,chord,last=d['parts'][0]['notes']
    assert first['start']==chord['start']==0 and last['start']==1.5
    assert first['end']==.5 and first['written_pitch']==76 and first['pitch']==64
    assert first['string']==1 and first['fret']==0
    assert {'palm-mute','artificial-harmonic','bend:2','slide:start','vibrato'}<=set(first['techniques'])
    assert d['parts'][0]['audio_stem']==d['parts'][1]['audio_stem']=='guitar'


def test_sync_and_transpose_preserve_authored_fingering(tmp_path):
    pid,_=imported(tmp_path)
    d=scores.synchronize(pid,[dict(score=0,audio=2),dict(score=1.5,audio=5),dict(score=4.5,audio=8)])
    assert d['parts'][0]['notes'][0]['start']==2
    assert d['bars'][1]['audio_start']==5
    assert scores.warp(-1,d['sync']['anchors'])==0
    assert scores.warp(5.5,d['sync']['anchors'])==9
    p=storage.load(pid);p['settings'].update(semitones=2,tempo=.5);storage.save(p)
    d=scores.document(pid);n=d['parts'][0]['notes'][0]
    assert n['pitch']==66 and n['fret']==0 and n['start']==2
    assert d['parts'][0]['tuning']==[42,47,52,57,61,66]
    root=ET.fromstring(scores.source_xml(pid,'P1'))
    assert len(root.findall('part'))==1
    assert [x.tag for x in root.find('part/measure/note/pitch')]==['step','alter','octave']
    assert root.findtext('part/measure/note/notations/technical/fret')=='0'
    import mido
    mid=mido.MidiFile(scores.export(pid,'all','mid'),charset='utf-8')
    assert [t.name for t in mid.tracks[1:]]==['Ритм','Соло']
    import pretty_midi
    midi=pretty_midi.PrettyMIDI(str(scores.export(pid,'all','mid')))
    assert midi.instruments[0].notes[0].pitch==66
    assert abs(midi.instruments[0].notes[0].start-4)<.002


def test_invalid_import_and_sync_leave_prior_score_intact(tmp_path):
    pid,path=imported(tmp_path);prior=scores.load(pid)
    for anchors in ([],[dict(score=0,audio=0)], [dict(score=0,audio=0),dict(score=0,audio=1)], [dict(score=0,audio=2),dict(score=1,audio=1)], [dict(score=0,audio=0),dict(score=1,audio=float('nan'))]):
        with pytest.raises(ValueError):scores.synchronize(pid,anchors)
    path.write_text('<not-a-score/>')
    with pytest.raises(ValueError):scores.import_score(Job('import'),pid,path)
    assert scores.load(pid)==prior


def test_mxl_and_entities(tmp_path):
    path=tmp_path/'score.mxl'
    with zipfile.ZipFile(path,'w') as archive:
        archive.writestr('META-INF/container.xml','<container><rootfiles><rootfile full-path="nested/score.xml"/></rootfiles></container>')
        archive.writestr('nested/score.xml',fixture_xml())
    assert len(scores.parse(scores.read_xml(path))['parts'])==2
    with pytest.raises(ValueError):scores.xml_root(b'<!DOCTYPE s [<!ENTITY x "foo">]><s>&x;</s>')


def test_repeats_pickup_ties_tuplets_and_cue_positions():
    n=note(duration=1,extra='<tie type="start"/>',technical='<string>1</string><fret>0</fret>')
    xml=fixture_xml();root=ET.fromstring(xml)
    for part in root.findall('part'):
        first=part.find('measure');first.set('implicit','yes')
        for child in list(first):
            if child.tag=='note':first.remove(child)
        first.append(ET.fromstring(n))
        repeat=ET.SubElement(ET.SubElement(part.findall('measure')[1],'barline',location='right'),'repeat',direction='backward')
    d=scores.parse(root)
    assert len(d['bars'])==4 and [b['length'] for b in d['bars']]==[.25,3,.25,3]
    assert [n['bar'] for n in d['parts'][0]['notes']]==[0,1,2,3]


def test_tempo_change_inside_measure_and_sync_anchor_are_retained(tmp_path):
    root=ET.fromstring(fixture_xml())
    for part in root.findall('part'):
        measure=part.find('measure')
        measure.insert(3,ET.fromstring('<direction><offset>0</offset><sound tempo="60"/></direction>'))
    d=scores.parse(root)
    b=d['bars'][0]
    assert b['end']==2.5 and b['points']==[dict(offset=0,score=0),dict(offset=1,score=.5),dict(offset=3,score=2.5)]
    pid=storage.create('Intra-bar')['id'];path=tmp_path/'tempo.xml';path.write_text(ET.tostring(root,encoding='unicode'))
    scores.import_score(Job('import'),pid,path)
    d=scores.synchronize(pid,[dict(score=0,audio=1),dict(score=1.5,audio=2),dict(score=5.5,audio=6)])
    points=d['bars'][0]['points']
    assert any(p['offset']==2 and p['audio']==2 for p in points)
