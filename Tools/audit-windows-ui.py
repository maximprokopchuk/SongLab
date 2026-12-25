"""Read-only UI probes against the packaged app; no audio device or worker needed.

Synthetic authored score only. Expected defects are observations, not test failures.
Run with the installed engine on PYTHONPATH and a disposable SONGLAB_DATA folder.
"""
import copy
import json
import os
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPoint, QTimer, Qt
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QSlider
import shiboken6

from songlab import jobs, scores, storage
from songlab.windows import score as score_ui
from songlab.windows.app import Window, SyncDialog, configure_application
import songlab.windows.app as app_module
from songlab.windows.smoke import fixture_xml


OUTPUT = Path(sys.argv[1]).resolve()
OUTPUT.mkdir(parents=True, exist_ok=True)
app = QApplication([])
configure_application(app)
report = {'scale': os.environ.get('QT_SCALE_FACTOR', '1'), 'platform': app.platformName(), 'audio_device_opened': False, 'app_module': app_module.__file__}


def rect(value):
    return [value.x(), value.y(), value.width(), value.height()]


def elapsed(call, repeat=1):
    values = []
    for _ in range(repeat):
        start = time.perf_counter(); call(); values.append((time.perf_counter()-start)*1000)
    return {'median_ms': round(float(np.median(values)), 3), 'max_ms': round(max(values), 3)}


def fixture(count):
    root = ET.fromstring(fixture_xml())
    for part in root.findall('part'):
        source = list(part)
        for child in list(part): part.remove(child)
        for i in range(count):
            measure = copy.deepcopy(source[i % len(source)])
            measure.set('number', str(i+1))
            if i:
                for child in list(measure):
                    if child.tag in ('attributes', 'direction'): measure.remove(child)
            part.append(measure)
    p = storage.create('Учебная композиция — три партии')
    storage.update(p['id'], duration=count*2, analysis={'bpm': 120, 'root': 4, 'mode': 'minor'})
    path = OUTPUT/f'fixture-{count}.musicxml'; path.write_bytes(ET.tostring(root, encoding='utf-8'))
    doc = scores.import_score(jobs.Job('audit'), p['id'], path)
    doc['project']['stems'] = [{'id': s} for s in ('vocals','guitar','bass','drums','piano','other')]
    return doc


class Canvas(score_ui.ScoreCanvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs); self.paints = []
    def paintEvent(self, event):
        start = time.perf_counter(); super().paintEvent(event)
        self.paints.append((time.perf_counter()-start)*1000)


score_ui.ScoreCanvas = Canvas
doc = fixture(164)
report['fixture'] = {'bars': len(doc['bars']), 'parts': len(doc['parts']), 'notes': sum(len(p['notes']) for p in doc['parts'])}
report['document'] = {'json_bytes': len(json.dumps(doc).encode()), **elapsed(lambda: scores.document(doc['project']['id']), 3)}
window = Window(copy.deepcopy(doc), start_worker=False)
window.fail = lambda error: report.setdefault('ui_errors', []).append(str(error))
window.tabs.setCurrentIndex(1); window.part.setCurrentIndex(1); window.show(); app.processEvents()
window.timer.stop()
requests = []


def request(command, payload, callback):
    requests.append(command)
    if command == 'settings': callback(copy.deepcopy(window.project), None)
    elif command == 'practice_document':
        result = copy.deepcopy(doc); result['project'] = copy.deepcopy(window.project); callback(result, None)
    elif command == 'projects': callback([], None)
    return 'audit'


window.bridge.request = request
screen = window.screen(); available = screen.availableGeometry()
report['screen'] = {'available_logical': rect(available), 'device_pixel_ratio': screen.devicePixelRatio()}
report['geometry'] = []
for width, height in ((1280,900),(1040,720),(1366,768)):
    window.resize(width,height); window.move(available.x()+8,available.y()+8); app.processEvents()
    report['geometry'].append({'requested': [width,height], 'actual': [window.width(),window.height()], 'frame': rect(window.frameGeometry()), 'fits_work_area': available.contains(window.frameGeometry()), 'score_viewport': rect(window.score.viewport().rect()), 'score_area_fraction': round(window.score.viewport().width()*window.score.viewport().height()/(window.width()*window.height()),3)})
    window.grab().save(str(OUTPUT/f'notes-{width}x{height}.png'))

window.resize(1280,900); app.processEvents()
window.player.position=0; window.tick()
signals = {'pressed':0,'released':0,'changed':0}
for name, signal in [('pressed', window.position.sliderPressed), ('released', window.position.sliderReleased), ('changed', window.position.valueChanged)]:
    signal.connect(lambda *args, name=name: signals.__setitem__(name, signals[name]+1))
QTest.mouseClick(window.position, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(round(window.position.width()*.75),window.position.height()//2))
after_click=window.position.value(); window.tick()
report['seek_track_click'] = {'signals': signals, 'slider_after_click_ms': after_click, 'audio_position_after_tick_s': window.player.position, 'slider_after_tick_ms': window.position.value()}
window.position.setFocus(); QTest.keyClick(window.position,Qt.Key.Key_Right)
after_key=window.position.value(); window.tick()
report['seek_keyboard']={'slider_after_right_ms':after_key,'audio_position_after_tick_s':window.player.position,'slider_after_tick_ms':window.position.value()}

report['settings_roundtrips']={}
for name, call in [('tempo',lambda:window.set_speed(75)),('count_in',lambda:window.count.setCurrentIndex(2)),('gain',lambda:window.gain('guitar',80,window.at)),('mute',lambda:window.mute('guitar'))]:
    requests.clear(); call(); window.persist_settings()
    report['settings_roundtrips'][name]=list(requests)

window.busy=True; window.update_enabled()
buttons={w.text():w for w in window.findChildren(QPushButton)}
report['busy_state']={'speed_slider_enabled':window.speed.isEnabled(),'plus_5_button_enabled':buttons['+5'].isEnabled(),'preset_50_enabled':buttons['50%'].isEnabled(),'part_picker_enabled':window.part.isEnabled(),'zoom_enabled':window.zoom.isEnabled(),'metadata_button_enabled':window.metadata.isEnabled()}
before=window.project['settings']['tempo']; buttons['+5'].click()
report['busy_state']['tempo_before_after_click']=[before,window.project['settings']['tempo']]
window.busy=False; window.update_enabled(); window.persist_settings()

window.tabs.setCurrentIndex(0); app.processEvents()
sliders=window.tracks_host.findChildren(QSlider); first=sliders[0]; first.setFocus(); app.processEvents()
before_focus=app.focusWidget() is first
window.mute('guitar'); QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete); app.processEvents()
report['mixer_recreation']={'focused_before':before_focus,'old_slider_alive_after_mute':shiboken6.isValid(first),'focused_after':type(app.focusWidget()).__name__ if app.focusWidget() else None}
window.persist_settings()

report['accessible_controls']=[]
for name, widget in [('tempo',window.speed),('position',window.position),('master',window.volume),('pitch',window.pitch),('count_in',window.count)]:
    interface=QAccessible.queryAccessibleInterface(widget)
    report['accessible_controls'].append({'control':name,'accessible_name':interface.text(QAccessible.Text.Name) if interface else None,'tooltip':widget.toolTip()})

window.tabs.setCurrentIndex(1); app.processEvents()
window.timer.start(33)
start_cpu=time.process_time(); start=time.perf_counter(); before=len(window.score.canvas.paints)
QTest.qWait(1500)
delta=time.perf_counter()-start; paints=window.score.canvas.paints[before:]
report['idle_visible_score']={'seconds':round(delta,3),'paints':len(paints),'paints_per_second':round(len(paints)/delta,1),'paint_total_ms':round(sum(paints),2),'paint_max_ms':round(max(paints,default=0),2),'process_cpu_ms':round((time.process_time()-start_cpu)*1000,2),'audio_playing':window.player.playing}
window.timer.stop()

window.part.setCurrentIndex(0);window.mode.setCurrentIndex(1);app.processEvents()
window.score.follow=False;window.score.verticalScrollBar().setValue(window.score.verticalScrollBar().maximum());app.processEvents()
report['full_score_end']={'canvas':[window.score.canvas.width(),window.score.canvas.height()],'scroll_maximum':window.score.verticalScrollBar().maximum()}
window.grab().save(str(OUTPUT/'score-end-164.png'))
window.part.setCurrentIndex(1);window.mode.setCurrentIndex(0);window.score.verticalScrollBar().setValue(0);app.processEvents()

report['layout_cost']={}
for count in (164,900):
    sample=doc if count==164 else fixture(count)
    report['layout_cost'][str(count)]={mode:elapsed(lambda mode=mode:score_ui.Layout(sample,'all',980,1,mode),3) for mode in ('tabs','both')}
    report['layout_cost'][str(count)]['resize_sequence_20_steps']=elapsed(lambda:[score_ui.Layout(sample,'all',w,1,'both') for w in range(980,1180,10)])

window.project['title']='Очень длинное название песни и исполнителя — '*5
window.title.setText(window.project['title']); window.resize(1040,720); app.processEvents()
title_width=window.title.fontMetrics().horizontalAdvance(window.title.text())
report['long_title']={'window_actual':[window.width(),window.height()],'minimum_size_hint': [window.minimumSizeHint().width(),window.minimumSizeHint().height()],'label_width':window.title.width(),'text_width':title_width,'word_wrap':window.title.wordWrap()}
window.grab().save(str(OUTPUT/'long-title.png'))
window.title.setText('Учебная композиция — три партии'); window.resize(1280,900); app.processEvents()

sync=SyncDialog(window);sync.show();app.processEvents();sync.grab().save(str(OUTPUT/'sync.png'))
report['sync_geometry']={'frame':rect(sync.frameGeometry()),'fits_work_area':available.contains(sync.frameGeometry())}
sync.close()
if app.platformName()=='windows':screen.grabWindow(0).save(str(OUTPUT/'desktop-workarea.png'))
(OUTPUT/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
window.settings_timer.stop();window.settings_dirty=False;window.close()
print(json.dumps(report,ensure_ascii=False,indent=2))
