"""Own device, files and DSP lifecycle on one command thread, never the Qt thread."""
import copy
import threading
from collections import deque
from .playback import Player


class AudioController:
    def __init__(self, factory=Player):
        self._factory=factory;self._condition=threading.Condition();self._queue=deque();self._revision=0
        self.position=0.;self.playing=False;self.countdown=None;self.error=None;self.terminal=False;self.master=.75
        self._closed=False;self._thread=threading.Thread(target=self._run,name='SongLab audio control',daemon=True);self._thread.start()
    def _send(self,kind,args=(),transition=False):
        with self._condition:
            if self._closed:return
            if transition:self._revision+=1
            revision=self._revision
            if kind in ('configure','mix'):
                self._queue=deque(c for c in self._queue if c[1]!=kind)
            self._queue.append((revision,kind,args));self._condition.notify()
    def play(self,project,original=False,solo=(),count_in=True,meter=None):
        self.error=None;self.terminal=False;self.playing=True
        self._send('play',(copy.deepcopy(project),original,set(solo),count_in,meter,self.position,self.master),True)
    def pause(self):
        self.playing=False;self.countdown=None;self._send('pause',transition=True)
    def seek(self,position):
        self.position=max(0,float(position));self.countdown=None;self.terminal=False
        self._send('seek',(self.position,self.playing),True)
    def configure(self,tempo,semitones):self._send('configure',(tempo,semitones))
    def update_mix(self,settings,solo):self._send('mix',(copy.deepcopy(settings),set(solo),self.master))
    def close(self):
        self.playing=False
        with self._condition:
            self._closed=True;self._queue.clear();self._queue.append((self._revision+1,'close',()));self._condition.notify()
    def wait_closed(self,timeout=5):self._thread.join(timeout);return not self._thread.is_alive()
    def _run(self):
        player=self._factory();active_revision=0;last_play=None
        while True:
            with self._condition:
                if not self._queue:self._condition.wait(.015)
                command=self._queue.popleft() if self._queue else None
            try:
                if command:
                    revision,kind,args=command
                    if kind=='close':
                        try:player.pause()
                        except Exception as exc:self.error=str(exc)
                        return
                    if kind=='play':
                        project,original,solo,count,meter,position,master=args
                        player.position=position;player.master=master;last_play=(project,original,solo,meter)
                        player.play(project,original,solo,count,meter);active_revision=revision
                    elif kind=='pause':player.pause();active_revision=revision
                    elif kind=='seek':
                        position,resume=args;player.seek(position);active_revision=revision
                        if resume and last_play:
                            project,original,solo,meter=last_play;player.play(project,original,solo,False,meter)
                    elif kind=='configure':
                        player.configure(*args)
                        if last_play:last_play[0]['settings'].update(tempo=args[0],semitones=args[1])
                    elif kind=='mix':
                        settings,solo,master=args;player.master=master;player.update_mix(settings,solo)
                        if last_play:
                            last_play[0]['settings'].update(settings);last_play=(last_play[0],last_play[1],solo,last_play[3])
                with self._condition:
                    if active_revision==self._revision:
                        self.position=player.position;self.countdown=player.countdown;self.terminal=getattr(player,'terminal',False)
                        if player.error:self.error=player.error;player.error=None;self.playing=False
            except Exception as exc:
                with self._condition:
                    if not command or command[0]==self._revision:self.error=str(exc);self.playing=False
