import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import pytest
pytest.importorskip('PySide6.QtWidgets')
from PySide6.QtWidgets import QApplication
from songlab.windows.score import Layout
from songlab.windows.smoke import fixture_xml
from songlab import scores,storage,jobs


def test_score_parts_timing_geometry_and_resize(tmp_path):
    app=QApplication.instance() or QApplication([])
    p=storage.create('Windows score');storage.update(p['id'],duration=16,analysis=dict(bpm=120))
    xml=tmp_path/'score.xml';xml.write_text(fixture_xml(),encoding='utf-8')
    doc=scores.import_score(jobs.Job('import'),p['id'],xml)
    doc=scores.synchronize(p['id'],[dict(score=0,audio=1),dict(score=16,audio=17)])
    for width in (520,760,1040,1480):
        for zoom in (.85,1,1.4):
            for mode in ('tabs','both','notes'):
                for selected in ('all','P1','P2','P3'):
                    layout=Layout(doc,selected,width,zoom,mode)
                    assert [c.bar['index'] for row in layout.rows for c in row['cells']]==list(range(8))
                    for row in layout.rows:
                        for cell in row['cells']:
                            assert all(b>a for a,b in zip(cell.positions,cell.positions[1:]))
                            assert abs(cell.offset(cell.time(1.5))-1.5)<1e-6
                    assert all(0<=rect.center().x()<=layout.width and 0<=rect.center().y()<=layout.height for rect,_ in layout.hits)
                    row,cell=layout.current(16.9);assert cell.bar['index']==7
    from songlab.windows.app import Window
    window=Window(doc,start_worker=False);window.tabs.setCurrentIndex(1);window.show();app.processEvents()
    assert window.summary.text()=='3 партий · 8 тактов'
    window.part.setCurrentIndex(2);assert window.score.selected=='P2'
    window.close()
