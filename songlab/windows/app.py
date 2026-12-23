"""SongLab Windows desktop. Qt Widgets and local PCM; no browser or web view."""
import argparse
import copy
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QUrl,QSignalBlocker,QRectF
from PySide6.QtGui import QAction,QKeySequence,QShortcut,QDesktopServices,QPainter,QImage,QPageSize,QPdfWriter,QColor,QPalette,QIcon
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QListWidget,
    QSplitter,QTabWidget,QSlider,QComboBox,QSpinBox,QDoubleSpinBox,QCheckBox,QFileDialog,QInputDialog,QMessageBox,
    QDialog,QDialogButtonBox,QLineEdit,QFormLayout,QProgressBar,QScrollArea,QTableWidget,QTableWidgetItem,QMenu,QGroupBox)
from .. import storage,__version__
from .bridge import Bridge
from .playback import Player
from .score import ScoreScroll,clock,note_name,interpolate

NAMES={'vocals':'Вокал','guitar':'Гитары','bass':'Бас','drums':'Ударные','piano':'Клавиши','other':'Остальное','original':'Полный микс'}
COLORS={'vocals':'#c3a3db','guitar':'#edb580','bass':'#8fbad6','drums':'#a6c494','piano':'#d9c785','other':'#9cc0b8'}

def row(*widgets):
    layout=QHBoxLayout();layout.setContentsMargins(0,0,0,0)
    for widget in widgets:
        if widget is None:layout.addStretch()
        elif isinstance(widget,str):layout.addWidget(QLabel(widget))
        else:layout.addWidget(widget)
    return layout

def button(title,callback):
    widget=QPushButton(title);widget.clicked.connect(lambda checked=False:callback());return widget

def spin(minimum,maximum,value=0,decimals=None):
    w=QSpinBox() if decimals is None else QDoubleSpinBox();w.setRange(minimum,maximum);w.setValue(value)
    w.setKeyboardTracking(False)
    if decimals is not None:w.setDecimals(decimals)
    return w

def slider(minimum,maximum,value=0):
    w=QSlider(Qt.Orientation.Horizontal);w.setRange(minimum,maximum);w.setValue(value);return w

def blocked_set(widget,value):
    with QSignalBlocker(widget):widget.setValue(value)


class SyncDialog(QDialog):
    def __init__(self,window):
        super().__init__(window);self.window=window;self.setWindowTitle('Синхронизация нот и записи');self.resize(700,560)
        self.anchors=copy.deepcopy(window.document['sync']['anchors']);self.initial=window.document['sync']['method']!='manual'
        self.bars=window.document['bars'];layout=QVBoxLayout(self)
        help=QLabel('Найдите один и тот же момент в записи и в нотах. Укажите такт и долю, затем добавьте точку.\nДве точки компенсируют смещение и общий темп; дополнительные — расхождения внутри песни.');help.setWordWrap(True);layout.addWidget(help)
        self.time=spin(0,window.project['duration'],window.player.position,3);self.time.setSuffix(' с')
        self.play=button('Играть / пауза',lambda:window.toggle_play(False));self.time.editingFinished.connect(lambda:window.seek(self.time.value()))
        self.seekbar=slider(0,round(window.project['duration']*1000),round(window.player.position*1000));self.seekbar.sliderReleased.connect(lambda:window.seek(self.seekbar.value()/1000))
        layout.addLayout(row(self.play,self.seekbar,self.time))
        self.bar=spin(1,len(self.bars),1);self.beat=spin(1,32,1,3)
        self.bar.valueChanged.connect(self.meter);self.meter()
        layout.addLayout(row('Такт',self.bar,'Доля',self.beat,button('К такту',lambda:window.seek(self.bars[self.bar.value()-1]['audio_start'])),button('Добавить точку здесь',self.add)))
        layout.addWidget(QLabel('Доля 1 — начало такта. Первая ручная точка заменяет предварительную разметку.'))
        self.table=QTableWidget(0,3);self.table.setHorizontalHeaderLabels(['Место в нотах','Аудио, секунды','']);self.table.horizontalHeader().setStretchLastSection(True);self.table.setColumnWidth(0,270);self.table.setColumnWidth(1,155)
        layout.addWidget(self.table);self.status=QLabel('');layout.addWidget(self.status)
        layout.addLayout(row(button('−50 мс',lambda:self.shift(-.05)),button('+50 мс',lambda:self.shift(.05)),None,button('По длине записи',self.reset)))
        self.apply=button('Применить синхронизацию',self.save);layout.addLayout(row(button('Закрыть',self.close),None,self.apply))
        self.refresh();self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(50)
    def meter(self):
        b=self.bars[self.bar.value()-1];self.beat.setMaximum(max(1,1+b['length']*b['beat_type']/4-.001))
    def tick(self):
        if not self.time.hasFocus():blocked_set(self.time,self.window.player.position)
        if not self.seekbar.isSliderDown():blocked_set(self.seekbar,round(self.window.player.position*1000))
    def read(self):
        for i,a in enumerate(self.anchors):a['audio']=self.table.cellWidget(i,1).value()
    def refresh(self):
        self.table.setRowCount(len(self.anchors))
        for i,a in enumerate(self.anchors):
            b=next((b for b in reversed(self.bars) if b['start']<=a['score']+.001),self.bars[0])
            off=interpolate(a['score'],b['points'],'score','offset') if b.get('points') else (a['score']-b['start'])*b['length']/(b['end']-b['start'])
            item=QTableWidgetItem(f"Такт {b['index']+1} · доля {1+off*b['beat_type']/4:.3f}");item.setFlags(item.flags()&~Qt.ItemFlag.ItemIsEditable);self.table.setItem(i,0,item)
            time=spin(-7200,7200,a['audio'],3);self.table.setCellWidget(i,1,time)
            self.table.setCellWidget(i,2,button('Удалить',lambda checked=False,index=i:self.remove(index)))
    def remove(self,index):self.read();self.anchors.pop(index);self.refresh()
    def add(self):
        self.read()
        if self.initial:self.anchors=[];self.initial=False
        b=self.bars[self.bar.value()-1];off=(self.beat.value()-1)*4/b['beat_type']
        score=interpolate(off,b['points'],'offset','score') if b.get('points') else b['start']+(b['end']-b['start'])*off/b['length']
        self.anchors=[a for a in self.anchors if abs(a['score']-score)>.0001]+[dict(score=score,audio=self.window.player.position)]
        self.anchors.sort(key=lambda a:a['score']);self.refresh()
    def shift(self,amount):
        self.read()
        for a in self.anchors:a['audio']+=amount
        self.refresh()
    def reset(self):
        self.anchors=[dict(score=0,audio=0),dict(score=self.window.document['score_duration'],audio=self.window.project['duration'])];self.initial=True;self.refresh()
    def save(self):
        self.read();self.apply.setEnabled(False)
        def done(document):self.window.use_document(document);self.status.setText('Синхронизация сохранена');self.apply.setEnabled(True)
        def failed(message):self.status.setText(message);self.apply.setEnabled(True)
        self.window.task('sync_score',dict(project_id=self.window.project['id'],anchors=self.anchors),done,failed)


class Window(QMainWindow):
    def __init__(self,preview=None,start_worker=True):
        super().__init__();self.setWindowTitle('SongLab');self.resize(1280,900);self.setMinimumSize(1040,720)
        self.project=None;self.document=None;self.projects=[];self.busy=False;self.ready=False;self.original=False;self.solo=set();self.job=None;self.seeking=False;self.selected='all'
        self.player=Player();self.bridge=Bridge(self);self.bridge.ready.connect(self.on_ready);self.bridge.progress.connect(self.progress);self.bridge.failed.connect(self.worker_failed)
        self.settings_timer=QTimer(self);self.settings_timer.setSingleShot(True);self.settings_timer.timeout.connect(self.persist_settings);self.score_revision=0
        self.build_ui();self.build_menu();self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(33)
        if preview:self.ready=True;self.use_project(preview['project'],load_document=False);self.use_document(preview)
        elif start_worker:
            try:self.bridge.start()
            except Exception as exc:self.fail(str(exc))
    def build_ui(self):
        root=QWidget();layout=QHBoxLayout(root);layout.setContentsMargins(0,0,0,0);split=QSplitter();layout.addWidget(split);self.setCentralWidget(root)
        side=QWidget();sl=QVBoxLayout(side);sl.setContentsMargins(18,20,18,16)
        logo=QLabel('♬  SongLab');logo.setObjectName('logo');sl.addWidget(logo)
        self.add=button('+ Добавить песню',self.import_dialog);sl.addWidget(self.add);sl.addWidget(QLabel('БИБЛИОТЕКА'))
        self.library=QListWidget();self.library.currentRowChanged.connect(self.select_row);sl.addWidget(self.library)
        sl.addWidget(button('Папка проектов',self.open_data));sl.addWidget(QLabel('Локально · без API и подписки'));split.addWidget(side);side.setMinimumWidth(210)
        main=QWidget();ml=QVBoxLayout(main);ml.setContentsMargins(16,16,16,12);ml.setSpacing(12);split.addWidget(main);split.setSizes([230,1050]);split.setStretchFactor(1,1)
        self.title=QLabel('Твоя песня. Твой микс.');self.title.setObjectName('title');self.metadata=button('Добавьте аудиофайл или YouTube',self.edit_metadata)
        heading=QVBoxLayout();heading.addWidget(self.title);heading.addWidget(self.metadata)
        head=QHBoxLayout();head.addLayout(heading,1);self.export_button=button('Экспорт минуса…',self.export_mix_dialog);head.addWidget(self.export_button);ml.addLayout(head)
        self.tabs=QTabWidget();ml.addWidget(self.tabs,1)
        mixer=QWidget();mix=QVBoxLayout(mixer)
        mix.addLayout(row(button('Без гитары',lambda:self.preset('guitar')),button('Без вокала',lambda:self.preset('vocals')),button('Сбросить',lambda:self.preset(None)),None))
        self.full=QCheckBox('Полный микс');self.full.toggled.connect(self.set_original);mix.addWidget(self.full)
        self.tracks_host=QWidget();self.tracks=QVBoxLayout(self.tracks_host);self.tracks.setContentsMargins(0,0,0,0)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(self.tracks_host);mix.addWidget(scroll,1)
        self.separate=button('Разделить на партии',lambda:self.task('separate',dict(project_id=self.project['id'])) if self.project else None);mix.addWidget(self.separate)
        tip=QLabel('Demucs выделяет шесть аудиогрупп. Несколько гитар остаются общей дорожкой.');tip.setWordWrap(True);mix.addWidget(tip);self.tabs.addTab(mixer,'Микшер')
        score=QWidget();sc=QVBoxLayout(score);sc.setContentsMargins(0,8,0,0)
        self.part=QComboBox();self.part.addItem('Все партии','all');self.part.currentIndexChanged.connect(self.part_changed)
        self.mode=QComboBox();self.mode.addItem('Табы','tabs');self.mode.addItem('Ноты + табы','both');self.mode.addItem('Ноты','notes');self.mode.currentIndexChanged.connect(self.score_options)
        score_export=QPushButton('Экспорт ▾');menu=QMenu(score_export)
        for label,fmt in [('MusicXML','musicxml'),('MIDI','mid'),('JSON','json'),('PDF…','pdf'),('Печать…','print')]:
            menu.addAction(label,lambda fmt=fmt:self.export_score(fmt))
        score_export.setMenu(menu)
        sc.addLayout(row(self.part,self.mode,None,button('Без гитары',lambda:self.preset('guitar')),button('Импорт MusicXML…',self.choose_score),score_export))
        self.summary=QLabel('Ноты и приёмы берутся из MusicXML / MXL');self.sync_button=button('Синхронизация…',self.sync_dialog)
        self.follow=QCheckBox('Следить');self.follow.setChecked(True);self.follow.toggled.connect(self.follow_changed)
        self.zoom=slider(85,140,100);self.zoom.setFixedWidth(90);self.zoom.valueChanged.connect(self.score_options)
        self.bar=spin(1,1,1)
        sc.addLayout(row(self.summary,self.sync_button,self.follow,None,'Масштаб',self.zoom,'Такт',self.bar,button('→',self.jump)))
        self.tuning_note=QLabel('');self.tuning_note.setWordWrap(True);sc.addWidget(self.tuning_note)
        self.score=ScoreScroll();self.score.hide();self.score.canvas.seek.connect(self.seek);self.score.manual.connect(lambda:self.follow.setChecked(False));sc.addWidget(self.score,1)
        self.empty=QLabel('Добавьте аудиозапись, затем импортируйте MusicXML / MXL.\nАвторские партии, ритм, лады и приёмы сохраняются.');self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter);sc.addWidget(self.empty)
        sc.addWidget(QLabel('Пробел — играть · F6 / F7 — темп ±5% · Shift+F6 / F7 — ±1%'));self.tabs.addTab(score,'Ноты и табы')
        transport=QGroupBox();tl=QVBoxLayout(transport);ml.addWidget(transport)
        self.play=button('▶',self.toggle_play);self.play.setObjectName('play');self.at=QLabel('0:00');self.at.setMinimumWidth(42)
        self.position=slider(0,1,0);self.position.sliderPressed.connect(self.seek_start);self.position.sliderReleased.connect(self.seek_end)
        self.end=QLabel('0:00');self.volume=slider(0,100,75);self.volume.setFixedWidth(95);self.volume.valueChanged.connect(self.master_changed)
        tl.addLayout(row(button('⏮',lambda:self.seek(0)),self.play,self.at,self.position,self.end,'Громкость',self.volume))
        self.repeat=QCheckBox('Повтор A–B');self.repeat.toggled.connect(self.set_loop)
        self.a=button('A · 0:00',lambda:self.mark('a'));self.b=button('B · 0:00',lambda:self.mark('b'))
        self.count=QComboBox();self.count.addItems(['Без отсчёта','Отсчёт: 1 такт','Отсчёт: 2 такта']);self.count.setCurrentIndex(1);self.count.currentIndexChanged.connect(self.count_changed)
        tl.addLayout(row(self.repeat,self.a,self.b,button('Уточнить…',self.loop_dialog),None,self.count))
        self.speed=slider(25,200,100);self.speed.setMinimumWidth(100);self.speed.setMaximumWidth(250);self.speed.valueChanged.connect(self.set_speed)
        self.speed_value=spin(25,200,100);self.speed_value.setSuffix('%');self.speed_value.valueChanged.connect(self.set_speed)
        self.pitch=spin(-12,12,0);self.pitch.setSuffix(' пт');self.pitch.valueChanged.connect(self.set_pitch)
        tl.addLayout(row('Темп',button('−5',lambda:self.change_speed(-5)),self.speed,button('+5',lambda:self.change_speed(5)),self.speed_value,
            button('50%',lambda:self.set_speed(50)),button('75%',lambda:self.set_speed(75)),button('100%',lambda:self.set_speed(100)),None,'Тон',self.pitch))
        self.progressbar=QProgressBar();self.progressbar.setMaximum(100);self.progressbar.setMaximumWidth(130)
        self.message=QLabel('Подготовка локального обработчика…');self.cancel=button('Отмена',self.cancel_job)
        ml.addLayout(row(self.message,None,self.progressbar,self.cancel));self.progressbar.hide();self.cancel.hide();self.update_enabled()
        self.setAcceptDrops(True)
    def build_menu(self):
        file=self.menuBar().addMenu('Файл')
        def action(menu,name,call,shortcut=None):
            a=QAction(name,self);a.triggered.connect(lambda checked=False:call())
            if shortcut:a.setShortcut(QKeySequence(shortcut))
            menu.addAction(a);return a
        action(file,'Добавить песню…',self.import_dialog,'Ctrl+O');action(file,'Импорт MusicXML…',self.choose_score,'Ctrl+Shift+O')
        action(file,'Попробовать демо',lambda:self.task('demo',{}));action(file,'Экспорт минуса…',self.export_mix_dialog)
        action(file,'Печать нот…',lambda:self.export_score('print'),'Ctrl+P');file.addSeparator();action(file,'Папка проектов',self.open_data)
        action(file,'Удалить проект…',self.delete_project);action(file,'Выход',self.close,'Alt+F4')
        playback=self.menuBar().addMenu('Воспроизведение');action(playback,'Играть / пауза',self.toggle_play,'Space')
        for label,delta,key in [('Медленнее на 5%',-5,'F6'),('Быстрее на 5%',5,'F7'),('Медленнее на 1%',-1,'Shift+F6'),('Быстрее на 1%',1,'Shift+F7')]:action(playback,label,lambda checked=False,d=delta:self.change_speed(d),key)
        action(playback,'Исходный темп',lambda:self.set_speed(100),'Ctrl+0')
        for key,d in [('[',-5),(']',5)]:QShortcut(QKeySequence(key),self,activated=lambda d=d:self.change_speed(d))
        help=self.menuBar().addMenu('Справка');action(help,'О SongLab',lambda:QMessageBox.about(self,'SongLab',f'SongLab {__version__} · Windows x64\n\nЛокальное разделение: Demucs htdemucs_6s.\nНоты и табы: MusicXML / MXL.\nQt Widgets, SoundTouch, PortAudio. PDF и символы: Verovio.\nБез API, подписки и загрузки музыки на сервер.\n\nЛицензии и исходники: github.com/maximprokopchuk/SongLab'))
    def fail(self,message):QMessageBox.warning(self,'SongLab',str(message))
    def worker_failed(self,message):self.busy=False;self.ready=False;self.update_enabled();self.fail(message)
    def on_ready(self):self.ready=True;self.message.setText('Готово');self.update_enabled();self.refresh_projects(True)
    def progress(self,value,message):self.progressbar.setValue(round(value));self.message.setText(message)
    def update_enabled(self):
        enabled=self.ready and not self.busy
        self.add.setEnabled(enabled);self.library.setEnabled(enabled);self.export_button.setEnabled(enabled and self.project is not None)
        self.play.setEnabled(enabled and self.project is not None);self.sync_button.setEnabled(enabled and self.document is not None)
        self.tracks_host.setEnabled(enabled and not self.original);self.separate.setEnabled(enabled and self.project is not None)
        for w in [self.speed,self.speed_value,self.pitch,self.count,self.repeat,self.a,self.b,self.position,self.full]:w.setEnabled(enabled and self.project is not None)
        self.progressbar.setVisible(self.busy);self.cancel.setVisible(self.busy)
    def task(self,command,payload,callback=None,failure=None):
        if self.busy or not self.ready:return
        self.persist_settings();self.pause();self.busy=True;self.message.setText('Обработка…');self.progressbar.setValue(0);self.update_enabled()
        def done(result,error):
            self.busy=False;self.update_enabled()
            if error:
                self.message.setText('Не удалось завершить обработку');(failure or self.fail)(error)
            else:
                (callback or self.use_project)(result);self.message.setText('Готово');self.refresh_projects()
        self.job=self.bridge.request(command,payload,done)
    def cancel_job(self):
        if self.job:
            try:self.bridge.cancel(self.job);self.message.setText('Остановка после текущего этапа…')
            except Exception as exc:self.fail(exc)
    def refresh_projects(self,select_first=False):
        def loaded(projects,error):
            if error:self.fail(error);return
            self.projects=projects
            with QSignalBlocker(self.library):
                self.library.clear()
                for p in projects:self.library.addItem(p['title']+'\n'+clock(p['duration']))
                if self.project:
                    index=next((i for i,p in enumerate(projects) if p['id']==self.project['id']),-1);self.library.setCurrentRow(index)
            if select_first and not self.project and projects:self.select_row(0)
        self.bridge.request('projects',{},loaded)
    def select_row(self,index):
        if self.busy or not 0<=index<len(self.projects):return
        self.persist_settings();self.pause();pid=self.projects[index]['id']
        self.bridge.request('project',dict(project_id=pid),lambda p,e:self.fail(e) if e else self.use_project(p))
    def use_project(self,project,load_document=True):
        self.pause();changed=not self.project or self.project['id']!=project['id'];self.project=project
        if changed:self.player.position=0;self.document=None;self.original=False;self.solo.clear();self.selected='all'
        s=project['settings'];self.title.setText(project['title']);self.end.setText(clock(project['duration']))
        self.position.setMaximum(max(1,round(project['duration']*1000)))
        for widget,value in [(self.speed,round(s['tempo']*100)),(self.speed_value,round(s['tempo']*100)),(self.pitch,s['semitones']), (self.count,s.get('count_in',1))]:
            if isinstance(widget,QComboBox):
                with QSignalBlocker(widget):widget.setCurrentIndex(value)
            else:blocked_set(widget,value)
        with QSignalBlocker(self.full):self.full.setChecked(self.original)
        with QSignalBlocker(self.repeat):self.repeat.setChecked(s['loop'])
        self.loop_labels();self.build_tracks();self.update_metadata();self.update_enabled()
        if load_document:self.load_score()
    def update_metadata(self):
        if not self.project:return
        p=self.project;a=p['analysis'];root=a.get('root');key=_key(root,p['settings']['semitones'],a.get('mode')) if root is not None else a.get('key','Тональность —')
        self.metadata.setText(f"{key} · {(a.get('bpm') or 120)*p['settings']['tempo']:.1f} BPM · {clock(p['duration'])}"+(' · ≈ авто' if a.get('estimated') else ''))
    def build_tracks(self):
        while self.tracks.count():
            item=self.tracks.takeAt(0)
            if item.widget():item.widget().deleteLater()
        if not self.project:return
        p=self.project;s=p['settings'];ids=[t['id'] for t in p['stems']] or ['original']
        for stem in ids:
            host=QGroupBox(NAMES[stem]);host.setStyleSheet('QGroupBox{border:1px solid '+COLORS.get(stem,'#889388')+';border-radius:8px;margin-top:8px;padding:14px 8px 8px;}');layout=QHBoxLayout(host)
            muted=QPushButton('M');muted.setCheckable(True);muted.setChecked(stem in s['muted']);muted.clicked.connect(lambda checked=False,id=stem:self.mute(id))
            solo=QPushButton('S');solo.setCheckable(True);solo.setChecked(stem in self.solo);solo.clicked.connect(lambda checked=False,id=stem:self.solo_stem(id))
            gain=slider(0,150,round(s['gains'].get(stem,1)*100));level=QLabel(f'{gain.value()}%');level.setMinimumWidth(48)
            gain.valueChanged.connect(lambda value,id=stem,label=level:self.gain(id,value,label))
            layout.addWidget(muted);layout.addWidget(solo);layout.addWidget(gain,1);layout.addWidget(level);layout.addWidget(button('WAV…',lambda checked=False,id=stem:self.save_file(Path(p['directory'])/f'{id}.wav')))
            self.tracks.addWidget(host)
        self.tracks.addStretch()
    def persist_settings(self):
        active=self.settings_timer.isActive();self.settings_timer.stop()
        if not self.project or not self.ready or not active and not getattr(self,'settings_dirty',False):return
        self.settings_dirty=False;p=copy.deepcopy(self.project);pid=p['id'];pitch=p['settings']['semitones']
        def saved(value,error):
            if error:self.fail(error)
            elif self.project and self.project['id']==pid and self.project['settings']['semitones']==pitch:self.load_score()
        self.bridge.request('settings',dict(project_id=pid,changes=p['settings']),saved)
    def changed(self):
        if not self.project:return
        self.settings_dirty=True;self.settings_timer.start(180);self.update_metadata()
        self.player.configure(self.project['settings']['tempo'],self.project['settings']['semitones']);self.player.update_mix(self.project['settings'],self.solo)
        self.score.canvas.loop=(self.project['settings']['loop_a'],self.project['settings']['loop_b']) if self.project['settings']['loop'] else None;self.score.canvas.update()
    def set_speed(self,value):
        if not self.project:return
        value=max(25,min(200,int(value)));self.project['settings']['tempo']=value/100;blocked_set(self.speed,value);blocked_set(self.speed_value,value);self.changed()
    def change_speed(self,delta):self.set_speed(self.speed.value()+delta)
    def set_pitch(self,value):
        if self.project:self.project['settings']['semitones']=int(value);self.changed()
    def count_changed(self,value):
        if self.project:self.project['settings']['count_in']=value;self.changed()
    def gain(self,stem,value,label):
        label.setText(f'{value}%');self.project['settings']['gains'][stem]=value/100;self.changed()
    def mute(self,stem):
        if not self.project:return
        muted=self.project['settings']['muted']
        if stem in muted:muted.remove(stem)
        else:muted.append(stem)
        self.changed();self.build_tracks()
    def solo_stem(self,stem):
        if stem in self.solo:self.solo.remove(stem)
        else:self.solo.add(stem)
        self.player.update_mix(self.project['settings'],self.solo);self.build_tracks()
    def preset(self,stem):
        if not self.project:return
        if stem and not self.project['stems']:self.fail('Сначала разделите аудио на партии');return
        self.project['settings']['muted']=[stem] if stem else []
        if stem is None:self.project['settings']['gains']={}
        self.solo.clear();self.set_original(False);self.changed();self.build_tracks()
    def set_original(self,value):
        resume=self.player.playing;self.pause();self.original=bool(value)
        with QSignalBlocker(self.full):self.full.setChecked(self.original)
        self.update_enabled()
        if resume:self.toggle_play(False)
    def meter(self):
        bars=(self.document or {}).get('bars',[]);b=next((b for b in reversed(bars) if b['audio_start']<=self.player.position),bars[0] if bars else None)
        return (b['bpm'],b['beats'],b['beat_type'],(b['audio_end']-b['audio_start'])/max(.001,b['end']-b['start'])) if b else None
    def toggle_play(self,count_in=True):
        if self.busy or not self.project:return
        if self.player.playing:self.pause();return
        try:self.player.play(self.project,self.original,self.solo,bool(count_in),self.meter());self.play.setText('Ⅱ')
        except Exception as exc:self.fail('Не удалось включить аудио: '+str(exc))
    def pause(self):
        self.player.pause()
        if hasattr(self,'play'):self.play.setText('▶')
    def seek(self,position):
        if not self.project:return
        resume=self.player.playing;self.player.seek(max(0,min(self.project['duration'],position)))
        if resume:self.toggle_play(False)
        self.tick()
    def seek_start(self):self.seeking=True;self.resume_seek=self.player.playing;self.pause()
    def seek_end(self):
        self.player.seek(self.position.value()/1000);self.seeking=False
        if getattr(self,'resume_seek',False):self.toggle_play(False)
        self.tick()
    def master_changed(self,value):
        self.player.master=value/100
        if self.project:self.player.update_mix(self.project['settings'],self.solo)
    def tick(self):
        if self.player.error:
            error=self.player.error;self.player.error=None;self.pause();self.fail(error)
        if self.player.playing and (self.player.terminal or self.player.position>=(self.project['duration']-.005) and not self.project['settings']['loop']):self.pause()
        if not self.seeking:
            blocked_set(self.position,round(self.player.position*1000));self.at.setText(clock(self.player.position))
        self.play.setText(str(self.player.countdown) if self.player.countdown else 'Ⅱ' if self.player.playing else '▶')
        self.score.set_position(self.player.position)
    def loop_labels(self):
        if self.project:self.a.setText('A · '+clock(self.project['settings']['loop_a']));self.b.setText('B · '+clock(self.project['settings']['loop_b'] or self.project['duration']))
    def mark(self,which):
        if not self.project:return
        s=self.project['settings'];position=self.player.position
        if which=='a':
            if position>=self.project['duration']-.1:self.fail('Начало A должно быть раньше конца песни');return
            s['loop_a']=position
            if s['loop_b']<=position+.1:s['loop_b']=self.project['duration']
        elif position>s['loop_a']+.1:s['loop_b']=position
        else:self.fail('Конец B должен быть позже начала A');return
        self.loop_labels();self.changed();self.restart_loop()
    def restart_loop(self):
        if self.player.playing:self.pause();self.toggle_play(False)
    def set_loop(self,value):
        if not self.project:return
        s=self.project['settings']
        if s['loop_b']<=s['loop_a']+.1:s['loop_b']=self.project['duration']
        s['loop']=bool(value);self.changed();self.restart_loop()
    def loop_dialog(self):
        if not self.project:return
        dialog=QDialog(self);dialog.setWindowTitle('Повтор A–B');layout=QFormLayout(dialog);s=self.project['settings']
        a=spin(0,self.project['duration'],s['loop_a'],3);b=spin(0,self.project['duration'],s['loop_b'] or self.project['duration'],3)
        layout.addRow('Начало A, с',a);layout.addRow('Конец B, с',b)
        def accept():
            if b.value()<=a.value()+.1:self.fail('Фрагмент должен быть длиннее 0,1 секунды');return
            s['loop_a']=a.value();s['loop_b']=b.value();self.repeat.setChecked(True);self.set_loop(True);self.loop_labels();dialog.accept()
        layout.addRow(button('Повторять',accept));dialog.exec()
    def load_score(self):
        if not self.project:return
        if not self.project.get('score_import'):
            self.document=None;self.score.hide();self.empty.show();self.update_enabled();return
        self.score_revision+=1;revision=self.score_revision;pid=self.project['id']
        def loaded(document,error):
            if self.project and self.project['id']==pid and self.score_revision==revision:
                if error:self.fail(error)
                else:self.use_document(document)
        self.bridge.request('practice_document',dict(project_id=pid),loaded)
    def use_document(self,document):
        if self.project:document['project']['settings']=copy.deepcopy(self.project['settings'])
        self.document=document
        if not self.project:self.project=document['project']
        else:self.project['score_import']=document['project'].get('score_import')
        self.summary.setText(f"{len(document['parts'])} партий · {len(document['bars'])} тактов")
        self.bar.setMaximum(max(1,len(document['bars'])))
        with QSignalBlocker(self.part):
            self.part.clear();self.part.addItem('Все партии','all')
            for p in document['parts']:self.part.addItem(p['name'],p['stem'])
            index=self.part.findData(self.selected);self.part.setCurrentIndex(max(0,index))
        self.score.document=document;self.score.show();self.empty.hide();self.score_options();self.update_enabled()
        self.tuning_note.setText(f"Табы сохраняют исходные лады. Строй сдвинут на {self.pitch.value():+d} полутонов — он подписан у струн." if self.pitch.value() else '')
    def part_changed(self):self.selected=self.part.currentData() or 'all';self.score_options()
    def score_options(self):
        self.score.selected=self.part.currentData() or 'all';self.score.mode=self.mode.currentData();self.score.zoom=self.zoom.value()/100;self.score.rebuild()
    def follow_changed(self,value):self.score.follow=value;self.score.last_row=None;self.score.set_position(self.player.position)
    def jump(self):
        if self.document:
            self.follow.setChecked(True);self.seek(self.document['bars'][self.bar.value()-1]['audio_start']);self.score.last_row=None;self.score.set_position(self.player.position)
    def sync_dialog(self):
        if self.document and not self.busy:SyncDialog(self).exec()
    def choose_score(self):
        if self.busy:return
        if not self.project:self.fail('Сначала добавьте аудиозапись');return
        path,_=QFileDialog.getOpenFileName(self,'Импорт MusicXML',filter='Партитура (*.musicxml *.mxl *.xml)')
        if path:self.import_score(path)
    def import_score(self,path):
        if not self.project:self.fail('Сначала добавьте аудиозапись');return
        def imported(document):self.use_document(document);self.tabs.setCurrentIndex(1)
        self.task('import_score',dict(project_id=self.project['id'],path=str(path)),imported)
    def import_dialog(self):
        if self.busy or not self.ready:return
        dialog=QDialog(self);dialog.setWindowTitle('Добавить песню');layout=QVBoxLayout(dialog);dialog.resize(560,230)
        separate=QCheckBox('Сразу разделить на партии');separate.setChecked(True)
        def choose():
            path,_=QFileDialog.getOpenFileName(dialog,'Выбрать аудиофайл',filter='Аудио (*.mp3 *.wav *.flac *.m4a *.aac *.ogg *.aif *.aiff);;Все файлы (*)')
            if path:dialog.accept();self.task('import',dict(path=path,separate=separate.isChecked()))
        layout.addWidget(QLabel('MP3, WAV, FLAC, M4A · до 500 МБ / 30 минут'));layout.addWidget(button('Выбрать аудиофайл…',choose))
        url=QLineEdit();url.setPlaceholderText('https://www.youtube.com/watch?v=…')
        def youtube():
            if url.text().strip():dialog.accept();self.task('youtube',dict(url=url.text().strip(),separate=separate.isChecked()))
        layout.addLayout(row(url,button('Добавить YouTube',youtube)));layout.addWidget(separate);layout.addWidget(QLabel('MusicXML добавляется к аудиопроекту на вкладке «Ноты и табы».'));layout.addWidget(button('Закрыть',dialog.reject));dialog.exec()
    def edit_metadata(self):
        if not self.project:return
        p=self.project;a=p['analysis'];dialog=QDialog(self);dialog.setWindowTitle('Песня и исходный темп');layout=QFormLayout(dialog)
        title=QLineEdit(p['title']);bpm=spin(20,400,a.get('bpm') or 120,1);root=QComboBox();root.addItems(['C','C♯','D','E♭','E','F','F♯','G','A♭','A','B♭','B']);root.setCurrentIndex(a.get('root') or 0)
        mode=QComboBox();mode.addItems(['Минор','Мажор']);mode.setCurrentIndex(0 if a.get('mode')=='minor' else 1)
        for label,w in [('Название',title),('Исходный BPM',bpm),('Тоника',root),('Лад',mode)]:layout.addRow(label,w)
        def save():
            if not title.text().strip():return
            changes=dict(title=title.text().strip(),bpm=bpm.value(),root=root.currentIndex(),mode='minor' if mode.currentIndex()==0 else 'major')
            self.bridge.request('settings',dict(project_id=p['id'],changes=changes),lambda v,e:self.fail(e) if e else self.use_project(v));dialog.accept()
        layout.addRow(button('Сохранить',save));dialog.exec()
    def export_mix_dialog(self):
        if not self.project or self.busy:return
        dialog=QDialog(self);dialog.setWindowTitle('Сохранить минус');layout=QVBoxLayout(dialog);layout.addWidget(QLabel('Экспорт учитывает текущие партии, громкость, высоту и темп.'))
        fmt=QComboBox();fmt.addItems(['WAV · 24 бит / 44,1 кГц','MP3 · 320 кбит/с']);only=QCheckBox('Только фрагмент A–B');layout.addWidget(fmt);layout.addWidget(only)
        def export():
            p=self.project;s=p['settings'];muted=set(s['muted'])
            if self.solo:muted.update(t['id'] for t in p['stems'] if t['id'] not in self.solo)
            dialog.accept();self.task('export',dict(project_id=p['id'],format='wav' if fmt.currentIndex()==0 else 'mp3',gains=s['gains'],muted=list(muted),original=self.original,tempo=s['tempo'],semitones=s['semitones'],start=s['loop_a'] if only.isChecked() else 0,end=(s['loop_b'] or p['duration']) if only.isChecked() else 0),lambda r:self.save_file(Path(r['path'])))
        layout.addLayout(row(button('Отмена',dialog.reject),None,button('Сохранить…',export)));dialog.exec()
    def export_score(self,fmt):
        if not self.document or self.busy:return
        if fmt in ('pdf','print'):
            self.task('score_document',dict(project_id=self.project['id'],stem=self.part.currentData() or 'all'),lambda r:self.print_score(r['engraving'],fmt));return
        self.task('export_notation',dict(project_id=self.project['id'],stem=self.part.currentData() or 'all',format=fmt),lambda r:self.save_file(Path(r['path'])))
    def print_score(self,engraving,fmt):
        from PySide6.QtPrintSupport import QPrinter,QPrintDialog
        if fmt=='print':
            device=QPrinter(QPrinter.PrinterMode.HighResolution);dialog=QPrintDialog(device,self)
            if dialog.exec()!=QDialog.DialogCode.Accepted:return
            destination=None
        else:
            destination,_=QFileDialog.getSaveFileName(self,'Сохранить PDF',self.project['title']+'.pdf','PDF (*.pdf)')
            if not destination:return
            device=QPdfWriter(destination);device.setPageSize(QPageSize(QPageSize.PageSizeId.A4));device.setResolution(150)
        painter=QPainter(device)
        if not painter.isActive():self.fail('Не удалось открыть устройство печати');return
        try:
            for i,page in enumerate(engraving['pages']):
                if i:device.newPage()
                image=QImage(page['path']);area=painter.viewport();scale=min(area.width()/image.width(),area.height()/image.height());w=image.width()*scale;h=image.height()*scale
                painter.drawImage(QRectF((area.width()-w)/2,0,w,h),image)
        finally:painter.end()
    def save_file(self,source):
        destination,_=QFileDialog.getSaveFileName(self,'Сохранить файл',source.name,f'{source.suffix.upper()[1:]} (*{source.suffix})')
        if not destination or Path(destination).resolve()==source.resolve():return
        temporary=None
        try:
            with tempfile.NamedTemporaryFile(dir=Path(destination).parent,prefix='.SongLab-',delete=False) as file:temporary=Path(file.name)
            shutil.copyfile(source,temporary);os.replace(temporary,destination)
        except Exception as exc:self.fail('Не удалось сохранить файл: '+str(exc))
        finally:
            if temporary:temporary.unlink(missing_ok=True)
    def delete_project(self):
        if not self.project or self.busy:return
        if QMessageBox.question(self,'Удалить проект?','Копия аудио, стемы и импортированная партитура этого проекта будут удалены. Исходные файлы останутся на месте.')!=QMessageBox.StandardButton.Yes:return
        def deleted(_):self.pause();self.project=None;self.document=None;self.player.position=0;self.score.hide();self.empty.show();self.title.setText('Добавьте песню');self.update_enabled()
        self.task('delete',dict(project_id=self.project['id']),deleted)
    def open_data(self):QDesktopServices.openUrl(QUrl.fromLocalFile(str(storage.ROOT)))
    def dragEnterEvent(self,event):
        if not self.busy and event.mimeData().hasUrls():event.acceptProposedAction()
    def dropEvent(self,event):
        if not event.mimeData().hasUrls() or self.busy:return
        path=event.mimeData().urls()[0].toLocalFile()
        if Path(path).suffix.lower() in ('.xml','.mxl','.musicxml'):self.import_score(path)
        else:self.task('import',dict(path=path,separate=True))
    def closeEvent(self,event):
        self.persist_settings();self.pause();self.timer.stop();self.bridge.stop();event.accept()


def _key(root,shift,mode):return note_name((root+shift)%12+60)[:-1]+(' minor' if mode=='minor' else ' major')

def configure_application(app):
    app.setStyle("Fusion")
    app.setApplicationName('SongLab');app.setOrganizationName('SongLab')
    palette=QPalette()
    for role,color in [(QPalette.ColorRole.Window,'#202321'),(QPalette.ColorRole.WindowText,'#e8ece8'),(QPalette.ColorRole.Base,'#191d1b'),(QPalette.ColorRole.AlternateBase,'#252b27'),(QPalette.ColorRole.Text,'#e8ece8'),(QPalette.ColorRole.Button,'#303732'),(QPalette.ColorRole.ButtonText,'#e8ece8'),(QPalette.ColorRole.Highlight,'#805b38'),(QPalette.ColorRole.HighlightedText,'#ffffff'),(QPalette.ColorRole.ToolTipBase,'#e8ece8'),(QPalette.ColorRole.ToolTipText,'#202321')]:palette.setColor(role,QColor(color))
    app.setPalette(palette);app.setStyleSheet('QWidget{font-family:"Segoe UI";font-size:10pt} QPushButton{padding:6px 10px} QPushButton#play{background:#edb580;color:#171c18;font-size:16pt;font-weight:bold;min-width:50px;border-radius:12px} QLabel#title{font-size:20pt;font-weight:600} QLabel#logo{font-size:24pt;font-weight:700;margin-bottom:20px} QTabWidget::pane{border:0} QProgressBar{max-height:14px}')
    root=Path(__file__).resolve().parents[3];icon=root/'SongLab.ico'
    if icon.exists():app.setWindowIcon(QIcon(str(icon)))


def main():
    app=QApplication(sys.argv);configure_application(app)
    window=Window();window.show();return app.exec()

if __name__=='__main__':raise SystemExit(main())
