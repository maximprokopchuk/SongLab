"""Authored MusicXML scores, source-audio synchronization and practice documents."""
import copy
import hashlib
import json
import math
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from . import storage

MAX_XML = 32 * 1024 * 1024
STEPS = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}


def xml_root(data):
    if len(data) > MAX_XML or re.search(br'<!ENTITY\s', data.replace(b'\x00',b''), re.I):
        raise ValueError('MusicXML слишком большой или содержит XML-сущности')
    root = ET.fromstring(data)
    for node in root.iter():
        node.tag = node.tag.split('}')[-1]
    return root


def read_xml(path):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > MAX_XML:
        raise ValueError('Выберите MusicXML или MXL размером до 32 МБ')
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            container = archive.getinfo('META-INF/container.xml')
            if container.file_size > 65536:
                raise ValueError('Некорректный контейнер MXL')
            root = xml_root(archive.read(container))
            entry = root.find('.//rootfile')
            if entry is None:
                raise ValueError('В MXL нет партитуры')
            info = archive.getinfo(entry.get('full-path', ''))
            if info.file_size > MAX_XML:
                raise ValueError('Распакованный MusicXML больше 32 МБ')
            data = archive.read(info)
    else:
        data = path.read_bytes()
    return xml_root(data)


def pitch(node, prefix=''):
    return (int(node.findtext(prefix+'octave'))+1)*12 + STEPS[node.findtext(prefix+'step')] + round(float(node.findtext(prefix+'alter', '0')))


def kind(program, name, percussion):
    if percussion: return 'drums'
    if re.search(r'vocal|вокал|voice', name, re.I): return 'vocals'
    if re.search(r'бас|bass',name,re.I): return 'bass'
    if re.search(r'гитар|guitar',name,re.I): return 'guitar'
    if 25 <= program <= 32: return 'guitar'
    if 33 <= program <= 40: return 'bass'
    if 1 <= program <= 24: return 'piano'
    if 53 <= program <= 55 or re.search(r'vocal|вокал|voice', name, re.I): return 'vocals'
    return 'other'


def techniques(note):
    result = []
    technical = note.find('notations/technical')
    if technical is not None:
        for node in technical:
            text = (node.text or '').strip().lower()
            if node.tag == 'other-technical':
                if 'palm' in text or text in ('p.m.', 'pm'): result.append('palm-mute')
                elif 'vibrato' in text: result.append('vibrato')
                elif text: result.append(text[:40])
            elif node.tag == 'harmonic':
                result.append('artificial-harmonic' if node.find('artificial') is not None else 'harmonic')
            elif node.tag == 'bend': result.append('bend:'+node.findtext('bend-alter', '0'))
            elif node.tag in ('hammer-on', 'pull-off', 'tap'):
                result.append(node.tag+(':'+node.get('type') if node.get('type') else ''))
    for node in note.findall('notations/slide')+note.findall('notations/glissando'):
        result.append('slide:'+node.get('type','start'))
    if note.find('.//wavy-line') is not None: result.append('vibrato')
    for node in note.findall('notations/articulations/*'):
        result.append(node.tag)
    return list(dict.fromkeys(result))


def partwise(root):
    if root.tag == 'score-timewise':
        converted = ET.Element('score-partwise')
        converted.append(copy.deepcopy(root.find('part-list')))
        for info in root.findall('part-list/score-part'):
            part = ET.SubElement(converted, 'part', id=info.get('id'))
            for measure in root.findall('measure'):
                target = ET.SubElement(part, 'measure', measure.attrib)
                content = measure.find(f"part[@id='{info.get('id')}']")
                if content is not None: target.extend(copy.deepcopy(list(content)))
        root = converted
    return root


def parse(root):
    root=partwise(root)
    if root.tag != 'score-partwise':
        raise ValueError('Это не партитура MusicXML')
    parts, bar_rows, tempo_events = [], [], []
    info_by_id = {p.get('id'): p for p in root.findall('part-list/score-part')}
    for source in root.findall('part'):
        info = info_by_id.get(source.get('id'))
        name = info.findtext('part-name', source.get('id')) if info is not None else source.get('id')
        programs = {i.get('id'): int(i.findtext('midi-unpitched', '1'))-1 for i in info.findall('midi-instrument')} if info is not None else {}
        program = int(info.findtext('midi-instrument/midi-program', '1')) if info is not None else 1
        drum = info is not None and info.findtext('midi-instrument/midi-channel') == '10'
        family = kind(program, name, drum)
        tuning = [28,33,38,43] if family == 'bass' else [40,45,50,55,59,64]
        part = dict(stem=source.get('id'), name=name, kind=family, program=program-1,
                    notes=[], tuning=tuning, capo=0, max_fret=36, clefs={})
        divisions, beats, beat_type, transpose = 1., 4, 4, 0
        clefs, rows, cue_positions = {}, [], {}
        for index, measure in enumerate(source.findall('measure')):
            cursor, furthest, previous = 0., 0., 0.
            row = dict(number=measure.get('number', str(index+1)), beats=beats, beat_type=beat_type)
            for child in measure:
                if child.tag == 'attributes':
                    divisions = float(child.findtext('divisions', divisions))
                    if divisions <= 0: raise ValueError('Некорректная длительность в MusicXML')
                    time = child.find('time')
                    if time is not None and time.find('beats') is not None:
                        beats = sum(int(n) for n in time.findtext('beats').split('+'))
                        beat_type = int(time.findtext('beat-type'))
                        if not 1<=beats<=32 or beat_type not in (1,2,4,8,16,32,64): raise ValueError('Неподдерживаемый размер такта')
                    row.update(beats=beats, beat_type=beat_type)
                    trans = child.find('transpose')
                    if trans is not None: transpose=int(trans.findtext('chromatic','0'))+12*int(trans.findtext('octave-change','0'))
                    for clef in child.findall('clef'):
                        staff = clef.get('number','1')
                        clefs[staff] = dict(sign=clef.findtext('sign','G'), octave=int(clef.findtext('clef-octave-change','0')))
                        part['clefs'].setdefault(staff, clefs[staff])
                    for details in child.findall('staff-details'):
                        tunes = sorted(details.findall('staff-tuning'),key=lambda n:int(n.get('line','1')))
                        if tunes: part['tuning']=[pitch(n,'tuning-')+transpose for n in tunes]
                        if details.find('capo') is not None: part['capo']=int(details.findtext('capo'))
                elif child.tag == 'direction':
                    sound = child.find('sound')
                    bpm = float(sound.get('tempo','0')) if sound is not None else 0
                    metro=child.find('direction-type/metronome')
                    if not bpm and metro is not None and metro.find('per-minute') is not None:
                        unit={'whole':4,'half':2,'quarter':1,'eighth':.5,'16th':.25}.get(metro.findtext('beat-unit'),1)
                        unit *= 2-2**(-len(metro.findall('beat-unit-dot')))
                        bpm=float(metro.findtext('per-minute'))*unit
                    if bpm>0: tempo_events.append((index,cursor+float(child.findtext('offset','0'))/divisions,bpm))
                elif child.tag in ('backup','forward'):
                    cursor += (-1 if child.tag=='backup' else 1)*float(child.findtext('duration','0'))/divisions
                elif child.tag == 'note':
                    length=float(child.findtext('duration','0'))/divisions
                    start=previous if child.find('chord') is not None else cursor
                    if child.find('chord') is None: previous=cursor; cursor+=length
                    furthest=max(furthest,start+length,cursor)
                    pitched=child.find('pitch'); unpitched=child.find('unpitched')
                    if pitched is None and unpitched is None: continue
                    staff=child.findtext('staff','1')
                    value=pitch(pitched)+transpose if pitched is not None else programs.get(child.find('instrument').get('id') if child.find('instrument') is not None else '',38)
                    string=child.findtext('notations/technical/string'); fret=child.findtext('notations/technical/fret')
                    position=re.search(r'physical position:(\d+):(\d+)', ' '.join(n.text or '' for n in child.findall('play/other-play')))
                    if position: string,fret=position.groups()
                    key=(index,round(start,7),value)
                    if string and fret: cue_positions[key]=(int(string),int(fret))
                    if child.find('cue') is not None: continue
                    graphic=value-transpose-clefs.get(staff,{}).get('octave',0)*12
                    if unpitched is not None:
                        graphic=(int(unpitched.findtext('display-octave','5'))+1)*12+STEPS[unpitched.findtext('display-step','C')]
                    part['notes'].append(dict(id=f"{part['stem']}-{len(part['notes'])}", bar=index, offset=start,
                        length=length, pitch=value, written_pitch=graphic, velocity=90, staff=int(staff),
                        voice=child.findtext('voice','1'), string=int(string) if string else None,
                        fret=int(fret) if fret is not None else None, note_type=child.findtext('type','quarter'),
                        dots=len(child.findall('dot')), grace=child.find('grace') is not None,
                        dead=child.findtext('notehead')=='x', techniques=techniques(child),
                        tie_start=any(n.get('type')=='start' for n in child.findall('tie')),
                        tie_stop=any(n.get('type')=='stop' for n in child.findall('tie')),
                        tuplet=int(child.findtext('time-modification/actual-notes','0'))))
            nominal=beats*4/beat_type
            row['length']=max(furthest,.001) if measure.get('implicit')=='yes' else max(nominal,furthest)
            rows.append(row)
        for n in part['notes']:
            if n['fret'] is None and (n['bar'],round(n['offset'],7),n['pitch']) in cue_positions:
                n['string'],n['fret']=cue_positions[(n['bar'],round(n['offset'],7),n['pitch'])]
        parts.append(part);bar_rows.append(rows)
    if not parts or not bar_rows or not any(p['notes'] for p in parts): raise ValueError('В MusicXML нет нот')
    count=max(map(len,bar_rows))
    if count>5000 or sum(len(p['notes']) for p in parts)>200000: raise ValueError('Партитура слишком большая')
    bars=[];beat=0.
    for index in range(count):
        candidates=[r[index] for r in bar_rows if len(r)>index]
        template=max(candidates,key=lambda r:r['length'])
        bars.append(dict(template,beat=beat,index=index));beat+=template['length']
    tempos={0.:120.}
    for bar,offset,bpm in tempo_events:
        if bar<len(bars): tempos[bars[bar]['beat']+offset]=bpm
    tempo_map=sorted(tempos.items())
    def seconds(at):
        total=0.
        for i,(begin,bpm) in enumerate(tempo_map):
            stop=min(at,tempo_map[i+1][0]) if i+1<len(tempo_map) else at
            if stop>begin: total+=(stop-begin)*60/bpm
        return total
    for b in bars:
        b.update(start=seconds(b['beat']),end=seconds(b['beat']+b['length']),bpm=next(v for t,v in reversed(tempo_map) if t<=b['beat']))
        offsets=sorted(set([0.,b['length']]+[t-b['beat'] for t,_ in tempo_map if b['beat']<t<b['beat']+b['length']]))
        b['points']=[dict(offset=o,score=seconds(b['beat']+o)) for o in offsets]
    for part in parts:
        for n in part['notes']:
            n['beat']=bars[n['bar']]['beat']+n['offset']; n['score_start']=seconds(n['beat'])
            n['score_end']=seconds(n['beat']+n['length'])
    # music21 unfolds repeat/navigation signs while XML remains the source of notes and techniques.
    if root.findall('.//repeat') or root.findall('.//segno') or root.findall('.//coda'):
        from music21 import converter
        parsed=converter.parseData(ET.tostring(root,encoding='unicode'),format='musicxml')
        original=list(parsed.parts[0].getElementsByClass('Measure'))
        for i,m in enumerate(original): m.id=f'songlab-{i}'
        try: order=[int(m.id.split('-')[-1]) for m in parsed.parts[0].expandRepeats().getElementsByClass('Measure')]
        except Exception as exc: raise ValueError('Не удалось развернуть повторы MusicXML; экспортируйте развёрнутую партитуру') from exc
        if not order or len(order)>5000: raise ValueError('Слишком много повторов в партитуре')
        unfolded=[];beat=0.;clock=0.;new_parts=[dict(p,notes=[]) for p in parts]
        for playback,index in enumerate(order):
            old=bars[index]; span=old['end']-old['start']
            unfolded.append(dict(old,index=playback,beat=beat,start=clock,end=clock+span,points=[dict(p,score=clock+p['score']-old['start']) for p in old['points']]))
            for source,target in zip(parts,new_parts):
                for n in source['notes']:
                    if n['bar']==index:
                        target['notes'].append(dict(n,id=n['id']+f'-r{playback}',bar=playback,
                            beat=beat+n['offset'],score_start=clock+n['score_start']-old['start'],score_end=clock+n['score_end']-old['start']))
            beat+=old['length'];clock+=span
        bars,parts=unfolded,new_parts
    return dict(parts=parts,bars=bars,duration=bars[-1]['end'],
                title=root.findtext('work/work-title') or root.findtext('movement-title') or 'MusicXML')


def load(project_id):
    path=storage.project_dir(project_id)/'score-import.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else None


def save(project_id, data):
    path=storage.project_dir(project_id)/'score-import.json'
    temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8');temporary.replace(path)


def import_score(job, project_id, path):
    root=partwise(read_xml(path));job.report(10,'Чтение партий MusicXML…')
    data=parse(root);data['xml']=ET.tostring(root,encoding='unicode')
    data['source_name']=Path(path).name
    data['sync']={'anchors':[{'score':0.,'audio':0.},{'score':data['duration'],'audio':data['duration']}], 'method':'tempo-map'}
    job.check();save(project_id,data)
    item=storage.load(project_id);item['score_import']={'name':data['source_name'],'parts':len(data['parts']),'bars':len(data['bars'])}
    storage.save(item);job.report(100,'MusicXML импортирован')
    return document(project_id)


def warp(value, anchors):
    import bisect
    index=max(0,min(len(anchors)-2,bisect.bisect_right([a['score'] for a in anchors],value)-1))
    a,b=anchors[index:index+2]
    return a['audio']+(value-a['score'])*(b['audio']-a['audio'])/(b['score']-a['score'])


def synchronize(project_id, anchors, method='manual'):
    data=load(project_id)
    if not data: raise ValueError('Сначала импортируйте MusicXML')
    if len(anchors)<2 or len(anchors)>5000: raise ValueError('Нужны хотя бы две точки синхронизации')
    clean=sorted([{'score':float(a['score']),'audio':float(a['audio'])} for a in anchors],key=lambda a:a['score'])
    for a in clean:
        if not all(math.isfinite(v) and abs(v)<=7200 for v in a.values()): raise ValueError('Некорректная точка синхронизации')
    for a,b in zip(clean,clean[1:]):
        if b['score']<=a['score'] or b['audio']<=a['audio']: raise ValueError('Точки должны идти по порядку в нотах и аудио')
        if not .2<=(b['audio']-a['audio'])/(b['score']-a['score'])<=5: raise ValueError('Слишком большое расхождение темпа между точками')
    data['sync']={'anchors':clean,'method':method};save(project_id,data)
    return document(project_id)


def document(project_id):
    project=storage.load(project_id);data=load(project_id)
    project={**project,'directory':str(storage.project_dir(project_id))}
    if not data:return dict(id=project_id,project=project,parts=[],bars=[])
    anchors=data['sync']['anchors'];shift=project['settings']['semitones']
    parts=copy.deepcopy(data['parts'])
    for part in parts:
        part.update(ready=True,full=True,model='MusicXML',semitones=shift,audio_stem=part['kind'])
        # Retuning preserves the author's fingering and harmonic positions.
        part['tuning']=[p+shift for p in part['tuning']]
        for n in part['notes']:
            n.update(start=warp(n['score_start'],anchors),end=warp(n['score_end'],anchors),
                     pitch=n['pitch']+shift,written_pitch=n['written_pitch']+shift,locked=True)
    bars=[]
    for b in data['bars']:
        points=copy.deepcopy(b.get('points') or [dict(offset=0,score=b['start']),dict(offset=b['length'],score=b['end'])])
        for anchor in anchors:
            if b['start']<anchor['score']<b['end']:
                left=next(p for p in reversed(points) if p['score']<=anchor['score'])
                right=next(p for p in points if p['score']>=anchor['score'])
                span=right['score']-left['score']
                offset=left['offset'] if span==0 else left['offset']+(right['offset']-left['offset'])*(anchor['score']-left['score'])/span
                points.append(dict(offset=offset,score=anchor['score']));points.sort(key=lambda p:p['score'])
        points=[dict(p,audio=warp(p['score'],anchors)) for p in points]
        bars.append(dict(b,audio_start=warp(b['start'],anchors),audio_end=warp(b['end'],anchors),points=points))
    signature=json.dumps([parts,bars,data['sync']],sort_keys=True)
    return dict(id=hashlib.sha256(signature.encode()).hexdigest()[:20],project=project,parts=parts,bars=bars,
                sync=data['sync'],source_name=data['source_name'],score_duration=data['duration'])


def source_xml(project_id, selected='all'):
    data=load(project_id)
    if not data: raise ValueError('Сначала импортируйте MusicXML')
    root=xml_root(data['xml'].encode());shift=storage.load(project_id)['settings']['semitones']
    if selected!='all':
        if selected not in [p['stem'] for p in data['parts']]: raise ValueError('Партия не найдена')
        for part in list(root.findall('part')):
            if part.get('id')!=selected: root.remove(part)
        listing=root.find('part-list')
        for part in list(listing):
            if part.tag!='score-part' or part.get('id')!=selected: listing.remove(part)
    if shift:
        for node in root.findall('.//pitch')+root.findall('.//staff-tuning'):
            prefix='tuning-' if node.tag=='staff-tuning' else ''
            value=pitch(node,prefix)+shift
            if not 0<=value<=127: raise ValueError('Ноты выходят за MIDI-диапазон при таком транспонировании')
            name,alter=[('C',0),('C',1),('D',0),('E',-1),('E',0),('F',0),('F',1),('G',0),('A',-1),('A',0),('B',-1),('B',0)][value%12]
            node.find(prefix+'step').text=name;node.find(prefix+'octave').text=str(value//12-1)
            current=node.find(prefix+'alter')
            if current is None:
                current=ET.Element(prefix+'alter');node.insert(1,current)
            current.text=str(alter)
        # Explicit pitches/accidentals are authoritative after transposition.
        for accidental in root.findall('.//note/accidental'):
            for note in root.findall('.//note'):
                if accidental in list(note): note.remove(accidental)
        for fifths in root.findall('.//key/fifths'):
            old=int(fifths.text);pc=(7*old+shift)%12
            fifths.text=str(min((v for v in range(-7,8) if 7*v%12==pc),key=lambda v:abs(v-old)))
    return ET.tostring(root,encoding='unicode')


def export(project_id, selected, fmt):
    directory=storage.project_dir(project_id)/'exports';directory.mkdir(exist_ok=True)
    target=directory/f'SongLab-{selected}.{fmt}'
    if fmt=='musicxml': target.write_text(source_xml(project_id,selected),encoding='utf-8')
    elif fmt=='json': target.write_text(json.dumps(document(project_id),ensure_ascii=False),encoding='utf-8')
    elif fmt=='mid':
        from . import midi
        doc=document(project_id);parts=[]
        for part in doc['parts']:
            if selected!='all' and part['stem']!=selected: continue
            events=[];active={}
            for n in sorted(part['notes'],key=lambda n:(n['start'],n['pitch'])):
                if n['grace'] or n['end']<=max(0,n['start']):continue
                key=(n['voice'],n['pitch'],n['string'])
                if n['tie_stop'] and key in active:
                    active[key]['end']=n['end']
                else:
                    value=dict(n,start=max(0,n['start']));events.append(value);active[key]=value
                if not n['tie_start']:active.pop(key,None)
            parts.append(dict(name=part['name'],program=part['program'],drums=part['kind']=='drums',notes=events))
        ratio=doc['project']['settings']['tempo']
        midi.write(target,parts,(doc['project']['analysis'].get('bpm') or 120)*ratio,ratio)
    else: raise ValueError('Выберите MusicXML, MIDI или JSON')
    return target


def render(job, project_id, selected='all'):
    import verovio
    import resvg_py
    xml=source_xml(project_id,selected);data=load(project_id)
    digest=hashlib.sha256(xml.encode()).hexdigest()[:20]
    directory=storage.project_dir(project_id)/'score-cache'/digest;directory.mkdir(parents=True,exist_ok=True)
    manifest=directory/'manifest.json'
    if manifest.exists():return json.loads(manifest.read_text(encoding='utf-8'))
    toolkit=verovio.toolkit();toolkit.setOptions(dict(inputFrom='xml',pageWidth=2100,pageHeight=2970,scale=40,
        adjustPageHeight=True,svgViewBox=False,header='none',footer='none',mnumInterval=1))
    if not toolkit.loadData(xml): raise ValueError('Не удалось сверстать MusicXML')
    pages=[]
    for number in range(1,toolkit.getPageCount()+1):
        job.check();job.report(90*number/toolkit.getPageCount(),f'Партитура · лист {number}')
        svg=toolkit.renderToSVG(number);root=ET.fromstring(svg)
        path=directory/f'page-{number:03}.png';path.write_bytes(resvg_py.svg_to_bytes(svg_string=svg,zoom=2,background='white'))
        pages.append(dict(number=number,path=str(path),width=float(root.get('width').replace('px','')),
            height=float(root.get('height').replace('px','')),first_bar=1,last_bar=len(data['bars']),hits=[]))
    xml_path=directory/'score.musicxml';xml_path.write_text(xml,encoding='utf-8')
    result=dict(id=digest,pages=pages,bars=len(data['bars']),duration=storage.load(project_id)['duration'],
        selected=selected,parts=[dict(stem=p['stem'],count=len(p['notes']),ready=True,full=True) for p in data['parts']],musicxml=str(xml_path))
    job.check();manifest.write_text(json.dumps(result));return result
