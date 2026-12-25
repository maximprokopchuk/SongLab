"""Regression gates and native screenshots for the installed Windows UI 2."""
import copy,json,os,sys,time,faulthandler,gc,threading,xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
from PySide6.QtCore import Qt,QPoint,QTimer,QSignalBlocker
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from songlab import jobs,scores,storage
from songlab.windows.app import Window,configure_application
from songlab.windows.score import ScoreCanvas,Layout
from songlab.windows.smoke import fixture_xml
import songlab.windows.app as app_module

out=Path(sys.argv[1]).resolve();out.mkdir(parents=True,exist_ok=True)
app=QApplication([]);configure_application(app)
def wait(predicate,seconds=15):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        app.processEvents()
        if predicate():return
        QTest.qWait(5)
    raise AssertionError('UI state timed out')
def fixture(count):
    root=ET.fromstring(fixture_xml())
    for part in root.findall('part'):
        original=list(part)
        for c in list(part):part.remove(c)
        for i in range(count):
            m=copy.deepcopy(original[i%8]);m.set('number',str(i+1))
            if i:
                for c in list(m):
                    if c.tag in ('attributes','direction'):m.remove(c)
            part.append(m)
    p=storage.create(f'Учебная композиция · {count} такта');storage.update(p['id'],duration=count*2,analysis=dict(bpm=120,root=4,mode='minor'))
    xml=out/f'fixture-{count}.xml';xml.write_bytes(ET.tostring(root,encoding='utf-8'));d=scores.import_score(jobs.Job('verify-ui'),p['id'],xml)
    d['project']['stems']=[dict(id=s) for s in ('vocals','guitar','bass','drums','piano','other')];return d
paints=[];original_paint=ScoreCanvas.paintEvent
def measured(self,event):
    start=time.perf_counter();original_paint(self,event);paints.append((time.perf_counter()-start)*1000)
ScoreCanvas.paintEvent=measured
w=None
try:
    doc=fixture(164);w=Window(doc,start_worker=False);w.errors=[];w.fail=w.errors.append;commands=[]
    def request(command,payload,callback):
        commands.append(command)
        if command=='settings':callback(copy.deepcopy(w.project),None)
        return 'ui-test'
    w.bridge.request=request;w.projects=[doc['project']]
    with QSignalBlocker(w.library):w.library.addItem(doc['project']['title']);w.library.setCurrentRow(0)
    available=w.screen().availableGeometry();w.resize(min(960,available.width()-24),min(600,available.height()-64));w.move(available.x()+12,available.y()+12);w.show();w.activateWindow();w.part.setCurrentIndex(1)
    wait(lambda:w.score.key and w.score.key[1]==w.part.currentData() and w.score.key[4]==w.score.viewport().width());QTest.qWait(100)
    assert available.contains(w.frameGeometry()),(available,w.frameGeometry())
    for control in (w.play,w.position,w.speed_value,w.pitch,w.count):
        assert control.isVisible() and w.rect().contains(control.mapTo(w,control.rect().bottomRight()))
    fraction=w.score.viewport().width()*w.score.viewport().height()/(w.width()*w.height())
    if w.width()>=900 and w.height()>=580:assert fraction>.55,fraction
    wait(lambda:not w.score.running and not w.score.debounce.isActive() and w.score.key[4]==w.score.viewport().width());QTest.qWait(100)
    w.grab().save(str(out/'practice.png'))
    QTest.mouseClick(w.position,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,w.position.rect().center());position=w.player.position
    assert doc['project']['duration']*.4<position<doc['project']['duration']*.6
    QTest.keyClick(w.position,Qt.Key.Key_Right);assert abs(w.player.position-position-1)<.01
    w.tick();assert abs(w.position.value()/1000-w.player.position)<.01
    w.seek(0);w.show_mixer();QTest.qWait(100);gain=w.track_widgets['guitar'][2]
    if w.mixer_dock.isFloating():w.mixer_dock.activateWindow()
    QTest.qWait(100);gain.setFocus();QTest.qWait(100)
    focused=app.focusWidget() is gain;assert focused,'Mixer control did not receive focus'
    w.mute('guitar');QTest.qWait(30)
    assert w.track_widgets['guitar'][2] is gain and app.focusWidget() is gain
    w.set_speed(75);w.count.setCurrentIndex(2);gain.setValue(80);w.persist_settings();assert 'practice_document' not in commands,commands
    w.grab().save(str(out/'mixer.png'));w.mixer_dock.hide();QTest.qWait(100)
    w.busy=True;w.update_enabled();speed=w.project['settings']['tempo'];w.faster.click();QTest.keyClick(w,Qt.Key.Key_F7)
    assert not w.faster.isEnabled() and not w.presets[0].isEnabled() and w.project['settings']['tempo']==speed
    w.busy=False;w.update_enabled()
    names=[c.accessibleName() for c in (w.position,w.speed_value,w.pitch,w.count,w.volume)];assert all(names)
    wait(lambda:w.score.key[4]==w.score.viewport().width());QTest.qWait(250);paints.clear();QTest.qWait(600)
    idle_count=len(paints);assert idle_count<=1,idle_count
    w.sync_dialog();QTest.qWait(100);w.seek(3);QTest.qWait(30);w.score_seek(9)
    assert abs(w.player.position-3)<.01 and w.sync_panel.bar.value()==5
    w.move_sync_marker(0,1000);assert w.sync_panel.anchors[0]['audio']==1
    if w.sync_dock.isFloating():assert available.contains(w.sync_dock.frameGeometry()),(available,w.sync_dock.frameGeometry())
    wait(lambda:w.score.key[4]==w.score.viewport().width());w.grab().save(str(out/'sync.png'));w.sync_dock.hide()
    large=fixture(900);gaps=[];last=[time.perf_counter()];collections=[]
    trace=(out/'stall-trace.log').open('w',encoding='utf-8')
    def collecting(phase,info):collections.append((phase,info['generation'],time.perf_counter(),threading.get_ident()))
    gc.callbacks.append(collecting)
    faulthandler.dump_traceback_later(.18,file=trace)
    def sample():
        faulthandler.cancel_dump_traceback_later();faulthandler.dump_traceback_later(.18,file=trace)
        now=time.perf_counter();gaps.append((now-last[0])*1000);last[0]=now
    timer=QTimer();timer.setInterval(10);timer.timeout.connect(sample);timer.start()
    started=time.perf_counter();w.score.document=large;w.score.selected='all';w.score.mode='both';w.score.rebuild()
    wait(lambda:w.score.key and w.score.key[0]==large['id']);QTest.qWait(150);timer.stop()
    faulthandler.cancel_dump_traceback_later();gc.callbacks.remove(collecting);trace.close()
    (out/'collections.json').write_text(json.dumps(collections),encoding='utf-8')
    assert not w.errors,w.errors
    assert len(gaps)>3 and max(gaps)<180,gaps
    layout_ready_ms=(time.perf_counter()-started)*1000
    report=dict(status='passed',version='windows.2',platform=app.platformName(),scale=os.environ.get('QT_SCALE_FACTOR','1'),module=app_module.__file__,available=[available.width(),available.height()],window=[w.width(),w.height()],fits_work_area=available.contains(w.frameGeometry()),score_area_fraction=round(fraction,3),seek_click=True,seek_keyboard=True,mixer_identity=True,focus_preserved=focused,settings_commands=commands,idle_paints_per_600ms=idle_count,busy_commands=True,accessible_names=names,sync_select_preserves_audio=True,large_score_layout_ready_ms=round(layout_ready_ms,2),gui_gap_p95_ms=round(float(np.quantile(gaps,.95)),2),gui_gap_max_ms=round(max(gaps),2),audio_device_opened=False)
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False))
except Exception:
    import traceback
    (out/'error.log').write_text(traceback.format_exc(),encoding='utf-8');raise
finally:
    if w:w.dirty_fields.clear();w.settings_timer.stop();w.close();w.player.wait_closed()
