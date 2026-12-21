"""Build-time public downloads only. Runtime always uses the bundled local files."""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

manifest = json.loads((Path(__file__).resolve().parents[1] / "songlab/note-models.json").read_text())
root = Path(sys.argv[1]) / "dettato"
for model, data in manifest.items():
    directory = root / model
    directory.mkdir(parents=True, exist_ok=True)
    for name, expected in data["files"].items():
        path = directory / name
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == expected:
            continue
        temporary = path.with_suffix(path.suffix + ".download")
        try:
            urllib.request.urlretrieve(f"https://huggingface.co/kobimusic/{model}/resolve/{data['revision']}/{name}", temporary)
            if hashlib.sha256(temporary.read_bytes()).hexdigest() != expected:
                raise ValueError(f"Model checksum mismatch: {model}/{name}")
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    print(f"Verified note model: {model}")
