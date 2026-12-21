# Сборка и проверки

Требуется Apple Silicon, macOS 14+ и Command Line Tools (`xcode-select --install`). Установщик собирается без запуска GUI и без установки приложения на компьютер сборки.

## Подготовка

Установи [uv](https://docs.astral.sh/uv/getting-started/installation/), затем из корня репозитория:

```bash
uv python install 3.11
uv venv --python 3.11 Build/venv
uv pip install --python Build/venv/bin/python -r requirements-lock.txt
uv pip install --python Build/venv/bin/python --no-deps basic-pitch==0.4.0
```

Basic Pitch устанавливается без автоматических зависимостей: runtime ONNX, librosa и необходимые пакеты уже перечислены в lock-файле. TensorFlow и CoreML не нужны. `setuptools==80.9.0` закреплён для совместимости resampy с `pkg_resources`.

## Python-тесты

```bash
uv pip install --python Build/venv/bin/python pytest
PYTHONPATH=. Build/venv/bin/python -m pytest tests -q
SONGLAB_AI_TESTS=1 PYTHONPATH=. Build/venv/bin/python -m pytest tests -q
```

Вторая команда включает настоящий Demucs и Basic Pitch и при первом запуске скачает вес Demucs. Проверяются спектр и длительность после изменения высоты/скорости, mute/громкость/обрезка при экспорте, MP3, аппликатуры, капо, MIDI, MusicXML, всю длину партитуры, паузы/аккорды/лиги, пакетное распознавание шести партий, PNG-листы и протокол закрытого вычислительного процесса.

## Проверки нативного звука

```bash
mkdir -p Build
swiftc -DSONGLAB_TESTS -O -framework Cocoa -framework SwiftUI -framework AVFoundation -framework AudioToolbox native/Models.swift native/AudioPlayer.swift tests/NativeAudioTests.swift -o Build/NativeAudioTests
Build/NativeAudioTests
```

Используется offline rendering AVAudioEngine. Приложение не открывается и звук не выводится на устройство. Проверяются синхронное взаимное погашение противоположных сигналов, mute отдельной партии и непрерывный A–B повтор после конца исходного файла.

## Приложение и PKG

```bash
Tools/build-macos.sh
```

Headless проверка PDF: `swiftc -O -framework Cocoa -framework SwiftUI native/Models.swift native/ScorePDF.swift tests/NativeScoreTests.swift -o Build/NativeScoreTests && Build/NativeScoreTests`.

Результат: `Build/SongLab.app`, `Installers/SongLab-0.1.0-beta.4-macOS-arm64.pkg` и `SHA256SUMS.txt`. Скрипт компилирует SwiftUI/AppKit приложение, включает автономный CPython 3.11, зависимости, FFmpeg, Basic Pitch ONNX, три фиксированных веса Dettato и официальный вес Demucs. Проверяет встроенный runtime и модели, подписывает приложение ad hoc и собирает пакет для `/Applications`.

Пакет проверяет архитектуру arm64 и macOS 14+. `BundleIsRelocatable=false` фиксирует установку в `/Applications/SongLab.app`. Приложение на машине сборки не устанавливается и не запускается. Команда `Tools/package-macos.sh path/to/SongLab.app` позволяет упаковать уже собранное приложение.

Дополнительные переменные: `SONGLAB_BUILD_DIR`, `SONGLAB_DIST_DIR`, `SONGLAB_PYTHON_BASE` (автономный Python 3.11), `SONGLAB_VENV`, `SONGLAB_MODEL_CACHE` (Torch cache с `hub/checkpoints`). Для подписи можно задать `SONGLAB_SIGN_IDENTITY` и `SONGLAB_INSTALLER_IDENTITY`. Developer ID и notarization в текущую бету не входят.

Дополнительная сквозная проверка встроенного worker без открытия GUI:

```bash
Build/venv/bin/python Tools/verify-bundle.py Build/SongLab.app --data-dir Build/bundle-test
```

Она выполняет разделение демо, распознавание, транспонирование, смену темпа, правку нот и экспорт MP3/MusicXML через приватный протокол установленного в bundle Python.

## Архитектура

- `native/` — SwiftUI/AppKit интерфейс, AVAudioEngine, рисование волн, нативный интерактивный проигрыватель табов (`PracticeLayout`, `PracticeCanvas`), контуры символов (`ScoreGlyphs`) и таблица редактора.
- `songlab/worker.py` — JSON-lines через stdin/stdout между приложением и локальным вычислительным процессом. Нет HTTP, WebKit и браузера.
- `songlab/audio.py` — разделение и DSP; `notation.py` — распознавание, аппликатуры и экспорт; `engraving.py` — полная партитура, MusicXML, Verovio и resvg; `storage.py` — локальные проекты.
- `songlab/assets/demo.wav` — оригинальная синтезированная демо-песня.
- `tests/`, `Tools/`, `Licences/` — проверки, сборка и лицензии.

Для диагностики worker можно вызвать `Tools/run-dev.sh`: он пишет событие `ready` и ожидает JSON-команды на stdin. Данные разработки находятся в `Build/dev-data`. Не вызывай его из установленного приложения вручную без необходимости.

Модельные веса, рабочие проекты, Python runtime, кэш и готовые установщики не коммитятся. Установщики публикуются в GitHub Releases. CI компилирует нативный интерфейс и выполняет headless проверки, не устанавливая приложение.

## Проверка рабочего экрана без открытия приложения

`tests/NativePracticeTests.swift` проверяет 144 комбинации размеров, масштаба, вида и инструмента, все такты, координаты нот, курсор и прокрутку. Компилируется вместе с `native/Models.swift`, `native/PracticeLayout.swift`, `native/PracticeCanvas.swift`, `native/ScoreGlyphs.swift` и frameworks Cocoa/SwiftUI.

`Tools/preview-practice.swift` рендерит настоящий `NativeScorePanel` в NSHostingView вне окна. Использует `AppModel(preview:)`, который не запускает worker, таймеры и аудио. Вход — JSON из команды `practice_document`; аргументы: JSON, PNG, ширина, высота, необязательный инструмент. Не запускает SongLab и не устанавливает приложение.

`Tools/fetch-note-models.py MODEL_ROOT` получает фиксированные публичные веса Dettato и сверяет SHA256. Это шаг сборки; установленное приложение веса не скачивает. [Методика проверки качества](TRANSCRIPTION-QUALITY.md).
