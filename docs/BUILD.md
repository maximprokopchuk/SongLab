# Сборка и проверки

Нужен Mac Apple Silicon, macOS 14+, Command Line Tools и [uv](https://docs.astral.sh/uv/).

```sh
uv venv --python 3.11 Build/venv
uv pip install --python Build/venv/bin/python -r requirements-lock.txt
uv pip install --python Build/venv/bin/python pytest pretty-midi
PYTHONPATH=. Build/venv/bin/python -m pytest tests -q
SONGLAB_AI_TESTS=1 PYTHONPATH=. Build/venv/bin/python -m pytest tests/test_audio.py -q
```

Последняя команда включает настоящую модель Demucs и при первом запуске скачает её официальный вес. Нотных моделей нет. Тестовые зависимости pytest/pretty-midi не включайте в чистое окружение для релиза.

```sh
Tools/build-macos.sh
python3 Tools/verify-bundle.py Build/SongLab.app --data-dir Build/bundle-check
```

Скрипт собирает SwiftUI/AppKit приложение с CPython, зависимостями, FFmpeg и весом Demucs `htdemucs_6s`, проверяет встроенный runtime, подписывает приложение ad hoc и создаёт `Installers/SongLab-0.2.1-beta.1-macOS-arm64.pkg` и `SHA256SUMS.txt`. Приложение не устанавливается и не открывается. Проверка bundle запускает только headless worker в отдельной папке и выполняет разделение демо, импорт синтетического MusicXML, синхронизацию, печатную вёрстку и экспорт.

Пути сборки можно задать переменными `SONGLAB_BUILD_DIR`, `SONGLAB_DIST_DIR`, `SONGLAB_PYTHON_BASE`, `SONGLAB_VENV`, `SONGLAB_MODEL_CACHE`. Используйте чистое окружение из lock-файла; старые Dettato/Basic Pitch/safetensors/ONNX не должны попадать в bundle. Кэш моделей для сборки должен содержать только Demucs.

```sh
swiftc -DSONGLAB_TESTS native/Language.swift native/Models.swift native/AudioPlayer.swift tests/NativeAudioTests.swift -o /tmp/SongLabAudioTests
/tmp/SongLabAudioTests
swiftc native/Language.swift native/Models.swift native/PracticeLayout.swift native/PracticeCanvas.swift native/ScoreGlyphs.swift tests/NativePracticeTests.swift -o /tmp/SongLabPracticeTests
/tmp/SongLabPracticeTests
```

Аудиотесты работают через ручной offline rendering AVAudioEngine, без звука на устройстве. Тесты нот проверяют размеры, переносы, попадания и курсор. `Tools/preview-practice.swift` позволяет получить offscreen-превью настоящего SwiftUI-интерфейса без окна и установки. CI также компилирует всё приложение и проверяет PDF.

- `native/AudioPlayer.swift`: синхронные стемы, time/pitch, отсчёт, повтор.
- `native/PracticeLayout.swift`, `PracticeCanvas.swift`: интерактивная партитура.
- `songlab/scores.py`: MusicXML/MXL, повторы, техника, синхронизация, транспонирование и экспорт.
- `songlab/audio.py`: Demucs, анализ и экспорт минуса.
- `songlab/worker.py`: приватный IPC; `storage.py`: локальные проекты.

Developer ID и нотариализация опциональны: `SONGLAB_SIGN_IDENTITY`, `SONGLAB_INSTALLER_IDENTITY`. Сборка использует текущие закреплённые версии зависимостей, лицензии находятся в `Licences/` и metadata Python-пакетов. Исторические отчёты распознавания относятся к старым версиям и не описывают 0.2.

## Windows x64

Windows-порт и EXE-установщик: [сборка, проверки и использование](WINDOWS.md). Отдельный lock-файл `requirements-windows-lock.txt`, скрипт `Tools/build-windows.ps1` и workflow `.github/workflows/windows-package.yml`. Mac продолжает использовать SwiftUI/AppKit и AVAudioEngine.
