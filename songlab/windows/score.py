"""Adaptive Qt/QPainter score, using authored MusicXML timing and fingering.

Glyph outlines: unmodified Verovio 6.4.1 Leipzig (LGPL-3.0). See THIRD-PARTY.md.
"""
import bisect
import json
import math
import threading
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from PySide6.QtCore import Qt,QRectF,QPointF,Signal,QObject,QTimer,QRunnable,QThreadPool
from PySide6.QtGui import QPainter,QPainterPath,QColor,QFont,QPen,QPixmap
from PySide6.QtWidgets import QWidget,QScrollArea

INK=QColor('#202622');GRAY=QColor('#89928d');BLUE=QColor('#276ed0')
_NAMES=['C','C#','D','Eb','E','F','F#','G','Ab','A','Bb','B']
def note_name(p):return _NAMES[p%12]+str(p//12-1)
def clock(t):return f'{max(0,int(t))//60}:{max(0,int(t))%60:02}'
def diatonic(p):return (p//12-1)*7+[0,0,1,1,2,3,3,4,4,5,5,6][p%12]
def family(part):return part.get('kind',part['stem'])
def stringed(part):return family(part) in ('guitar','bass') and any(n.get('string') and n.get('fret') is not None for n in part['notes'])
def rhythm(n):return {'whole':16,'half':8,'quarter':4,'eighth':2,'16th':1,'32nd':.5,'64th':.25}.get(n.get('note_type'),4)
def flags(n):return {'eighth':1,'16th':2,'32nd':3,'64th':4}.get(n.get('note_type'),0)
def drum_lane(p):return 4 if p in (35,36) else 3 if p in (37,38,39,40) else 2 if p in (41,43,45,47,48,50) else 1 if p in (42,44,46) else 0

def interpolate(value,points,x,y):
    i=max(0,min(len(points)-2,bisect.bisect_right([p[x] for p in points],value)-1))
    a,b=points[i:i+2]
    return a[y]+(value-a[x])*(b[y]-a[y])/max(1e-8,b[x]-a[x])

@dataclass
class Cell:
    bar:dict
    x:float
    width:float
    ticks:list
    positions:list
    notes:list
    def at(self,offset):
        value=max(0,min(self.bar['length'],offset));i=max(0,min(len(self.ticks)-2,bisect.bisect_right(self.ticks,value)-1))
        a,b=self.ticks[i:i+2];return self.positions[i]+(value-a)*(self.positions[i+1]-self.positions[i])/max(1e-8,b-a)
    def time(self,offset):return interpolate(offset,self.bar['points'],'offset','audio')
    def offset(self,time):return interpolate(time,self.bar['points'],'audio','offset')

_INDEX=OrderedDict()
_INDEX_LOCK=threading.Lock()

class Layout:
    def __init__(self,document,selected,width,zoom=1,mode='tabs'):
        self.parts=[p for p in document['parts'] if p['notes'] and (selected=='all' or p['stem']==selected)]
        self.bars=document['bars'];self.font=17*zoom;self.gap=18*zoom;self.rows=[];self.hits=[]
        self.mode=mode;self.width=max(420,width);label=145
        index_key=(document['id'],selected)
        with _INDEX_LOCK:
            contents=_INDEX.get(index_key)
        if contents is None:
            contents=[[[] for _ in self.parts] for _ in self.bars]
            for pi,part in enumerate(self.parts):
                for n in part['notes']:
                    if 0<=n['bar']<len(self.bars):contents[n['bar']][pi].append(n)
            with _INDEX_LOCK:
                _INDEX[index_key]=contents
                while len(_INDEX)>4:_INDEX.popitem(last=False)
        measures=[]
        for i,b in enumerate(self.bars):
            ticks=sorted(set([0.,b['length']]+[round(j*4/b['beat_type'],7) for j in range(b['beats']) if j*4/b['beat_type']<b['length']]+[round(n['offset'],7) for notes in contents[i] for n in notes]))
            weights=[max(self.font*1.7,(bb-a)*40) for a,bb in zip(ticks,ticks[1:])]
            w=max(205*zoom,sum(weights)+30)
            measures.append((b,ticks,weights,w,contents[i]));self.width=max(self.width,label+40+w)
        groups=[];group=[];occupied=0;usable=self.width-label-40
        for m in measures:
            if group and occupied+m[3]>usable:groups.append(group);group=[];occupied=0
            group.append(m);occupied+=m[3]
        if group:groups.append(group)
        y=15
        for group in groups:
            extra=(usable-sum(m[3] for m in group))/len(group);cells=[];x=label+20
            for b,ticks,weights,w,notes in group:
                w+=extra;positions=[x+16]
                for weight in weights:positions.append(positions[-1]+(w-30)*weight/max(1,sum(weights)))
                cells.append(Cell(b,x,w,ticks,positions,notes));x+=w
            lanes=[];lane_y=y+42
            for pi,part in enumerate(self.parts):
                events=[n for c in cells for n in c.notes[pi]];f=family(part);local=12;staves=[];tab=None
                if f!='drums' and (not stringed(part) or mode!='tabs'):
                    count=2 if f=='piano' and ('2' in part.get('clefs',{}) or any(n.get('staff')==2 for n in events)) else 1
                    for staff in range(1,count+1):
                        bass=part.get('clefs',{}).get(str(staff),{}).get('sign','F' if f=='bass' or staff==2 else 'G')=='F'
                        ref=43 if bass else 64
                        pitches=[n.get('written_pitch',n['pitch']) for n in events if count==1 or n.get('staff',1)==staff]
                        ys=[4*self.gap-(diatonic(p)-diatonic(ref))*self.gap/2 for p in pitches]
                        upper=max(32,26-min(ys,default=0));lower=max(22,max(ys,default=4*self.gap)-4*self.gap+18)
                        staves.append(dict(staff=staff,bass=bass,top=local+upper,ref=ref));local+=upper+4*self.gap+lower+8
                if stringed(part) and mode!='notes':tab=local+20;local+=max(0,len(part['tuning'])-1)*self.gap+100
                if f=='drums':tab=local+16;local+=4*self.gap+85
                lanes.append(dict(pi=pi,y=lane_y,height=max(90,local),tab=tab,staves=staves));lane_y+=max(90,local)+12
            height=max(120,lane_y-y+10)
            row=dict(y=y,height=height,cells=cells,lanes=lanes);self.rows.append(row)
            for lane in lanes:
                part=self.parts[lane['pi']]
                for c in cells:
                    for n in c.notes[lane['pi']]:
                        x=c.at(n['offset'])
                        if lane['tab'] is not None:
                            line=drum_lane(n['pitch']) if family(part)=='drums' else n.get('string',1)-1 if n.get('string') else len(part['tuning'])
                            yy=lane['y']+lane['tab']+line*self.gap
                            self.hits.append((QRectF(x-13,yy-11,26,22),n['start']))
                        for st in lane['staves']:
                            if len(lane['staves'])>1 and n.get('staff',1)!=st['staff']:continue
                            yy=self.note_y(lane,st,n)
                            self.hits.append((QRectF(x-13,yy-11,26,22),n['start']))
            y+=height+25
        self.height=max(100,y)
        self.starts=[b["audio_start"] for b in self.bars]
        self.by_bar={c.bar["index"]:(row,c) for row in self.rows for c in row["cells"]}
    def note_y(self,lane,st,n):return lane['y']+st['top']+4*self.gap-(diatonic(n.get('written_pitch',n['pitch']))-diatonic(st['ref']))*self.gap/2
    def current(self,time):
        if not self.bars:return None,None
        index=max(0,bisect.bisect_right(self.starts,time)-1)
        return self.by_bar.get(index,(None,None))

_GLYPHS=None
def glyph(p,name,x,y,gap,color=INK):
    global _GLYPHS
    if _GLYPHS is None:
        _GLYPHS={}
        for key,commands in json.loads(Path(__file__).with_name('glyphs.json').read_text(encoding='utf-8')).items():
            path=QPainterPath()
            for op,*v in commands:
                if op=='M':path.moveTo(*v)
                elif op=='L':path.lineTo(*v)
                elif op=='C':path.cubicTo(*v)
                else:path.closeSubpath()
            _GLYPHS[key]=path
    p.save();p.translate(x,y);p.scale(gap/250,-gap/250);p.fillPath(_GLYPHS[name],color);p.restore()

def text(p,value,x,y,size=12,color=INK,center=False,bold=False):
    font=QFont('Segoe UI');font.setPixelSize(max(7,round(size)));font.setBold(bold);p.setFont(font);p.setPen(color)
    width=p.fontMetrics().horizontalAdvance(str(value));p.drawText(QPointF(x-width/2 if center else x,y+size),str(value))
def line(p,x,y,xx,yy,color=QColor('#bbc4bd'),width=.8):p.setPen(QPen(color,width));p.drawLine(QPointF(x,y),QPointF(xx,yy))

class ScoreCanvas(QWidget):
    seek=Signal(float)
    def __init__(self,parent=None):
        super().__init__(parent);self.layout_data=None;self.position=0;self.loop=None
        self.tiles=OrderedDict();self.reference=None
        self.setAutoFillBackground(True);palette=self.palette();palette.setColor(self.backgroundRole(),Qt.GlobalColor.white);self.setPalette(palette)
    def configure(self,layout):self.layout_data=layout;self.setToolTip(' · '.join(p.get('name',p['stem']) for p in layout.parts));self.tiles.clear();self.setFixedSize(math.ceil(layout.width),math.ceil(layout.height));self.update()
    def cursor_rect(self,position):
        if not self.layout_data:return QRectF()
        row,c=self.layout_data.current(position)
        if not c:return QRectF()
        return QRectF(c.at(c.offset(position))-3,row['y']+30,6,row['height']-40)
    def move_position(self,position):
        if abs(position-self.position)<.001:return
        previous=self.position;self.position=position
        if not self.layout_data:return
        old_row,old=self.layout_data.current(previous);row,current=self.layout_data.current(position)
        for r,c in ((old_row,old),(row,current)):
            if c and old is not current:self.update(QRectF(c.x,r['y'],c.width,r['height']).toAlignedRect())
        self.update(self.cursor_rect(previous).toAlignedRect());self.update(self.cursor_rect(position).toAlignedRect())
    def paintEvent(self,event):
        if not self.layout_data:return
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);L=self.layout_data
        p.fillRect(event.rect(),Qt.GlobalColor.white)
        row,active=L.current(self.position)
        if active:p.fillRect(QRectF(active.x,row['y']+38,active.width,row['height']-50),QColor('#f2f7ff'))
        if self.loop:
            for r in L.rows:
                if r['y']+r['height']<event.rect().top() or r['y']>event.rect().bottom():continue
                for c in r['cells']:
                    a=max(c.bar['audio_start'],self.loop[0]);b=min(c.bar['audio_end'],self.loop[1])
                    if b>a:p.fillRect(QRectF(c.at(c.offset(a)),r['y']+38,c.at(c.offset(b))-c.at(c.offset(a)),r['height']-50),QColor('#e8f0fb'))
        dpr=self.devicePixelRatioF();tile_height=768
        for y in range(event.rect().top()//tile_height*tile_height,event.rect().bottom()+1,tile_height):
            key=(y,dpr)
            if key not in self.tiles:
                pix=QPixmap(math.ceil(L.width*dpr),math.ceil(tile_height*dpr));pix.setDevicePixelRatio(dpr);pix.fill(Qt.GlobalColor.transparent)
                painter=QPainter(pix);painter.setRenderHint(QPainter.RenderHint.Antialiasing);painter.translate(0,-y)
                self.draw_score(painter,QRectF(0,y,L.width,tile_height));painter.end();self.tiles[key]=pix
                while len(self.tiles)>4:self.tiles.popitem(last=False)
            self.tiles.move_to_end(key);p.drawPixmap(QPointF(0,y),self.tiles[key])
        for pos,color in ((self.position,BLUE),(self.reference,QColor('#8565ce'))):
            if pos is not None:
                r=self.cursor_rect(pos);line(p,r.center().x(),r.top(),r.center().x(),r.bottom(),color,2)
    def draw_score(self,p,area):
        L=self.layout_data;gap=L.gap
        for row in L.rows:
            if row['y']+row['height']<area.top() or row['y']>area.bottom():continue
            top=row['y']+38;bottom=row['y']+row['height']-12
            for c in row['cells']:
                text(p,c.bar['number'],c.x+8,row['y'],13,GRAY,bold=True)
                text(p,clock(c.bar['audio_start']),c.x+38,row['y']+1,10,GRAY)
                text(p,f"{c.bar['beats']}/{c.bar['beat_type']}",c.x+82,row['y']+1,10,GRAY)
                for beat in range(c.bar['beats']):
                    off=beat*4/c.bar['beat_type']
                    if off>=c.bar['length']:break
                    x=c.at(off);line(p,x,top,x,bottom,QColor('#eff2ef'),.6);text(p,beat+1,x,row['y']+21,9,GRAY,True)
            for lane in row['lanes']:
                part=L.parts[lane['pi']];f=family(part)
                text(p,(part.get('name',part['stem'])[:17]+'…' if len(part.get('name',part['stem']))>18 else part.get('name',part['stem'])),16,lane['y']+2,12,bold=True)
                text(p,'TAB' if stringed(part) and L.mode!='notes' else 'Ноты',16,lane['y']+22,9,GRAY)
                for c in row['cells']:
                    notes=c.notes[lane['pi']];groups={}
                    for n in notes:groups.setdefault(round(n['offset'],7),[]).append(n)
                    groups=sorted(groups.items())
                    if lane['tab'] is not None:
                        drum=f=='drums';strings=5 if drum else len(part['tuning']);y=lane['y']+lane['tab']
                        for s in range(strings):
                            yy=y+s*gap;line(p,c.x,yy,c.x+c.width,yy)
                            if c is row['cells'][0]:text(p,['CYM','HH','TOM','SN','BD'][s] if drum else note_name(part['tuning'][strings-1-s]+part['capo']),116,yy-6,9,GRAY,True)
                        line(p,c.x,y,c.x,y+(strings-1)*gap,INK,1);line(p,c.x+c.width,y,c.x+c.width,y+(strings-1)*gap,INK,1)
                        if not notes:glyph(p,'E4E3',c.x+c.width/2,y+gap,gap*.75)
                        for off,events in groups:
                            x=c.at(off)
                            for n in events:
                                if drum:
                                    yy=y+drum_lane(n['pitch'])*gap
                                    if drum_lane(n['pitch'])<2:line(p,x-4,yy-4,x+4,yy+4,INK,1.5);line(p,x-4,yy+4,x+4,yy-4,INK,1.5)
                                    else:p.setBrush(INK);p.setPen(Qt.PenStyle.NoPen);p.drawEllipse(QRectF(x-5,yy-3,10,6))
                                elif n.get('string') and n.get('fret') is not None and 1<=n['string']<=strings:
                                    yy=y+(n['string']-1)*gap;value='x' if n.get('dead') else f"({n['fret']})" if n.get('tie_stop') else str(n['fret'])
                                    font=L.font*(.75 if n.get('grace') or n.get('tie_stop') else 1);p.fillRect(QRectF(x-max(font,len(value)*font*.67)/2-2,yy-font*.62,max(font,len(value)*font*.67)+4,font*1.35),Qt.GlobalColor.white)
                                    text(p,value,x,yy-font*.68,font,center=True)
                                else:text(p,note_name(n['pitch']),x,y+strings*gap,9,QColor('#a54e3e'),True)
                            marks=set(t for n in events for t in n.get('techniques',[]));labels=[]
                            if 'palm-mute' in marks:
                                index=next(i for i,(o,_) in enumerate(groups) if o==off)
                                previous=set(t for n in groups[index-1][1] for t in n.get('techniques',[])) if index else set()
                                if 'palm-mute' not in previous:
                                    labels.append('P.M.');end=x
                                    for o,ev in groups[index+1:]:
                                        if not any('palm-mute' in n.get('techniques',[]) for n in ev):break
                                        end=c.at(o)
                                    if end>x+24:
                                        p.setPen(QPen(INK,.8,Qt.PenStyle.DotLine));p.drawLine(QPointF(x+23,y-21),QPointF(end+8,y-21));line(p,end+8,y-24,end+8,y-18,INK,.8)
                            if 'vibrato' in marks:
                                wave=QPainterPath(QPointF(x-10,y-22))
                                for k in range(4):wave.cubicTo(x-8+k*5,y-29,x-7+k*5,y-15,x-5+k*5,y-22)
                                p.setPen(QPen(INK,1));p.setBrush(Qt.BrushStyle.NoBrush);p.drawPath(wave)
                            if any('harmonic' in t for t in marks):
                                diamond=QPainterPath(QPointF(x,y-29));diamond.lineTo(x+5,y-23);diamond.lineTo(x,y-17);diamond.lineTo(x-5,y-23);diamond.closeSubpath()
                                p.setPen(QPen(INK,1));p.setBrush(Qt.BrushStyle.NoBrush);p.drawPath(diamond)
                            if 'slide:start' in marks:line(p,x-7,y-17,x+7,y-29,INK,1.2)
                            for t in sorted(marks):
                                if t.startswith('bend:'):
                                    down=float(t[5:])<0;tip_y=y-15 if down else y-34
                                    line(p,x-4,y-20,x+9,tip_y,INK,1.1);line(p,x+9,tip_y,x+4,tip_y+(5 if not down else -5),INK,1.1)
                                    labels.append(t[5:].lstrip('-'))
                            for t,label in [('hammer-on:start','H'),('pull-off:start','P'),('tap','T')]:
                                if any(v==t or v.startswith(t+':') for v in marks):labels.append(label)
                            text(p,' '.join(labels),x,y-30,10,center=True)
                            ry=y+(strings-1)*gap+30;r=min(rhythm(n) for n in events)
                            if r<16:
                                line(p,x,ry-16,x,ry+11,INK,1.2)
                                if r>=8:p.setPen(QPen(INK,1));p.setBrush(Qt.BrushStyle.NoBrush);p.drawEllipse(QRectF(x-4,ry+7,8,5))
                                for flag in range(max(flags(n) for n in events)):
                                    neighbor=next(((o,e) for o,e in groups if o>off and int(o)==int(off) and max(flags(n) for n in e)>flag),None)
                                    yy=ry+11-flag*5
                                    if neighbor:line(p,x,yy,c.at(neighbor[0]),yy,INK,3)
                                    elif not any(o<off and int(o)==int(off) and max(flags(n) for n in ev)>flag for o,ev in groups):
                                        path=QPainterPath(QPointF(x,yy));path.cubicTo(x+10,yy-2,x+10,yy-8,x+7,yy-11);p.setPen(QPen(INK,1.3));p.setBrush(Qt.BrushStyle.NoBrush);p.drawPath(path)
                                if any(n.get('dots',0) for n in events):p.setBrush(INK);p.drawEllipse(QRectF(x+5,ry+1,3,3))
                            if events[0].get('tuplet',0)>1:text(p,events[0]['tuplet'],x,ry+15,9,center=True)
                    for st in lane['staves']:
                        y=lane['y']+st['top']
                        for i in range(5):line(p,c.x,y+i*gap,c.x+c.width,y+i*gap)
                        for x in (c.x,c.x+c.width):line(p,x,y,x,y+4*gap,INK,1)
                        if c is row['cells'][0]:glyph(p,'E062' if st['bass'] else 'E050',98,y+(1 if st['bass'] else 3)*gap,gap*.9)
                        events=[n for n in notes if len(lane['staves'])==1 or n.get('staff',1)==st['staff']]
                        if not events:glyph(p,'E4E3',c.x+c.width/2,y+gap,gap*.75)
                        for n in events:
                            x=c.at(n['offset']);yy=L.note_y(lane,st,n)
                            ledger=y-gap
                            while ledger>=yy-1:line(p,x-9,ledger,x+9,ledger,INK,1);ledger-=gap
                            ledger=y+5*gap
                            while ledger<=yy+1:line(p,x-9,ledger,x+9,ledger,INK,1);ledger+=gap
                            r=rhythm(n);glyph(p,'E0A2' if r>=16 else 'E0A3' if r>=8 else 'E0A4',x-gap*.45,yy,gap*.8)
                            if n['pitch']%12 in (1,3,6,8,10):glyph(p,'E262',x-20,yy,gap*.75)
                            if r<16:
                                line(p,x+6,yy,x+6,yy-28,INK,1.2)
                                for flag in range(flags(n)):line(p,x+6,yy-28+flag*5,x+14,yy-18+flag*5,INK,1.4)
                            for dot in range(n.get('dots',0)):p.setBrush(INK);p.setPen(Qt.PenStyle.NoPen);p.drawEllipse(QRectF(x+10+dot*4,yy-2,3,3))
                            if n.get('tie_stop'):
                                path=QPainterPath(QPointF(x-11,yy+9));path.cubicTo(x-7,yy+16,x+1,yy+16,x+5,yy+9);p.setPen(QPen(INK,1));p.setBrush(Qt.BrushStyle.NoBrush);p.drawPath(path)
            line(p,165,bottom+8,L.width-20,bottom+8,QColor('#e3e9e3'),.6)
    def mousePressEvent(self,event):
        if not self.layout_data:return
        point=event.position();hits=[(rect,time) for rect,time in self.layout_data.hits if rect.adjusted(-3,-3,3,3).contains(point)]
        if hits:self.seek.emit(max(0,min(hits,key=lambda h:abs(h[0].center().y()-point.y()))[1]));return
        for row in self.layout_data.rows:
            if row['y']<=point.y()<row['y']+row['height']:
                for c in row['cells']:
                    if c.x<=point.x()<=c.x+c.width:
                        offset=interpolate(point.x(),[dict(x=x,t=t) for x,t in zip(c.positions,c.ticks)],'x','t');self.seek.emit(max(0,c.time(offset)));return

class _LayoutSignal(QObject):
    done=Signal(object)

class _LayoutTask(QRunnable):
    def __init__(self,key,args,signal):super().__init__();self.key=key;self.args=args;self.signal=signal
    def run(self):
        try:result=(self.key,Layout(*self.args),None)
        except Exception as exc:result=(self.key,None,str(exc))
        try:self.signal.done.emit(result)
        except RuntimeError:pass

class ScoreScroll(QScrollArea):
    manual=Signal()
    loading=Signal(bool)
    failed=Signal(str)
    def __init__(self,parent=None):
        super().__init__(parent);self.canvas=ScoreCanvas();self.setWidget(self.canvas)
        self.document=None;self.selected='all';self.mode='tabs';self.zoom=1.;self.key=None;self.last_row=None;self.follow=True
        self.requested=None;self.running=False;self.pending=None;self.closed=False;self.layouts=OrderedDict()
        self.signal=_LayoutSignal(self);self.signal.done.connect(self._finished)
        self.debounce=QTimer(self);self.debounce.setSingleShot(True);self.debounce.timeout.connect(self._request)
        self.verticalScrollBar().sliderPressed.connect(self.manual.emit)
        self.verticalScrollBar().actionTriggered.connect(lambda _:self.manual.emit())
        self.horizontalScrollBar().actionTriggered.connect(lambda _:self.manual.emit())
    def wheelEvent(self,event):self.manual.emit();super().wheelEvent(event)
    def resizeEvent(self,event):super().resizeEvent(event);self.rebuild()
    def rebuild(self):
        if self.document and not self.closed:self.debounce.start(60)
    def _request(self):
        if self.closed or not self.document:return
        key=(self.document['id'],self.selected,self.mode,self.zoom,self.viewport().width())
        self.requested=key
        if key==self.key:self.pending=None;return
        args=(self.document,self.selected,max(300,self.viewport().width()),self.zoom,self.mode)
        if self.running:self.pending=(key,args);return
        self._launch(key,args)
    def _launch(self,key,args):
        if key in self.layouts:self._apply(key,self.layouts[key]);self.loading.emit(False);return
        self.running=True;self.loading.emit(True)
        QThreadPool.globalInstance().start(_LayoutTask(key,args,self.signal))
    def _finished(self,result):
        self.running=False;key,layout,error=result
        if self.closed:return
        if error:self.failed.emit(error)
        elif key==self.requested:self._apply(key,layout)
        if self.pending:
            key,args=self.pending;self.pending=None
            if key!=self.key:self._launch(key,args)
        else:self.loading.emit(False)
    def _apply(self,key,layout):
        self.key=key;self.layouts[key]=layout
        while len(self.layouts)>3:self.layouts.popitem(last=False)
        self.canvas.configure(layout);self.last_row=None;self.set_position(self.canvas.position)
    def set_position(self,position):
        self.canvas.move_position(position)
        if self.follow and self.canvas.layout_data:
            row,cell=self.canvas.layout_data.current(position)
            if row is not None and row['y']!=self.last_row:self.verticalScrollBar().setValue(round(row['y']-12));self.last_row=row['y']
            if cell:
                x=cell.at(cell.offset(position));scroll=self.horizontalScrollBar()
                if x<scroll.value()+10 or x>scroll.value()+self.viewport().width()-15:scroll.setValue(max(0,round(x-self.viewport().width()*.4)))
    def shutdown(self):self.closed=True;self.debounce.stop();self.pending=None
