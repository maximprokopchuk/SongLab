"""Streaming, phase-aligned stem mixing and independent SoundTouch tempo/pitch.

The producer performs file I/O and DSP; the device callback only copies bounded
queued PCM. The same RenderSession is exercised without an audio device in CI.
"""
import ctypes as C
import os
import queue
import sys
import threading
from pathlib import Path
import numpy as np
import soundfile as sf

SR=44100
BLOCK=1024


class SoundTouch:
    def __init__(self):
        path=os.environ.get('SONGLAB_SOUNDTOUCH')
        if not path:
            root=Path(sys.executable).resolve().parent.parent if Path(sys.executable).parent.name=='runtime' else Path(__file__).resolve().parents[3]
            path=str(root/'audio'/'SoundTouchDLL.dll')
        self.dll=C.CDLL(path)
        ptr=C.c_void_p; samples=np.ctypeslib.ndpointer(dtype=np.float32,ndim=2,flags='C_CONTIGUOUS')
        signatures={
            'createInstance':([],ptr),'destroyInstance':([ptr],None),
            'setChannels':([ptr,C.c_uint],C.c_int),'setSampleRate':([ptr,C.c_uint],C.c_int),
            'setTempo':([ptr,C.c_float],None),'setPitchSemiTones':([ptr,C.c_float],None),
            'putSamples':([ptr,samples,C.c_uint],C.c_int),
            'receiveSamples':([ptr,samples,C.c_uint],C.c_uint),'flush':([ptr],C.c_int),
        }
        for name,(args,result) in signatures.items():
            method=getattr(self.dll,'soundtouch_'+name);method.argtypes=args;method.restype=result
            setattr(self,name,method)
        self.handle=self.createInstance()
        if not self.handle:raise RuntimeError('Не удалось создать звуковой процессор')
        self.setChannels(self.handle,2);self.setSampleRate(self.handle,SR)
    def configure(self,tempo,semitones):
        self.setTempo(self.handle,float(tempo));self.setPitchSemiTones(self.handle,float(semitones))
    def put(self,pcm):
        data=np.ascontiguousarray(pcm,dtype=np.float32)
        if not self.putSamples(self.handle,data,len(data)):raise RuntimeError('SoundTouch: ошибка обработки звука')
    def receive(self,n):
        data=np.empty((n,2),dtype=np.float32);count=self.receiveSamples(self.handle,data,n)
        return data[:count]
    def close(self):
        if self.handle:self.destroyInstance(self.handle);self.handle=None


class RenderSession:
    def __init__(self,project,position=0,original=False,solo=(),count_in=True,meter=None):
        self.settings=dict(project['settings']);self.settings['gains']=dict(self.settings.get('gains',{}))
        self.original=original;self.solo=set(solo);self.master=.75
        self.duration=float(project['duration']);self.position=max(0,min(self.duration,position))
        self.a=max(0,float(self.settings.get('loop_a',0)));self.b=min(self.duration,float(self.settings.get('loop_b') or self.duration))
        self.loop=bool(self.settings.get('loop') and self.b>self.a+.1)
        if self.position>=self.duration-.01:self.position=self.a if self.loop else 0
        if self.loop and not self.a<=self.position<self.b:self.position=self.a
        self.input_frame=round(self.position*SR);self.done=False;self.flushed=False
        self.files={};self.lock=threading.RLock();self.dsp=SoundTouch()
        try:
            ids=['original'] if original else [s['id'] for s in project['stems']] or ['original']
            for stem in ids:
                file=sf.SoundFile(Path(project['directory'])/f'{stem}.wav');self.files[stem]=file
                if file.samplerate!=SR or file.channels!=2:raise ValueError('Нужно импортировать аудио через SongLab: 44,1 кГц, стерео')
            bpm,beats,beat_type,scale=meter or (project['analysis'].get('bpm') or 120,4,4,1)
            self.configure(self.settings.get('tempo',1),self.settings.get('semitones',0))
            self.period=60/max(20,bpm)*4/beat_type*scale/self.tempo
            self.beats=beats;self.intro_frames=round(max(0,min(2,self.settings.get('count_in',1)))*beats*self.period*SR) if count_in else 0
            self.intro_cursor=0
        except Exception:self.close();raise
    def configure(self,tempo,semitones):
        with self.lock:
            self.tempo=max(.25,min(2,float(tempo)));self.semitones=max(-12,min(12,int(semitones)))
            self.dsp.configure(self.tempo,self.semitones)
    def update_mix(self,settings,solo,master):
        with self.lock:
            self.settings=dict(settings);self.solo=set(solo);self.master=float(master)
    def _input(self,n=BLOCK):
        end=round((self.b if self.loop else self.duration)*SR)
        count=min(n,end-self.input_frame)
        if count<=0:
            if self.loop:self.input_frame=round(self.a*SR);return self._input(n)
            if not self.flushed:self.dsp.flush(self.dsp.handle);self.flushed=True
            return False
        mix=np.zeros((count,2),dtype=np.float32)
        with self.lock:
            for name,file in self.files.items():
                file.seek(min(self.input_frame,len(file)))
                muted=not self.original and (name in self.settings.get('muted',[]) or (self.solo and name not in self.solo))
                if muted:continue
                data=file.read(count,dtype='float32',always_2d=True)
                mix[:len(data)]+=data*(1 if self.original else self.settings.get('gains',{}).get(name,1))
            self.dsp.put(mix)
        self.input_frame+=count;return True
    def _clicks(self,count):
        frames=np.arange(self.intro_cursor,self.intro_cursor+count)
        period=max(1,round(self.period*SR));phase=frames%period
        frequency=np.where((frames//period)%self.beats==0,1500.,1000.)
        signal=np.sin(2*np.pi*frequency*phase/SR)*np.exp(-phase/220)*.25
        signal[phase>1600]=0
        return np.repeat(signal[:,None],2,axis=1).astype(np.float32)
    def pull(self,count=BLOCK):
        if self.done:return np.empty((0,2),dtype=np.float32),self.position,None
        result=[];remaining=count;countdown=None
        if self.intro_cursor<self.intro_frames:
            n=min(remaining,self.intro_frames-self.intro_cursor);result.append(self._clicks(n))
            self.intro_cursor+=n;remaining-=n
            countdown=max(1,int(np.ceil((self.intro_frames-self.intro_cursor)/SR/self.period)))
        music=0
        while remaining:
            with self.lock:pcm=self.dsp.receive(remaining)
            if len(pcm):result.append(pcm);remaining-=len(pcm);music+=len(pcm)
            elif not self._input():
                with self.lock:pcm=self.dsp.receive(remaining)
                if len(pcm):result.append(pcm);music+=len(pcm);remaining-=len(pcm);continue
                self.done=True;break
        if music:
            self.position+=music*self.tempo/SR
            if self.loop and self.position>=self.b:self.position=self.a+(self.position-self.b)%(self.b-self.a)
            else:self.position=min(self.duration,self.position)
        pcm=np.concatenate(result) if result else np.empty((0,2),dtype=np.float32)
        pcm*=self.master
        peak=float(np.abs(pcm).max()) if len(pcm) else 0
        if peak>.98:pcm*=.98/peak
        return pcm,self.position,countdown if not music else None
    def close(self):
        for file in self.files.values():file.close()
        self.files={};self.dsp.close()


class Player:
    def __init__(self):
        self.session=None;self.stream=None;self.thread=None;self.position=0.;self.playing=False
        self.countdown=None;self.error=None;self.master=.75;self.generation=0
    def play(self,project,original=False,solo=(),count_in=True,meter=None):
        import sounddevice as sd
        self.pause();self.error=None;generation=self.generation
        self.session=RenderSession(project,self.position,original,solo,count_in,meter)
        self.session.master=self.master;self.position=self.session.position
        self.queue=queue.Queue(maxsize=4);self.stopped=threading.Event()
        self.chunk=None;self.chunk_offset=0;self.terminal=False;self.playing=True;self.producer_done=threading.Event()
        session=self.session;stop=self.stopped;pending=self.queue
        def produce():
            try:
                while not stop.is_set():
                    value=session.pull(BLOCK)
                    while not stop.is_set():
                        try:pending.put(value,timeout=.05);break
                        except queue.Full:pass
                    if session.done:break
            except Exception as exc:self.error=str(exc);self.terminal=True
            finally:self.producer_done.set()
        def callback(outdata,frames,timing,status):
            outdata.fill(0);cursor=0
            while cursor<frames:
                if self.chunk is None:
                    try:self.chunk=pending.get_nowait();self.chunk_offset=0
                    except queue.Empty:
                        if self.producer_done.is_set():self.terminal=True
                        return
                    if not len(self.chunk[0]):self.terminal=True;return
                pcm,position,countdown=self.chunk
                n=min(frames-cursor,len(pcm)-self.chunk_offset)
                outdata[cursor:cursor+n]=pcm[self.chunk_offset:self.chunk_offset+n]
                cursor+=n;self.chunk_offset+=n
                if self.chunk_offset==len(pcm):
                    if self.generation==generation:self.position=position;self.countdown=countdown
                    self.chunk=None
        try:
            self.thread=threading.Thread(target=produce,daemon=True);self.thread.start()
            self.stream=sd.OutputStream(samplerate=SR,channels=2,dtype='float32',blocksize=BLOCK,latency='low',callback=callback)
            self.stream.start()
        except Exception:self.pause();raise
    def pause(self):
        self.generation+=1
        if self.stream:self.stream.stop();self.stream.close();self.stream=None
        if self.thread:
            self.stopped.set();self.thread.join(timeout=3)
            # File/DSP work is bounded to one block; never destroy while it runs.
            if self.thread.is_alive():raise RuntimeError('Не удалось остановить звуковой поток')
            self.thread=None
        if self.session:self.session.close();self.session=None
        self.playing=False;self.countdown=None
    def seek(self,position):self.pause();self.position=max(0,float(position))
    def configure(self,tempo,semitones):
        if self.session:self.session.configure(tempo,semitones)
    def update_mix(self,settings,solo):
        if self.session:self.session.update_mix(settings,solo,self.master)
