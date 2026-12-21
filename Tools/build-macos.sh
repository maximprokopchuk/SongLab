#!/bin/bash
set -euo pipefail
TASK_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD_DIR="${SONGLAB_BUILD_DIR:-$TASK_ROOT/Build}"
DIST_DIR="${SONGLAB_DIST_DIR:-$TASK_ROOT/Installers}"
VERSION="0.1.0-beta.5"
mkdir -p "$BUILD_DIR" "$DIST_DIR"
if [ "$(uname -m)" != "arm64" ]; then
  echo "This release targets Apple Silicon. Build it on an arm64 Mac." >&2
  exit 1
fi
if ! command -v uv >/dev/null; then
  echo "Install uv from https://docs.astral.sh/uv/ before building." >&2
  exit 1
fi
export UV_CACHE_DIR="${UV_CACHE_DIR:-$BUILD_DIR/uv-cache}"
export UV_PYTHON_INSTALL_DIR="${UV_PYTHON_INSTALL_DIR:-$BUILD_DIR/managed-python}"
if [ -z "${SONGLAB_PYTHON_BASE:-}" ]; then
  uv python install 3.11
  SONGLAB_PYTHON_BASE="$(dirname "$(dirname "$(uv python find --managed-python 3.11)")")"
fi
if [ -z "${SONGLAB_VENV:-}" ]; then
  SONGLAB_VENV="$BUILD_DIR/venv"
  uv venv --python "$SONGLAB_PYTHON_BASE/bin/python3.11" "$SONGLAB_VENV"
  uv pip install --python "$SONGLAB_VENV/bin/python" -r "$TASK_ROOT/requirements-lock.txt"
fi
APP="$BUILD_DIR/SongLab.app"
RESOURCES="$APP/Contents/Resources"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$RESOURCES/engine" "$RESOURCES/models/hub/checkpoints"
ditto --noextattr --norsrc "$SONGLAB_PYTHON_BASE" "$RESOURCES/python"
chmod -R u+w "$RESOURCES/python"
ditto --noextattr --norsrc "$SONGLAB_VENV/lib/python3.11/site-packages" "$RESOURCES/python/lib/python3.11/site-packages"
ditto --noextattr --norsrc "$TASK_ROOT/songlab" "$RESOURCES/engine/songlab"
ditto --noextattr --norsrc "$TASK_ROOT/Licences" "$RESOURCES/Licences"
for pattern in fastapi fastapi-\*.dist-info starlette starlette-\*.dist-info uvicorn uvicorn-\*.dist-info python_multipart python_multipart-\*.dist-info multipart pytest pytest-\*.dist-info _pytest iniconfig iniconfig-\*.dist-info pluggy pluggy-\*.dist-info pygments pygments-\*.dist-info; do
  for directory in "$RESOURCES/python/lib/python3.11/site-packages"/$pattern; do
    if [ -e "$directory" ]; then rm -rf "$directory"; fi
  done
done
cp "$TASK_ROOT/LICENSE" "$RESOURCES/Licences/SongLab-LICENSE.txt"
# Development-only packages do not ship in the runtime.
find "$RESOURCES" -type d -name __pycache__ -prune -exec rm -rf {} +
cp "$TASK_ROOT/native/Info.plist" "$APP/Contents/Info.plist"
swiftc -O -target arm64-apple-macosx14.0 -framework Cocoa -framework SwiftUI -framework AVFoundation \
  -framework AudioToolbox -framework UniformTypeIdentifiers "$TASK_ROOT"/native/*.swift -o "$APP/Contents/MacOS/SongLab"
"$SONGLAB_VENV/bin/python" "$TASK_ROOT/Tools/make-icon.py"
iconutil -c icns "$TASK_ROOT/Assets/SongLab.iconset" -o "$RESOURCES/SongLab.icns"
if [ -n "${SONGLAB_MODEL_CACHE:-}" ]; then
  ditto "$SONGLAB_MODEL_CACHE" "$RESOURCES/models"
else
  SONGLAB_DATA="$BUILD_DIR/model-data" TORCH_HOME="$RESOURCES/models" \
    PYTHONPATH="$TASK_ROOT" "$SONGLAB_VENV/bin/python" -c 'from songlab.audio import separator; separator()'
fi
"$SONGLAB_VENV/bin/python" "$TASK_ROOT/Tools/fetch-note-models.py" "$RESOURCES/models"
PYTHONHOME="$RESOURCES/python" PYTHONPATH="$RESOURCES/engine" \
  SONGLAB_DATA="$BUILD_DIR/verification-data" SONGLAB_MODELS="$RESOURCES/models" \
  "$RESOURCES/python/bin/python3.11" -c 'import importlib.util; assert importlib.util.find_spec("basic_pitch") is None, "Build from a clean environment: Basic Pitch must not ship"; assert importlib.util.find_spec("onnxruntime") is None; import torch, verovio, resvg_py; from songlab.worker import execute; from songlab.audio import separator; from songlab.neural_notes import pitched_models, drum_model; separator(); pitched_models(); drum_model(); print("Embedded runtime verified")'
# All code is signed ad hoc for local execution. Developer ID/notarization are optional below.
codesign --force --deep --sign "${SONGLAB_SIGN_IDENTITY:--}" "$APP"
codesign --verify --deep --strict "$APP"
SONGLAB_BUILD_DIR="$BUILD_DIR" SONGLAB_DIST_DIR="$DIST_DIR" "$TASK_ROOT/Tools/package-macos.sh" "$APP"
