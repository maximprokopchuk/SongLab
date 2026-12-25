import copy
import threading
import time
import pytest
pytest.importorskip('PySide6.QtWidgets')
from PySide6.QtCore import Qt,QEvent,QCoreApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from songlab import storage,scores,jobs
from songlab.windows.app import Window,configure_application
from songlab.windows.smoke import fixture_xml
from songlab.windows.controller import AudioController
from songlab.windows.score import ScoreCanvas

@pytest.fixture(scope='session')
def qtapp():
    app=QApplication.instance() or QApplication([]);configure_application(app);return app

def until(app,predicate):
    end=time.monotonic()+5
    while time.monotonic()<end:
        app.processEvents()
        if predicate():return
        QTest.qWait(10)
    raise AssertionError('UI did not reach expected state')

@pytest.fixture
def window(qtapp,tmp_path):
    p=storage.create('Long practice title — '+('песня '*20));storage.update(p['id'],duration=16,analysis=dict(bpm=120,root=4,mode='minor'))
    xml=tmp_path/'authored.musicxml';xml.write_text(fixture_xml(),encoding='utf-8');doc=scores.import_score(jobs.Job('test'),p['id'],xml)
    doc['project']['stems']=[dict(id=s) for s in ('vocals','guitar','bass','drums','piano','other')]
    w=Window(doc,start_worker=False);w.requests=[];w.errors=[];w.fail=w.errors.append
    def request(command,payload,callback):
        w.requests.append((command,payload))
        if command=='settings':callback(copy.deepcopy(w.project),None)
        elif command=='practice_document':callback(copy.deepcopy(doc),None)
        return 'test'
    w.bridge.request=request;w.resize(960,600);w.show();w.activateWindow()
    until(qtapp,lambda:w.score.key is not None);QTest.qWait(150)
    until(qtapp,lambda:w.score.key[4]==w.score.viewport().width())
    yield w
    w.settings_timer.stop();w.dirty_fields.clear();w.close();w.player.wait_closed();qtapp.processEvents()

def test_seek_track_keyboard_and_drag(window,qtapp):
    w=window;t=w.position
    QTest.mouseClick(t,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,t.rect().center())
    assert 7<w.player.position<9
    before=w.player.position
    QTest.keyClick(t,Qt.Key.Key_Right);assert abs(w.player.position-before-1)<.01
    w.tick();assert abs(t.value()/1000-w.player.position)<.01
    QTest.mousePress(t,Qt.MouseButton.LeftButton,pos=t.rect().topLeft()+t.rect().center()/2)
    assert w.seeking
    QTest.mouseMove(t,t.rect().center());w.tick();assert w.seeking
    QTest.mouseRelease(t,Qt.MouseButton.LeftButton,pos=t.rect().center());assert not w.seeking
    assert 7<w.player.position<9

def test_mixer_focus_and_no_score_reload_for_mix_or_tempo(window,qtapp):
    w=window;w.show_mixer();qtapp.processEvents();gain=w.track_widgets['guitar'][2];gain.setFocus();qtapp.processEvents()
    assert qtapp.focusWidget() is gain
    w.mute('guitar');QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);qtapp.processEvents()
    assert w.track_widgets['guitar'][2] is gain and qtapp.focusWidget() is gain
    w.solo_stem('bass');w.set_speed(75);w.count.setCurrentIndex(2);gain.setValue(60);w.persist_settings()
    assert not any(c=='practice_document' for c,_ in w.requests)
    changes=[p['changes'] for c,p in w.requests if c=='settings'][-1]
    assert changes['tempo']==.75 and changes['muted']==['guitar'] and changes['gains']['guitar']==.6

def test_busy_commands_and_accessible_names(window,qtapp):
    w=window;w.busy=True;w.update_enabled();speed=w.project['settings']['tempo']
    assert not w.faster.isEnabled() and not w.presets[0].isEnabled() and not w.speed_value.isEnabled()
    w.faster.click();QTest.keyClick(w,Qt.Key.Key_F7);w.set_speed(50)
    assert w.project['settings']['tempo']==speed
    for widget in (w.position,w.speed_value,w.pitch,w.count,w.volume,w.part,w.mode):assert widget.accessibleName()
    w.busy=False;w.update_enabled()

def test_idle_score_does_not_repaint_and_compact_canvas(window,qtapp,monkeypatch):
    w=window;paint=[];original=ScoreCanvas.paintEvent
    def measured(self,event):paint.append(1);return original(self,event)
    monkeypatch.setattr(ScoreCanvas,'paintEvent',measured)
    QTest.qWait(200);paint.clear();QTest.qWait(400)
    assert len(paint)<=1
    assert w.score.viewport().height()>=330
    assert w.score.viewport().width()*w.score.viewport().height()/(w.width()*w.height())>.55
    w.resize(512,364);QTest.qWait(200)
    for widget in (w.play,w.position,w.speed_value,w.pitch,w.count):
        assert widget.isVisible() and widget.mapTo(w,widget.rect().bottomRight()).y()<w.height()

def test_sync_uses_score_without_seeking_audio_and_export_does_not_pause(window,qtapp,monkeypatch):
    w=window;w.sync_dialog();qtapp.processEvents();assert not w.sync_dock.isModal()
    w.seek(3);QTest.qWait(30);w.score_seek(9)
    assert abs(w.player.position-3)<.01 and w.sync_panel.bar.value()==5
    w.move_sync_marker(0,1000);assert w.sync_panel.anchors[0]['audio']==1
    paused=[];monkeypatch.setattr(w,'pause',lambda:paused.append(True))
    w.task('export_notation',dict(project_id=w.project['id'],format='mid'),lambda _:None)
    assert paused==[]
    w.busy=False

def test_audio_lifecycle_commands_do_not_block_caller():
    calls=[];main=threading.get_ident()
    class Device:
        def __init__(self):self.position=0;self.countdown=None;self.error=None;self.terminal=False;self.master=1
        def play(self,*args):time.sleep(.06);calls.append(('play',threading.get_ident()))
        def pause(self):time.sleep(.06);calls.append(('pause',threading.get_ident()))
        def seek(self,position):self.pause();self.position=position
        def configure(self,*args):pass
        def update_mix(self,*args):pass
    controller=AudioController(Device);project={'settings':{'tempo':1,'semitones':0}}
    start=time.perf_counter();controller.play(project);controller.seek(4);controller.pause()
    assert time.perf_counter()-start<.03
    end=time.monotonic()+3
    while len(calls)<3 and time.monotonic()<end:time.sleep(.01)
    assert len(calls)>=3 and all(thread!=main for _,thread in calls)
    controller.close();assert controller.wait_closed()


def test_old_layout_result_cannot_replace_returned_selection(window,qtapp,monkeypatch):
    from songlab.windows import score as module
    original=module.Layout
    def slow(*args):
        if args[-1]=='both':time.sleep(.12)
        return original(*args)
    monkeypatch.setattr(module,'Layout',slow)
    w=window;old=w.score.key
    w.score.mode='both';w.score._request()
    assert w.score.running
    w.score.mode=old[2];w.score._request()
    until(qtapp,lambda:not w.score.running)
    assert w.score.key==old
