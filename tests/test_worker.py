import json
import os
import queue
import threading
import subprocess
import sys
from pathlib import Path

import pytest
from songlab import storage
from songlab.worker import settings, validate_youtube


def test_native_worker_protocol(tmp_path):
    env = os.environ.copy()
    env['SONGLAB_DATA'] = str(tmp_path / 'worker-data')
    process = subprocess.Popen([sys.executable, '-u', '-m', 'songlab'], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", env=env)

    events=queue.Queue()
    def reader():
        for line in process.stdout:events.put(json.loads(line))
    threading.Thread(target=reader,daemon=True).start()
    def receive():return events.get(timeout=30)

    def request(command, payload=None):
        process.stdin.write(json.dumps({'id':'test','command':command,'payload':payload or {}})+'\n')
        process.stdin.flush()
        return receive()

    try:
        hello = receive()
        assert hello['event'] == 'ready'
        assert 'port' not in hello and 'url' not in hello
        assert request('projects')['result'] == []
        failed = request('project', {'project_id':'../../outside'})
        assert failed['event'] == 'error'
        assert request('projects')['event'] == 'result'
        process.stdin.write('{"command":"shutdown"}\n'); process.stdin.flush()
        process.wait(timeout=10)
        assert process.returncode == 0
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate()


def test_native_settings_and_youtube_validation():
    p = storage.create('Native session')
    result = settings(p['id'], {'key':'D minor','root':2,'mode':'minor','gains':{'guitar':.7},'muted':['vocals']})
    assert result['analysis']['root'] == 2
    assert result['settings']['gains']['guitar'] == .7
    assert Path(result['directory']).is_dir()
    with pytest.raises(ValueError):
        settings(p['id'], {'gains':{'bass':100}})
    for url in ('file:///etc/passwd','http://127.0.0.1','https://youtube.com.evil.example/a'):
        with pytest.raises(ValueError): validate_youtube(url)
    assert validate_youtube('https://youtu.be/example') == 'https://youtu.be/example'
