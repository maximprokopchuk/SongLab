"""Exercise the installed launcher/UI without opening an audio device."""
import json
import os
import time
import traceback
from pathlib import Path
import numpy as np
import soundfile as sf
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont,QRawFont
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt,QPoint
from .app import Window,SyncPanel,configure_application
from .playback import SoundTouch


def fixture_xml():
    info=[];parts=[]
    for i,(name,program,tuning) in enumerate([('Ритм-гитара',31,[40,45,50,55,59,64]),('Соло-гитара',31,[40,45,50,55,59,64]),('Бас',34,[28,33,38,43])],1):
        info.append(f'<score-part id="P{i}"><part-name>{name}</part-name><midi-instrument id="I{i}"><midi-channel>{i}</midi-channel><midi-program>{program}</midi-program></midi-instrument></score-part>')
        bars=[]
        for b in range(8):
            notes=[]
            for j in range(8):
                string=1+j%len(tuning);fret=[0,2,3,5,7,5,3,2][j];value=tuning[-string]+fret
                names=[('C',0),('C',1),('D',0),('E',-1),('E',0),('F',0),('F',1),('G',0),('A',-1),('A',0),('B',-1),('B',0)];step,alter=names[value%12]
                technical=f'<string>{string}</string><fret>{fret}</fret>'
                if i==1:technical+='<other-technical>palm mute</other-technical>'
                if i==2 and j==4:technical+='<harmonic><artificial/></harmonic>'
                notes.append(f'<note><pitch><step>{step}</step><alter>{alter}</alter><octave>{value//12-1}</octave></pitch><duration>1</duration><voice>1</voice><type>eighth</type><notations><technical>{technical}</technical></notations></note>')
            attrs='<attributes><divisions>2</divisions><time><beats>4</beats><beat-type>4</beat-type></time></attributes><direction><sound tempo="120"/></direction>' if b==0 else ''
            bars.append(f'<measure number="{b+1}">{attrs}{"".join(notes)}</measure>')
        parts.append(f'<part id="P{i}">{"".join(bars)}</part>')
    return '<score-partwise version="4.0"><part-list>'+''.join(info)+'</part-list>'+''.join(parts)+'</score-partwise>'


def main():
    output=Path(os.environ['SONGLAB_SMOKE_OUTPUT']);output.mkdir(parents=True,exist_ok=True)
    app=QApplication([]);configure_application(app);window=None
    def until(predicate,seconds=180):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            app.processEvents()
            if predicate():return
            time.sleep(.015)
        raise TimeoutError('GUI/worker operation timed out')
    try:
        if app.platformName()=="windows":
            font=QRawFont.fromFont(QFont("Segoe UI",12))
            assert font.isValid() and all(font.supportsCharacter(ord(c)) for c in "A1Яя")
        processor=SoundTouch();processor.close()
        window=Window();errors=[];window.fail=lambda message:errors.append(str(message));window.show()
        until(lambda:window.ready or errors);assert not errors,errors
        from .. import scores
        authored=scores.parse(scores.xml_root(fixture_xml().encode('utf-8')))
        signal=np.zeros(17*44100,dtype=np.float32)
        for part in authored['parts']:
            for note in part['notes']:
                start=round((note['score_start']+.1)*44100);n=round((note['score_end']-note['score_start'])*44100)
                t=np.arange(n)/44100;envelope=np.minimum(1,t/.01)*np.minimum(1,(n/44100-t)/.03)
                signal[start:start+n]+=(.06*np.sin(2*np.pi*440*2**((note['pitch']-69)/12)*t)*envelope).astype('float32')
        wave=output/'тестовая-песня.wav';sf.write(wave,np.repeat(signal[:,None],2,axis=1),44100)
        previews=os.environ.get('SONGLAB_PREVIEW')=='1'
        window.task('import',dict(path=str(wave),separate=previews))
        until(lambda:not window.busy and window.project is not None or errors);assert not errors,errors
        xml=output/'учебная-партитура.musicxml';xml.write_text(fixture_xml(),encoding='utf-8');window.import_score(xml)
        until(lambda:not window.busy and window.document is not None or errors);assert not errors,errors
        assert len(window.document['parts'])==3 and len(window.document['bars'])==8
        original_pitch=window.document['parts'][0]['notes'][0]['pitch']
        window.set_speed(75);window.pitch.setValue(2);window.count.setCurrentIndex(2);window.persist_settings()
        until(lambda:window.document['parts'][0]['notes'][0]['pitch']==original_pitch+2 or errors);assert not errors,errors
        window.sync_dialog();sync=window.sync_panel;sync.anchors=[dict(score=0,audio=.1),dict(score=16,audio=16.1)];sync.refresh();sync.save()
        until(lambda:not window.busy or errors)
        assert not errors,errors;assert window.document['sync']['method']=='manual';window.sync_dock.hide()
        window.part.setCurrentIndex(1)
        for width in (1040,1280,1480):
            window.resize(width,860);app.processEvents();window.score.rebuild();until(lambda:window.score.key is not None and window.score.key[1]==window.part.currentData() and window.score.key[4]==window.score.viewport().width());layout=window.score.canvas.layout_data
            assert layout and len([c for row in layout.rows for c in row['cells']])==8
        available=window.screen().availableGeometry();window.resize(min(1280,available.width()-24),min(800,available.height()-64));window.move(available.x()+12,available.y()+12);app.processEvents()
        until(lambda:window.score.key[4]==window.score.viewport().width())
        assert available.contains(window.frameGeometry()),(available,window.frameGeometry())
        QTest.mouseClick(window.position,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,QPoint(round(window.position.width()*.75),window.position.height()//2))
        assert window.player.position>window.project['duration']*.6
        window.seek(0);app.processEvents()
        image=window.play.grab().toImage().convertToFormat(window.play.grab().toImage().Format.Format_RGBA8888)
        rgba=np.frombuffer(image.constBits(),dtype=np.uint8).reshape(image.height(),image.bytesPerLine())[:,:image.width()*4].reshape(image.height(),image.width(),4)
        luminance=rgba[4:-4,4:-4,:3].mean(axis=2)/255
        assert np.quantile(luminance,.98)-np.quantile(luminance,.01)>.35,'Button text/background contrast failed'
        until(lambda:not window.score.running and not window.score.debounce.isActive() and window.score.key[4]==window.score.viewport().width());QTest.qWait(100)
        window.grab().save(str(output/'SongLab-Windows.png'))
        results=[]
        window.bridge.request('export_notation',dict(project_id=window.project['id'],stem='all',format='mid'),lambda r,e:results.append((r,e)))
        until(lambda:results);assert results[0][1] is None,results
        assert Path(results[0][0]['path']).stat().st_size>100
        if previews:
            assert len(window.project['stems'])==6
            window.show_mixer();window.preset('guitar');app.processEvents();until(lambda:window.score.key[4]==window.score.viewport().width())
            window.grab().save(str(output/'SongLab-Windows-mixer.png'))
            window.mixer_dock.hide();window.mode.setCurrentIndex(1);app.processEvents();window.score.rebuild();until(lambda:window.score.key[2]=='both' and window.score.key[4]==window.score.viewport().width())
            window.grab().save(str(output/'SongLab-Windows-notes.png'))
            window.sync_dialog();app.processEvents();until(lambda:window.score.key[4]==window.score.viewport().width())
            window.grab().save(str(output/'SongLab-Windows-sync.png'));window.sync_dock.hide()
        (output/'result.json').write_text(json.dumps(dict(status='passed',parts=3,bars=8,live_tempo=.75,transpose=2,count_in=2,manual_sync=True,launcher=True,gui='Qt Widgets UI 2',responsive=True,seek_click=True,audio_device_opened=False,button_contrast=True),indent=2),encoding='utf-8')
        return 0
    except Exception:
        (output/'error.log').write_text(traceback.format_exc(),encoding='utf-8');return 1
    finally:
        if window:window.close()
        app.processEvents()

if __name__=='__main__':raise SystemExit(main())
