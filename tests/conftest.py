import os
from pathlib import Path

os.environ.setdefault("SONGLAB_DATA", str(Path(__file__).resolve().parents[1] / "Build/test-data"))
os.environ.setdefault("SONGLAB_TOKEN", "songlab-test-session")

import pytest
from songlab import storage


@pytest.fixture(autouse=True)
def isolated_projects(tmp_path, monkeypatch):
    path = tmp_path / "projects"
    path.mkdir()
    monkeypatch.setattr(storage, "PROJECTS", path)
