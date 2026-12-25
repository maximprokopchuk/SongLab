"""Small accessible desktop controls shared by practice and synchronization."""
from PySide6.QtCore import Qt, Signal, QPointF, QRectF, QSize
from PySide6.QtGui import QPainter, QPen, QColor, QIcon, QPixmap, QPainterPath
from PySide6.QtWidgets import QLabel, QSlider, QSizePolicy


class ElideLabel(QLabel):
    def __init__(self, text=''):
        super().__init__(text)
        self.setMinimumWidth(20)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    def minimumSizeHint(self):return QSize(20,super().minimumSizeHint().height())
    def setText(self, text):
        super().setText(text); self.setToolTip(text); self.setAccessibleName(text)
    def paintEvent(self, event):
        painter=QPainter(self); painter.setPen(self.palette().color(self.foregroundRole())); painter.setFont(self.font())
        value=self.fontMetrics().elidedText(self.text(),Qt.TextElideMode.ElideRight,self.width())
        painter.drawText(self.rect(),Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignLeft,value);painter.end()


def symbol(name, color='#d7deec'):
    """Vector geometry, independent of emoji/font fallbacks and display density."""
    pix=QPixmap(48,48); pix.fill(Qt.GlobalColor.transparent)
    p=QPainter(pix); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.scale(2,2)
    p.setPen(QPen(QColor(color),1.7,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin));p.setBrush(Qt.BrushStyle.NoBrush)
    if name=='play':
        path=QPainterPath(QPointF(8,5));path.lineTo(19,12);path.lineTo(8,19);path.closeSubpath();p.fillPath(path,QColor(color))
    elif name=='pause':
        p.fillRect(QRectF(7,5,3,14),QColor(color));p.fillRect(QRectF(14,5,3,14),QColor(color))
    elif name=='start':
        p.drawLine(6,5,6,19);path=QPainterPath(QPointF(18,5));path.lineTo(8,12);path.lineTo(18,19);path.closeSubpath();p.fillPath(path,QColor(color))
    elif name=='library':
        p.drawRoundedRect(QRectF(4,4,16,16),2,2);p.drawLine(10,4,10,20)
    elif name=='mixer':
        for x,y in [(6,8),(12,16),(18,10)]:p.drawLine(x,4,x,20);p.drawEllipse(QPointF(x,y),2.5,2.5)
    elif name=='sync':
        p.drawLine(4,8,20,8);p.drawLine(4,16,20,16);p.drawEllipse(QPointF(8,8),2.5,2.5);p.drawEllipse(QPointF(16,16),2.5,2.5)
    elif name=='more':
        for x in (6,12,18):p.setBrush(QColor(color));p.drawEllipse(QPointF(x,12),1,1)
    elif name=='follow':
        p.drawRoundedRect(QRectF(4,6,16,12),2,2);p.drawLine(12,3,12,21)
    elif name=='close':p.drawLine(6,6,18,18);p.drawLine(18,6,6,18)
    elif name=='add':p.drawLine(5,12,19,12);p.drawLine(12,5,12,19)
    p.end();return QIcon(pix)


class Timeline(QSlider):
    preview=Signal(int)
    committed=Signal(int)
    editing=Signal(bool)
    markerMoved=Signal(int,int)
    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.setRange(0,1);self.setSingleStep(1000);self.setPageStep(10000)
        self.setMinimumHeight(28);self.setMinimumWidth(60)
        self.setAccessibleName('Позиция в записи')
        self.setToolTip('Нажмите или перетащите для перемотки. Стрелки: 1 с, Page Up/Down: 10 с.')
        self.user_editing=False;self.markers=[];self.marker_drag=None
    def _value(self,x):
        fraction=max(0,min(1,(x-8)/max(1,self.width()-16)))
        return round(self.minimum()+fraction*(self.maximum()-self.minimum()))
    def _x(self,value):return 8+(self.width()-16)*(value-self.minimum())/max(1,self.maximum()-self.minimum())
    def set_markers(self, values):
        values=list(values)
        if values!=self.markers:self.markers=values;self.update()
    def mousePressEvent(self,event):
        if event.button()!=Qt.MouseButton.LeftButton:return super().mousePressEvent(event)
        self.setFocus();self.user_editing=True;self.editing.emit(True)
        self.marker_drag=next((i for i,v in enumerate(self.markers) if abs(self._x(v)-event.position().x())<7 and event.position().y()<12),None)
        if self.marker_drag is None:self.setValue(self._value(event.position().x()));self.preview.emit(self.value())
        event.accept()
    def mouseMoveEvent(self,event):
        if not self.user_editing:return super().mouseMoveEvent(event)
        value=self._value(event.position().x())
        if self.marker_drag is None:self.setValue(value);self.preview.emit(value)
        else:self.markers[self.marker_drag]=value;self.update()
    def mouseReleaseEvent(self,event):
        if not self.user_editing:return super().mouseReleaseEvent(event)
        value=self._value(event.position().x())
        if self.marker_drag is None:self.setValue(value);self.committed.emit(value)
        else:self.markerMoved.emit(self.marker_drag,value)
        self.marker_drag=None;self.user_editing=False;self.editing.emit(False);event.accept()
    def keyPressEvent(self,event):
        steps={Qt.Key.Key_Left:-1000,Qt.Key.Key_Right:1000,Qt.Key.Key_Down:-1000,Qt.Key.Key_Up:1000,Qt.Key.Key_PageDown:-10000,Qt.Key.Key_PageUp:10000}
        if event.key() in steps:value=self.value()+steps[event.key()]
        elif event.key()==Qt.Key.Key_Home:value=self.minimum()
        elif event.key()==Qt.Key.Key_End:value=self.maximum()
        else:return super().keyPressEvent(event)
        self.setValue(value);self.preview.emit(self.value());self.committed.emit(self.value());event.accept()
    def wheelEvent(self,event):
        if not self.hasFocus():event.ignore();return
        self.setValue(self.value()+round(event.angleDelta().y()/120)*1000);self.committed.emit(self.value());event.accept()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        y=self.height()/2+2
        p.setPen(QPen(QColor('#364154'),4,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap));p.drawLine(QPointF(8,y),QPointF(self.width()-8,y))
        x=self._x(self.value());p.setPen(QPen(QColor('#efb577' if self.isEnabled() else '#687386'),4,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap));p.drawLine(QPointF(8,y),QPointF(x,y))
        p.setBrush(QColor('#edf2fa'));p.setPen(Qt.PenStyle.NoPen);p.drawEllipse(QPointF(x,y),5,5)
        for value in self.markers:
            mx=self._x(value);p.setBrush(QColor('#ad9bff'));p.drawEllipse(QPointF(mx,5),4,4)
        if self.hasFocus():p.setBrush(Qt.BrushStyle.NoBrush);p.setPen(QPen(QColor('#efb577'),1));p.drawRoundedRect(self.rect().adjusted(1,1,-1,-1),4,4)
        p.end()
