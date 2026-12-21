from songlab.quality import read_score, reference_notes, metrics


def test_reference_does_not_double_count_tab_staves_or_tied_notes(tmp_path):
    path = tmp_path/'reference.musicxml'
    path.write_text('''<score-partwise><part-list><score-part id="g"><part-name>Guitar</part-name></score-part></part-list><part id="g">
    <measure number="1"><attributes><divisions>4</divisions><time><beats>4</beats><beat-type>4</beat-type></time></attributes>
    <direction><sound tempo="120"/></direction>
    <note><pitch><step>E</step><octave>3</octave></pitch><duration>16</duration><tie type="start"/><staff>1</staff></note>
    <backup><duration>16</duration></backup>
    <note><cue/><pitch><step>E</step><octave>3</octave></pitch><duration>16</duration><staff>2</staff></note></measure>
    <measure number="2"><note><pitch><step>E</step><octave>3</octave></pitch><duration>4</duration><tie type="stop"/><staff>1</staff></note>
    <note><pitch><step>G</step><octave>3</octave></pitch><duration>4</duration><notehead>x</notehead><staff>1</staff></note>
    <note><rest/><duration>8</duration></note></measure></part></score-partwise>''')
    score = read_score(path)
    notes = reference_notes(score, ['g'])
    assert len(notes) == 1 and notes[0]['pitch'] == 52
    assert notes[0]['start'] == 0 and notes[0]['end'] == 2.5


def test_note_metric_counts_octave_errors_and_reattacks():
    ref = [{'start':1,'end':2,'pitch':64},{'start':3,'end':4,'pitch':67}]
    est = [{'start':1.02,'end':2,'pitch':64},{'start':3,'end':4,'pitch':79},{'start':1.2,'end':2,'pitch':64}]
    result = metrics(ref, est)
    assert result['matched'] == 1 and result['missing'] == 1 and result['extra'] == 2
    assert result['f1'] == .4
