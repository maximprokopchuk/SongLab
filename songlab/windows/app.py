"""SongLab Windows desktop. Qt Widgets and local PCM; no browser or web view."""
import argparse
import copy
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QEvent,QUrl,QSignalBlocker,QRectF,QSize
from PySide6.QtGui import QAction,QKeySequence,QShortcut,QDesktopServices,QPainter,QImage,QPageSize,QPdfWriter,QColor,QPalette,QIcon
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QListWidget,
    QSplitter,QTabWidget,QSlider,QComboBox,QSpinBox,QDoubleSpinBox,QCheckBox,QFileDialog,QInputDialog,QMessageBox,
    QDialog,QDialogButtonBox,QLineEdit,QFormLayout,QProgressBar,QScrollArea,QTableWidget,QTableWidgetItem,QMenu,QGroupBox,QDockWidget,QToolButton,QSizePolicy,QStyle,QWidgetAction)
from .. import storage,__version__
from .bridge import Bridge
from .controller import AudioController
from .controls import Timeline,ElideLabel,symbol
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
    widget=QPushButton(title);widget.setAccessibleName(title);widget.setToolTip(title);widget.clicked.connect(lambda checked=False:callback());return widget

def spin(minimum,maximum,value=0,decimals=None):
    w=QSpinBox() if decimals is None else QDoubleSpinBox();w.setRange(minimum,maximum);w.setValue(value)
    w.setKeyboardTracking(False)
    if decimals is not None:w.setDecimals(decimals)
    return w

def slider(minimum,maximum,value=0):
    w=QSlider(Qt.Orientation.Horizontal);w.setRange(minimum,maximum);w.setValue(value);return w

def blocked_set(widget,value):
    with QSignalBlocker(widget):widget.setValue(value)


class SyncPanel(QWidget):
    def __init__(self,window):
        super().__init__(window);self.window=window;self.setWindowTitle('Синхронизация')
        self.anchors=copy.deepcopy(window.document['sync']['anchors']);self.initial=window.document['sync']['method']!='manual'
        self.bars=window.document['bars'];layout=QVBoxLayout(self)
        help=QLabel('Выберите ноту на партитуре, найдите её момент в записи и свяжите их. Две точки задают смещение и темп.');help.setWordWrap(True);layout.addWidget(help)
        self.time=spin(0,window.project['duration'],window.player.position,3);self.time.setSuffix(' с')
        self.time.setAccessibleName('Время точки синхронизации, секунды')
        self.time.editingFinished.connect(lambda:window.seek(self.time.value()))
        layout.addLayout(row('Время записи',self.time))
        self.pick=QCheckBox('Выбирать ноту на партитуре');self.pick.setChecked(True);layout.addWidget(self.pick)
        self.bar=spin(1,len(self.bars),1);self.beat=spin(1,32,1,3)
        self.bar.valueChanged.connect(self.meter);self.meter()
        self.bar.setAccessibleName('Такт точки синхронизации');self.beat.setAccessibleName('Доля точки синхронизации')
        layout.addLayout(row('Такт',self.bar,'Доля',self.beat))
        layout.addWidget(button('Связать с записью',self.add))
        hint=QLabel('Кнопка Play и шкала внизу управляют записью. Фиолетовые точки на шкале можно перетаскивать.');hint.setWordWrap(True);layout.addWidget(hint)
        self.table=QTableWidget(0,3);self.table.setHorizontalHeaderLabels(['Такт · доля','Секунды','']);self.table.horizontalHeader().setStretchLastSection(True);self.table.setColumnWidth(0,112);self.table.setColumnWidth(1,92);self.table.setMinimumHeight(90)
        layout.addWidget(self.table);self.status=QLabel('');self.status.setWordWrap(True);layout.addWidget(self.status)
        layout.addLayout(row(button('−50 мс',lambda:self.shift(-.05)),button('+50 мс',lambda:self.shift(.05)),None,button('Авто',self.reset)))
        self.apply=button('Применить',self.save);layout.addWidget(self.apply)
        self.refresh();self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(100)
    def meter(self):
        b=self.bars[self.bar.value()-1];self.beat.setMaximum(max(1,1+b['length']*b['beat_type']/4-.001))
    def tick(self):
        if not self.isVisible():return
        if not self.time.hasFocus():blocked_set(self.time,self.window.player.position)

    def read(self):
        for i,a in enumerate(self.anchors):a['audio']=self.table.cellWidget(i,1).value()
    def refresh(self):
        self.table.setRowCount(len(self.anchors))
        if hasattr(self.window,'position'):self.window.position.set_markers([round(a['audio']*1000) for a in self.anchors])
        for i,a in enumerate(self.anchors):
            b=next((b for b in reversed(self.bars) if b['start']<=a['score']+.001),self.bars[0])
            off=interpolate(a['score'],b['points'],'score','offset') if b.get('points') else (a['score']-b['start'])*b['length']/(b['end']-b['start'])
            item=QTableWidgetItem(f"{b['index']+1} · {1+off*b['beat_type']/4:.2f}");item.setFlags(item.flags()&~Qt.ItemFlag.ItemIsEditable);self.table.setItem(i,0,item)
            time=spin(-7200,7200,a['audio'],3);self.table.setCellWidget(i,1,time);time.setAccessibleName(f'Время точки {i+1}');time.valueChanged.connect(self.markers)
            self.table.setCellWidget(i,2,button('×',lambda checked=False,index=i:self.remove(index)))
    def markers(self):
        self.read();self.window.position.set_markers([round(a['audio']*1000) for a in self.anchors])
    def move_marker(self,index,value):
        if 0<=index<len(self.anchors):self.anchors[index]['audio']=value/1000;self.refresh()
    def select_score(self,time):
        b=next((b for b in reversed(self.bars) if b['audio_start']<=time),self.bars[0])
        off=interpolate(time,b['points'],'audio','offset')
        self.bar.setValue(b['index']+1);self.beat.setValue(1+off*b['beat_type']/4)
        self.window.score.canvas.reference=time;self.window.score.canvas.update()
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
        super().__init__();self.setWindowTitle('SongLab');self.setMinimumSize(420,280)
        available=QApplication.primaryScreen().availableGeometry();self.resize(min(1280,available.width()-24),min(820,available.height()-64))
        self.project=None;self.document=None;self.projects=[];self.busy=False;self.ready=False;self.original=False;self.solo=set();self.job=None;self.seeking=False;self.selected='all'
        self.commands=[];self.dirty_fields=set();self.operation='idle';self.sync_panel=None;self.closing=False
        self.player=AudioController();self.bridge=Bridge(self);self.bridge.ready.connect(self.on_ready);self.bridge.progress.connect(self.progress);self.bridge.failed.connect(self.worker_failed)
        self.settings_timer=QTimer(self);self.settings_timer.setSingleShot(True);self.settings_timer.timeout.connect(self.persist_settings);self.score_revision=0
        self.build_ui();self.build_menu();self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(33)
        if preview:self.message.setText('Учебный проект');self.ready=True;self.use_project(preview['project'],load_document=False);self.use_document(preview)
        elif start_worker:
            try:self.bridge.start()
            except Exception as exc:self.fail(str(exc))
    def can(self,need='project'):
        if need=='play' and self.player.playing:return True
        return self.ready and not self.busy and (need=='ready' or self.project is not None and (need!='score' or self.document is not None))
    def bind(self,widget,need='project'):
        self.commands.append((widget,need));return widget
    def action_button(self,text,callback,need='project',icon=None):
        widget=button(text,lambda:callback() if self.can(need) else None)
        if icon:widget.setIcon(symbol(icon));widget.setIconSize(QSize(18,18))
        return self.bind(widget,need)
    def tool(self,title,icon,callback,need=None):
        widget=QToolButton();widget.setIcon(symbol(icon));widget.setIconSize(QSize(20,20));widget.setFixedSize(32,32)
        widget.setAccessibleName(title);widget.setToolTip(title);widget.clicked.connect(lambda:callback() if need is None or self.can(need) else None)
        if need:self.bind(widget,need)
        return widget
    def dock(self,title,widget,area):
        dock=QDockWidget(title,self);dock.setObjectName(title);dock.setWidget(widget)
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable|QDockWidget.DockWidgetFeature.DockWidgetMovable|QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        self.addDockWidget(area,dock);dock.hide();return dock
    def build_ui(self):
        root=QWidget();ml=QVBoxLayout(root);ml.setContentsMargins(12,8,12,8);ml.setSpacing(8);self.setCentralWidget(root);root.installEventFilter(self)
        self.library_toggle=self.tool('Библиотека','library',lambda:self.show_panel(self.library_dock))
        self.title=ElideLabel('SongLab');self.title.setObjectName('title')
        self.metadata=self.action_button('Тональность · BPM',self.edit_metadata);self.metadata.setObjectName('metadata');self.metadata.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed)
        self.export_button=self.action_button('Экспорт',self.export_mix_dialog);self.export_button.setMaximumWidth(96)
        self.more=self.tool('Действия с песней','more',lambda:None);self.more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        ml.addLayout(row(self.library_toggle,self.title,self.metadata,self.export_button,self.more))
        self.part=self.bind(QComboBox(),'score');self.part.setMinimumWidth(110);self.part.setMaximumWidth(240);self.part.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed)
        self.part.addItem('Все партии','all');self.part.currentIndexChanged.connect(self.part_changed);self.part.setAccessibleName('Нотная партия')
        self.mode=self.bind(QComboBox(),'score');self.mode.addItem('Табы','tabs');self.mode.addItem('Ноты + табы','both');self.mode.addItem('Ноты','notes');self.mode.currentIndexChanged.connect(self.score_options);self.mode.setAccessibleName('Вид партитуры')
        self.follow=self.bind(QToolButton(),'score');self.follow.setIcon(symbol('follow'));self.follow.setCheckable(True);self.follow.setChecked(True);self.follow.setFixedSize(32,32);self.follow.setToolTip('Следить за воспроизведением');self.follow.setAccessibleName('Следить за воспроизведением');self.follow.toggled.connect(self.follow_changed)
        self.zoom=self.bind(slider(85,140,100),'score');self.zoom.setFixedWidth(80);self.zoom.setAccessibleName('Масштаб партитуры');self.zoom.setToolTip('Масштаб нот и табов');self.zoom.valueChanged.connect(self.score_options)
        self.bar=self.bind(spin(1,1,1),'score');self.bar.setAccessibleName('Перейти к такту');self.bar.setToolTip('Номер такта; Enter — перейти');self.bar.lineEdit().returnPressed.connect(self.jump)
        self.jump_button=self.action_button('К такту',self.jump,'score')
        self.mixer_button=self.tool('Микшер','mixer',self.show_mixer,'project')
        self.sync_button=self.tool('Синхронизация нот и записи','sync',self.sync_dialog,'score')
        ml.addLayout(row(self.part,self.mode,self.follow,self.zoom,None,self.bar,self.jump_button,self.mixer_button,self.sync_button))
        self.summary=ElideLabel('');self.summary.hide();self.tuning_note=QLabel('');self.tuning_note.hide()
        self.score=ScoreScroll();self.score.hide();self.score.canvas.seek.connect(self.score_seek);self.score.manual.connect(lambda:self.follow.setChecked(False));self.score.failed.connect(self.fail);ml.addWidget(self.score,1)
        self.empty=QWidget();empty=QVBoxLayout(self.empty);empty.addStretch();welcome=QLabel('Откройте песню. Играйте свою партию.');welcome.setAlignment(Qt.AlignmentFlag.AlignCenter);welcome.setWordWrap(True);welcome.setObjectName('welcome');empty.addWidget(welcome)
        hint=QLabel('Добавьте аудиозапись и импортируйте MusicXML.\nОстальные инструменты станут вашим минусом.');hint.setWordWrap(True);hint.setAlignment(Qt.AlignmentFlag.AlignCenter);empty.addWidget(hint)
        empty.addWidget(self.action_button('Добавить песню',self.import_dialog,'ready'));empty.addStretch();ml.addWidget(self.empty,1)
        transport=QWidget();transport.setObjectName('transport');tl=QVBoxLayout(transport);tl.setContentsMargins(8,6,8,6);tl.setSpacing(4);ml.addWidget(transport)
        self.start_button=self.tool('В начало','start',lambda:self.seek(0),'project')
        self.play=self.tool('Играть / пауза · Пробел','play',self.toggle_play);self.play.setObjectName('play');self.play.setFixedSize(40,34)
        self.at=QLabel('0:00');self.at.setMinimumWidth(35);self.end=QLabel('0:00');self.end.setMinimumWidth(35)
        self.position=self.bind(Timeline());self.position.preview.connect(lambda v:self.at.setText(clock(v/1000)));self.position.committed.connect(lambda v:self.seek(v/1000));self.position.editing.connect(self.timeline_editing);self.position.markerMoved.connect(self.move_sync_marker)
        self.volume=slider(0,100,75);self.volume.setFixedWidth(72);self.volume.setAccessibleName('Общая громкость');self.volume.setToolTip('Общая громкость');self.volume.valueChanged.connect(self.master_changed)
        tl.addLayout(row(self.start_button,self.play,self.at,self.position,self.end,self.volume))
        self.speed=self.bind(slider(25,200,100));self.speed.hide();self.speed.valueChanged.connect(self.set_speed);self.speed.setAccessibleName('Скорость воспроизведения');self.speed.setToolTip('Скорость, 25–200%')
        self.speed_value=self.bind(spin(25,200,100));self.speed_value.setSuffix('%');self.speed_value.setFixedWidth(76);self.speed_value.setAccessibleName('Темп воспроизведения, проценты');self.speed_value.setToolTip('Темп на лету · F6/F7 ±5%, Shift ±1%');self.speed_value.valueChanged.connect(self.set_speed)
        self.slower=self.action_button('−',lambda:self.change_speed(-5));self.slower.setFixedWidth(30);self.slower.setToolTip('Медленнее · F6');self.slower.setAccessibleName('Медленнее на 5 процентов')
        self.faster=self.action_button('+',lambda:self.change_speed(5));self.faster.setFixedWidth(30);self.faster.setToolTip('Быстрее · F7');self.faster.setAccessibleName('Быстрее на 5 процентов')
        self.presets=[]
        for value in (50,75,100):
            b=self.action_button(f'{value}%',lambda v=value:self.set_speed(v));b.setCheckable(True);b.setFixedWidth(48);self.presets.append(b)
        self.pitch=self.bind(spin(-12,12,0));self.pitch.setSuffix(' пт');self.pitch.setFixedWidth(76);self.pitch.setAccessibleName('Транспонирование, полутоны');self.pitch.setToolTip('Высота звука: −12…+12 полутонов');self.pitch.valueChanged.connect(self.set_pitch)
        self.repeat=self.bind(QCheckBox('A–B'));self.repeat.setToolTip('Повторять выбранный фрагмент');self.repeat.setAccessibleName('Повтор A–B');self.repeat.toggled.connect(self.set_loop)
        self.a=self.action_button('A · 0:00',lambda:self.mark('a'));self.b=self.action_button('B · 0:00',lambda:self.mark('b'))
        self.count=self.bind(QComboBox());self.count.addItems(['Без отсчёта','1 такт','2 такта']);self.count.setCurrentIndex(1);self.count.setAccessibleName('Отсчёт перед началом');self.count.setToolTip('Отсчёт перед началом');self.count.currentIndexChanged.connect(self.count_changed)
        self.practice_more=self.tool('Настройки практики','more',lambda:None);self.practice_more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        tl.addLayout(row(self.slower,self.speed_value,self.faster,*self.presets,None,self.pitch,self.repeat,self.a,self.b,self.count,self.practice_more))
        self.progressbar=QProgressBar();self.progressbar.setMaximum(100);self.progressbar.setFixedWidth(100);self.progressbar.setMaximumHeight(8);self.progressbar.setTextVisible(False)
        self.message=ElideLabel('Подготовка локального обработчика…');self.message.setObjectName('status')
        self.cancel=button('Отмена',self.cancel_job);self.cancel.setMaximumHeight(24)
        ml.addLayout(row(self.message,self.progressbar,self.cancel));self.progressbar.hide();self.cancel.hide()
        side=QWidget();sl=QVBoxLayout(side);sl.setContentsMargins(8,8,8,8)
        self.add=self.action_button('Добавить песню',self.import_dialog,'ready','add');sl.addWidget(self.add)
        self.library=self.bind(QListWidget(),'ready');self.library.currentRowChanged.connect(self.select_row);sl.addWidget(self.library);sl.addWidget(button('Папка проектов',self.open_data))
        self.library_dock=self.dock('Библиотека',side,Qt.DockWidgetArea.LeftDockWidgetArea);side.setMinimumWidth(180)
        mixer=QWidget();mix=QVBoxLayout(mixer);mix.setContentsMargins(8,8,8,8);mix.setSpacing(8)
        self.no_guitar=self.action_button('Без гитары',lambda:self.preset('guitar'));self.no_vocals=self.action_button('Без вокала',lambda:self.preset('vocals'));mix.addLayout(row(self.no_guitar,self.no_vocals))
        self.full=self.bind(QCheckBox('Исходная запись'));self.full.setToolTip('Слушать полный исходный микс');self.full.toggled.connect(self.set_original);mix.addWidget(self.full)
        self.tracks_host=QWidget();self.tracks=QVBoxLayout(self.tracks_host);self.tracks.setContentsMargins(0,0,0,0);self.tracks.setSpacing(8);self.track_widgets={}
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(self.tracks_host);scroll.setFrameShape(QScrollArea.Shape.NoFrame);mix.addWidget(scroll,1)
        self.separate=self.action_button('Разделить на дорожки',lambda:self.task('separate',dict(project_id=self.project['id'])));mix.addWidget(self.separate)
        mix.addWidget(self.action_button('Сбросить микс',lambda:self.preset(None)))
        self.mixer_dock=self.dock('Микшер',mixer,Qt.DockWidgetArea.RightDockWidgetArea);mixer.setMinimumWidth(276)
        self.sync_dock=self.dock('Синхронизация',QWidget(),Qt.DockWidgetArea.RightDockWidgetArea);self.sync_dock.visibilityChanged.connect(self.sync_visibility)
        self.setAcceptDrops(True);self.update_enabled()
    def eventFilter(self,obj,event):
        if obj is self.centralWidget() and event.type()==QEvent.Type.Resize and hasattr(self,'presets'):QTimer.singleShot(0,self.adapt)
        return super().eventFilter(obj,event)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'presets'):QTimer.singleShot(0,self.adapt)
    def adapt(self):
        width=self.centralWidget().width();compact=width<880;tiny=width<620
        for w in self.presets:w.setVisible(not compact)
        for w in (self.a,self.b,self.zoom,self.bar,self.jump_button,self.export_button):w.setVisible(not compact)
        self.volume.setVisible(not tiny);self.metadata.setVisible(not tiny)
        if self.width()<760 and self.library_dock.isVisible() and not self.library_dock.isFloating():self.library_dock.hide()
    def show_panel(self,dock):
        if dock.isVisible():dock.hide();return
        if self.width()<760:
            dock.setFloating(True);available=self.screen().availableGeometry();dock.resize(min(360,available.width()-24),min(560,available.height()-64));dock.move(available.x()+12,available.y()+24)
        elif dock.isFloating():dock.setFloating(False)
        dock.show();dock.raise_()
        if dock.isFloating():dock.activateWindow()
        self.adapt()
    def show_mixer(self):
        self.sync_dock.hide();self.show_panel(self.mixer_dock)
    def timeline_editing(self,value):self.seeking=value
    def move_sync_marker(self,index,value):
        if self.sync_panel and self.sync_dock.isVisible():self.sync_panel.move_marker(index,value)
    def score_seek(self,position):
        if self.sync_dock.isVisible() and self.sync_panel and self.sync_panel.pick.isChecked():self.sync_panel.select_score(position)
        else:self.seek(position)
    def sync_visibility(self,visible):
        if self.closing:return
        if not visible:self.position.set_markers([]);self.score.canvas.reference=None;self.score.canvas.update()
        elif self.sync_panel:self.sync_panel.markers()
    def build_menu(self):
        file=self.menuBar().addMenu('Файл')
        def action(menu,name,call,shortcut=None,need='project'):
            a=QAction(name,self);a.triggered.connect(lambda checked=False:call() if need is None or self.can(need) else None)
            if shortcut:a.setShortcut(QKeySequence(shortcut))
            if need:self.bind(a,need)
            menu.addAction(a);return a
        action(file,'Добавить песню…',self.import_dialog,'Ctrl+O','ready');action(file,'Импорт MusicXML…',self.choose_score,'Ctrl+Shift+O')
        action(file,'Попробовать демо',lambda:self.task('demo',{}),need='ready');file.addSeparator();action(file,'Экспорт минуса…',self.export_mix_dialog)
        score_menu=file.addMenu('Экспорт партитуры');self.bind(score_menu.menuAction(),'score')
        for title,fmt in [('MusicXML','musicxml'),('MIDI','mid'),('JSON','json'),('PDF…','pdf'),('Печать…','print')]:action(score_menu,title,lambda f=fmt:self.export_score(f),'Ctrl+P' if fmt=='print' else None,'score')
        file.addSeparator();action(file,'Папка проектов',self.open_data,need=None);action(file,'Удалить проект…',self.delete_project);action(file,'Выход',self.close,'Alt+F4',None);self.more.setMenu(file)
        playback=self.menuBar().addMenu('Практика');self.bind(self.play,'play');action(playback,'Играть / пауза',self.toggle_play,'Space','play')
        for label,delta,key in [('Медленнее на 5%',-5,'F6'),('Быстрее на 5%',5,'F7'),('Медленнее на 1%',-1,'Shift+F6'),('Быстрее на 1%',1,'Shift+F7')]:action(playback,label,lambda d=delta:self.change_speed(d),key)
        for value in (50,75,100):action(playback,f'Темп {value}%',lambda v=value:self.set_speed(v),'Ctrl+0' if value==100 else None)
        playback.addSeparator();action(playback,'Начало A здесь',lambda:self.mark('a'));action(playback,'Конец B здесь',lambda:self.mark('b'));action(playback,'Настроить A–B…',self.loop_dialog)
        speed_host=QWidget();speed_layout=QVBoxLayout(speed_host);speed_layout.addWidget(QLabel('Точная скорость · 25–200%'));speed_layout.addWidget(self.speed);self.speed.show();self.speed.setMinimumWidth(180)
        speed_action=QWidgetAction(playback);speed_action.setDefaultWidget(speed_host);playback.addAction(speed_action)
        volume_host=QWidget();volume_layout=QVBoxLayout(volume_host);volume_layout.addWidget(QLabel('Общая громкость'));volume_menu=slider(0,100,self.volume.value());volume_menu.setAccessibleName('Общая громкость');volume_menu.valueChanged.connect(self.volume.setValue);self.volume.valueChanged.connect(lambda value:blocked_set(volume_menu,value));volume_layout.addWidget(volume_menu)
        volume_action=QWidgetAction(playback);volume_action.setDefaultWidget(volume_host);playback.addAction(volume_action)
        self.practice_more.setMenu(playback)
        view=self.menuBar().addMenu('Вид');action(view,'Библиотека',lambda:self.show_panel(self.library_dock),'Ctrl+B',None);action(view,'Микшер',self.show_mixer,'Ctrl+M');action(view,'Синхронизация',self.sync_dialog,'Ctrl+L','score')
        for value in (85,100,120,140):action(view,f'Масштаб {value}%',lambda v=value:self.zoom.setValue(v),need='score')
        action(view,'Перейти к такту…',self.jump_dialog,'Ctrl+G','score')
        help=self.menuBar().addMenu('Справка');action(help,'О SongLab',lambda:QMessageBox.about(self,'SongLab',f'SongLab {__version__} · Windows UI 2\n\nЛокальные дорожки: Demucs htdemucs_6s.\nНоты и табы: MusicXML / MXL.\nБез API и подписки.\n\nИсходники: github.com/maximprokopchuk/SongLab'),need=None)
        self.update_enabled()

    def fail(self,message):
        self.message.setText(str(message));self.message.setToolTip(str(message));self.operation='error'
        box=QMessageBox(QMessageBox.Icon.Warning,'SongLab',str(message),QMessageBox.StandardButton.Ok,self)
        box.setWindowModality(Qt.WindowModality.NonModal);box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose);box.show()

    def worker_failed(self,message):self.busy=False;self.ready=False;self.update_enabled();self.fail(message)
    def on_ready(self):self.ready=True;self.message.setText('Готово');self.update_enabled();self.refresh_projects(True)
    def progress(self,value,message):self.progressbar.setValue(round(value));self.message.setText(message)
    def update_enabled(self):
        for widget,need in self.commands:widget.setEnabled(self.can(need))
        if hasattr(self,'tracks_host'):self.tracks_host.setEnabled(self.can() and not self.original)
        self.progressbar.setVisible(self.busy);self.cancel.setVisible(self.busy)
        if self.project:
            self.separate.setVisible(not bool(self.project['stems']))

    def task(self,command,payload,callback=None,failure=None):
        if self.busy or not self.ready:return
        self.persist_settings()
        if command in ('import','youtube','demo','separate','delete'):self.pause()
        self.operation='exporting' if command.startswith('export') or command=='score_document' else 'processing'
        self.busy=True;self.message.setText('Обработка…');self.progressbar.setValue(0);self.update_enabled()
        def done(result,error):
            self.busy=False;self.operation='idle';self.update_enabled()
            if error:
                if 'отменена' in str(error).lower():self.message.setText('Операция отменена')
                else:self.message.setText('Не удалось завершить обработку');(failure or self.fail)(error)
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
        changed=not self.project or self.project['id']!=project['id'];self.project=project
        if changed:self.pause()
        if changed:
            self.player.seek(0);self.document=None;self.original=False;self.solo.clear();self.selected='all';self.sync_dock.hide()
            if self.sync_panel:
                self.commands=[(w,n) for w,n in self.commands if w is not self.sync_panel];self.sync_panel.deleteLater();self.sync_panel=None
        s=project['settings'];self.title.setText(project['title']);self.end.setText(clock(project['duration']))
        self.position.setMaximum(max(1,round(project['duration']*1000)))
        for widget,value in [(self.speed,round(s['tempo']*100)),(self.speed_value,round(s['tempo']*100)),(self.pitch,s['semitones']), (self.count,s.get('count_in',1))]:
            if isinstance(widget,QComboBox):
                with QSignalBlocker(widget):widget.setCurrentIndex(value)
            else:blocked_set(widget,value)
        with QSignalBlocker(self.full):self.full.setChecked(self.original)
        with QSignalBlocker(self.repeat):self.repeat.setChecked(s['loop'])
        self.loop_labels();self.build_tracks();self.update_metadata();self.update_enabled();self.update_presets()
        if load_document:self.load_score()
    def update_metadata(self):
        if not self.project:return
        p=self.project;a=p['analysis'];root=a.get('root');key=_key(root,p['settings']['semitones'],a.get('mode')) if root is not None else a.get('key','Тональность —')
        self.metadata.setText(f"{key} · {(a.get('bpm') or 120)*p['settings']['tempo']:.1f} BPM · {clock(p['duration'])}"+(' · ≈ авто' if a.get('estimated') else ''))
    def build_tracks(self):
        if not self.project:return
        p=self.project;s=p['settings'];ids=[t['id'] for t in p['stems']] or ['original']
        signature=(p['id'],tuple(ids))
        if getattr(self,'track_signature',None)!=signature:
            self.track_signature=signature
            while self.tracks.count():
                item=self.tracks.takeAt(0)
                if item.widget():item.widget().deleteLater()
            self.track_widgets={}
            for stem in ids:
                host=QWidget();host.setObjectName('track');layout=QVBoxLayout(host);layout.setContentsMargins(8,6,8,6);layout.setSpacing(2)
                name=QLabel(NAMES[stem]);name.setStyleSheet('color:'+COLORS.get(stem,'#b3c0d3'))
                muted=button('M',lambda id=stem:self.mute(id) if self.can() else None);muted.setCheckable(True);muted.setFixedWidth(30);muted.setAccessibleName('Выключить '+NAMES[stem]);muted.setToolTip('Mute · выключить '+NAMES[stem])
                solo=button('S',lambda id=stem:self.solo_stem(id) if self.can() else None);solo.setCheckable(True);solo.setFixedWidth(30);solo.setAccessibleName('Соло '+NAMES[stem]);solo.setToolTip('Solo · оставить '+NAMES[stem])
                wav=button('WAV',lambda id=stem:self.save_file(Path(p['directory'])/f'{id}.wav') if self.can() else None);wav.setFixedWidth(45)
                gain=slider(0,150,100);gain.setAccessibleName('Громкость '+NAMES[stem]);gain.setToolTip('Громкость '+NAMES[stem]);level=QLabel('100%');level.setMinimumWidth(38)
                gain.valueChanged.connect(lambda value,id=stem,label=level:self.gain(id,value,label))
                layout.addLayout(row(name,None,muted,solo,wav));layout.addLayout(row(gain,level));self.tracks.addWidget(host)
                self.track_widgets[stem]=(muted,solo,gain,level)
            self.tracks.addStretch()
        for stem,(muted,solo,gain,level) in self.track_widgets.items():
            with QSignalBlocker(muted):muted.setChecked(stem in s['muted'])
            with QSignalBlocker(solo):solo.setChecked(stem in self.solo)
            value=round(s['gains'].get(stem,1)*100);blocked_set(gain,value);level.setText(f'{value}%')

    def persist_settings(self):
        self.settings_timer.stop()
        if not self.project or not self.ready or not self.dirty_fields:return
        keys=self.dirty_fields.copy();self.dirty_fields.clear();self.settings_dirty=False
        pid=self.project['id'];changes={k:copy.deepcopy(self.project['settings'][k]) for k in keys};pitch=self.project['settings']['semitones']
        def saved(value,error):
            if error:self.fail(error)
            elif 'semitones' in keys and self.project and self.project['id']==pid and self.project['settings']['semitones']==pitch:self.load_score()
        self.bridge.request('settings',dict(project_id=pid,changes=changes),saved)

    def changed(self,*fields):
        if not self.project:return
        self.dirty_fields.update(fields);self.settings_dirty=True;self.settings_timer.start(180);self.update_metadata()
        if set(fields)&{'tempo','semitones'}:self.player.configure(self.project['settings']['tempo'],self.project['settings']['semitones'])
        if set(fields)&{'gains','muted'}:self.player.update_mix(self.project['settings'],self.solo)
        loop=(self.project['settings']['loop_a'],self.project['settings']['loop_b']) if self.project['settings']['loop'] else None
        if loop!=self.score.canvas.loop:self.score.canvas.loop=loop;self.score.canvas.update()
    def set_speed(self,value):
        if not self.can():return
        value=max(25,min(200,int(value)));self.project['settings']['tempo']=value/100;blocked_set(self.speed,value);blocked_set(self.speed_value,value);self.changed('tempo');self.update_presets()
    def change_speed(self,delta):self.set_speed(self.speed.value()+delta)
    def set_pitch(self,value):
        if self.can():self.project['settings']['semitones']=int(value);self.changed('semitones')
    def count_changed(self,value):
        if self.can():self.project['settings']['count_in']=value;self.changed('count_in')
    def gain(self,stem,value,label):
        if not self.can():return
        label.setText(f'{value}%');self.project['settings']['gains'][stem]=value/100;self.changed('gains')
    def mute(self,stem):
        if not self.can():return
        muted=self.project['settings']['muted']
        if stem in muted:muted.remove(stem)
        else:muted.append(stem)
        self.changed('muted');self.build_tracks()
    def solo_stem(self,stem):
        if not self.can():return
        if stem in self.solo:self.solo.remove(stem)
        else:self.solo.add(stem)
        self.player.update_mix(self.project['settings'],self.solo);self.build_tracks()
    def preset(self,stem):
        if not self.can():return
        if stem and not self.project['stems']:self.fail('Сначала разделите аудио на партии');return
        self.project['settings']['muted']=[stem] if stem else []
        if stem is None:self.project['settings']['gains']={}
        self.solo.clear();self.set_original(False);self.changed('muted','gains');self.build_tracks()
    def set_original(self,value):
        if self.original==bool(value):return
        resume=self.player.playing;self.pause();self.original=bool(value)
        with QSignalBlocker(self.full):self.full.setChecked(self.original)
        self.update_enabled()
        if resume:self.toggle_play(False)
    def meter(self):
        bars=(self.document or {}).get('bars',[]);b=next((b for b in reversed(bars) if b['audio_start']<=self.player.position),bars[0] if bars else None)
        return (b['bpm'],b['beats'],b['beat_type'],(b['audio_end']-b['audio_start'])/max(.001,b['end']-b['start'])) if b else None
    def toggle_play(self,count_in=True):
        if self.player.playing:self.pause();return
        if not self.can():return
        try:self.player.play(self.project,self.original,self.solo,bool(count_in),self.meter())
        except Exception as exc:self.fail('Не удалось включить аудио: '+str(exc))
    def pause(self):
        self.player.pause()
        if hasattr(self,'play'):self.play.setIcon(symbol('play','#16202a'));self.play.setText('')
    def seek(self,position):
        if not self.project:return
        if not self.can():return
        self.player.seek(max(0,min(self.project['duration'],position)))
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
        state=(self.player.playing,self.player.countdown)
        if state!=getattr(self,'transport_state',None):
            self.transport_state=state;self.refresh_play_icon()
        self.play.setEnabled(self.can('play'))
        self.score.set_position(self.player.position)
    def refresh_play_icon(self):
        if self.player.countdown:self.play.setText(str(self.player.countdown));self.play.setIcon(QIcon())
        else:
            self.play.setText('');self.play.setIcon(symbol('pause' if self.player.playing else 'play','#16202a'))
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
        self.loop_labels();self.changed('loop_a','loop_b');self.restart_loop()
    def restart_loop(self):
        if self.player.playing:self.pause();self.toggle_play(False)
    def set_loop(self,value):
        if not self.can():return
        s=self.project['settings']
        if s['loop_b']<=s['loop_a']+.1:s['loop_b']=self.project['duration']
        s['loop']=bool(value);self.changed('loop','loop_a','loop_b');self.restart_loop()
    def loop_dialog(self):
        if not self.project:return
        dialog=QDialog(self);dialog.setWindowTitle('Повтор A–B');layout=QFormLayout(dialog);s=self.project['settings']
        a=spin(0,self.project['duration'],s['loop_a'],3);b=spin(0,self.project['duration'],s['loop_b'] or self.project['duration'],3)
        layout.addRow('Начало A, с',a);layout.addRow('Конец B, с',b)
        def accept():
            if b.value()<=a.value()+.1:self.fail('Фрагмент должен быть длиннее 0,1 секунды');return
            s['loop_a']=a.value();s['loop_b']=b.value()
            with QSignalBlocker(self.repeat):self.repeat.setChecked(True)
            self.set_loop(True);self.loop_labels();dialog.accept()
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
        if self.sync_panel:self.sync_panel.bars=document['bars']
        self.message.setText(self.summary.text()+' · Пробел — играть · F6/F7 — темп')
        self.tuning_note.setText(f"Табы сохраняют исходные лады. Строй сдвинут на {self.pitch.value():+d} полутонов — он подписан у струн." if self.pitch.value() else '')
    def part_changed(self):self.selected=self.part.currentData() or 'all';self.score_options()
    def score_options(self):
        self.score.selected=self.part.currentData() or 'all';self.score.mode=self.mode.currentData();self.score.zoom=self.zoom.value()/100;self.score.rebuild()
    def follow_changed(self,value):self.score.follow=value;self.score.last_row=None;self.score.set_position(self.player.position)
    def update_presets(self):
        if self.project:
            for value,widget in zip((50,75,100),self.presets):
                with QSignalBlocker(widget):widget.setChecked(abs(self.project['settings']['tempo']*100-value)<.1)
    def jump_dialog(self):
        if not self.document:return
        number,accepted=QInputDialog.getInt(self,'Перейти к такту','Такт',self.bar.value(),1,len(self.document['bars']))
        if accepted:self.bar.setValue(number);self.jump()
    def jump(self):
        if self.document:
            self.follow.setChecked(True);self.seek(self.document['bars'][self.bar.value()-1]['audio_start']);self.score.last_row=None;self.score.set_position(self.player.position)
    def sync_dialog(self):
        if not self.can('score'):return
        self.mixer_dock.hide()
        if not self.sync_panel:
            self.sync_panel=SyncPanel(self);self.bind(self.sync_panel,'score')
            scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(self.sync_panel);scroll.setMinimumWidth(310);self.sync_dock.setWidget(scroll)
        self.show_panel(self.sync_dock);self.sync_panel.markers()
    def choose_score(self):
        if self.busy:return
        if not self.project:self.fail('Сначала добавьте аудиозапись');return
        path,_=QFileDialog.getOpenFileName(self,'Импорт MusicXML',filter='Партитура (*.musicxml *.mxl *.xml)')
        if path:self.import_score(path)
    def import_score(self,path):
        if not self.project:self.fail('Сначала добавьте аудиозапись');return
        def imported(document):self.use_document(document)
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
        def deleted(_):self.pause();self.project=None;self.document=None;self.player.seek(0);self.score.hide();self.empty.show();self.title.setText('Добавьте песню');self.update_enabled()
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
        self.closing=True;self.persist_settings();self.timer.stop();self.score.shutdown();self.player.close();self.bridge.stop();event.accept()


def _key(root,shift,mode):return note_name((root+shift)%12+60)[:-1]+(' minor' if mode=='minor' else ' major')

def configure_application(app):
    app.setStyle('Fusion');app.setApplicationName('SongLab');app.setOrganizationName('SongLab')
    font=app.font();font.setPointSizeF(max(10,font.pointSizeF()));app.setFont(font)
    palette=QPalette()
    for role,color in [(QPalette.ColorRole.Window,'#141b26'),(QPalette.ColorRole.WindowText,'#d7deec'),(QPalette.ColorRole.Base,'#101722'),(QPalette.ColorRole.AlternateBase,'#1c2635'),(QPalette.ColorRole.Text,'#e6ecf5'),(QPalette.ColorRole.Button,'#243043'),(QPalette.ColorRole.ButtonText,'#d7deec'),(QPalette.ColorRole.Highlight,'#655039'),(QPalette.ColorRole.HighlightedText,'#ffffff'),(QPalette.ColorRole.ToolTipBase,'#e6ecf5'),(QPalette.ColorRole.ToolTipText,'#141b26')]:palette.setColor(role,QColor(color))
    palette.setColor(QPalette.ColorGroup.Disabled,QPalette.ColorRole.ButtonText,QColor('#69768a'));palette.setColor(QPalette.ColorGroup.Disabled,QPalette.ColorRole.Text,QColor('#69768a'));app.setPalette(palette)
    app.setStyleSheet("""
      QMainWindow { background:#141b26; }
      QPushButton, QToolButton { border:1px solid #354258; border-radius:5px; background:#243043; padding:4px 8px; min-height:22px; }
      QToolButton { padding:0px; background:transparent; border-color:transparent; }
      QPushButton:hover, QToolButton:hover { background:#334158; border-color:#70819a; }
      QPushButton:pressed, QToolButton:pressed { background:#43536c; }
      QPushButton:checked, QToolButton:checked { background:#efb577; color:#16202a; border-color:#efb577; }
      QPushButton:focus, QToolButton:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border:1px solid #efb577; }
      QPushButton:disabled, QToolButton:disabled { background:#1b2432; color:#687386; border-color:#253045; }
      QToolButton#play { background:#efb577; color:#16202a; border-radius:8px; }
      QToolButton#play:hover { background:#ffca91; }
      QLabel#title { font-size:14pt; font-weight:600; }
      QLabel#welcome { font-size:16pt; font-weight:600; }
      QLabel#status { color:#98a7be; }
      QWidget#transport { background:#1c2635; border-radius:7px; }
      QWidget#track { background:#1c2635; border-radius:6px; }
      QPushButton#metadata { background:transparent; border-color:transparent; color:#aebbd0; }
      QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit { background:#1c2635; border:1px solid #354258; border-radius:4px; padding:3px 4px; min-height:22px; }
      QScrollArea { border:0px; }
      QDockWidget { font-weight:600; }
      QDockWidget::title { background:#202b3c; padding:7px; }
      QListWidget { border:0; background:#101722; border-radius:5px; }
      QListWidget::item { padding:8px; border-radius:4px; }
      QListWidget::item:selected { background:#354660; }
      QTableWidget { gridline-color:#354258; border:1px solid #354258; }
      QHeaderView::section { background:#243043; padding:4px; border:0; }
      QMenu { padding:4px; } QMenu::item { padding:6px 20px; }
      QToolTip { padding:6px; border:1px solid #52627a; }
    """)
    root=Path(__file__).resolve().parents[3];icon=root/'SongLab.ico'
    if icon.exists():app.setWindowIcon(QIcon(str(icon)))


def main():
    app=QApplication(sys.argv);configure_application(app)
    window=Window();window.show();return app.exec()

if __name__=='__main__':raise SystemExit(main())
