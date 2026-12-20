<img src="Assets/songlab-1024.png" align="right" width="96" alt="SongLab icon">

# SongLab · Your song. Your mix.

**English** · [Русский](README.ru.md)

A native Mac workspace for complete songs: separate instruments, create a backing track, change the key and tempo, and work through editable notes and guitar tabs.

**[Download the macOS PKG](https://github.com/maximprokopchuk/SongLab/releases/tag/v0.1.0-beta.2)** · [Quick start](docs/QUICKSTART.md) · [Limitations](docs/LIMITATIONS.md) · [Build](docs/BUILD.md) · [Issues](https://github.com/maximprokopchuk/SongLab/issues/new)

**0.1.0 Beta 2 · macOS 14+ · Apple Silicon (M1 or newer).** The installer includes the app, Python runtime, audio tools and both AI models. No Python installation, API keys, paid services or subscriptions are required. The interface is currently in Russian.

## Native macOS

The interface is built with **SwiftUI and AppKit**. Playback uses **AVAudioEngine**, synchronized AVAudioPlayerNodes and Apple's peak limiter. Verovio engraves the score locally; AppKit displays the resulting images, while SwiftUI draws waveforms and note highlights. File selection, saving, menus, tables and printing use macOS controls.

AI processing runs in a bundled local Python worker connected through private pipes. There is no browser, WebView, JavaScript UI, HTTP server or listening port. The app does not open a website to display its interface.

## Make a backing track

1. Install the `.pkg` from [Releases](https://github.com/maximprokopchuk/SongLab/releases/tag/v0.1.0-beta.2), then open **SongLab** in Applications.
2. Choose **Добавить песню**, open an MP3, WAV, FLAC or M4A, or drop an audio file into the window. **Попробовать демо** loads an original synthesized 16-second arrangement.
3. Keep **Сразу разделить на партии** selected. The song is separated into **vocals, guitar, bass, drums, piano and other**.
4. Choose **Без гитары** to practise the guitar part yourself. **M** mutes a stem; **S** solos it. Sliders adjust individual gains.
5. Choose **Экспорт минуса** to save a 24-bit WAV or 320 kbps MP3. Original individual stems can be saved from the same panel.

## Practise at your own pace

| Control | Behavior |
|---|---|
| Transpose | −12 to +12 semitones, independently of tempo. Click **Применить изменения** to prepare the new audio. |
| Speed | 50–150%, independently of pitch. Prepared audio is cached locally. |
| Key / BPM | Automatic estimates with manual corrections. Click either value beside the song title. |
| A–B repeat | Mark A and B at the playhead, or enter source-song seconds under **Уточнить**. Audio buffers repeat continuously. |
| Original | Switch between the source recording and the current stem mix. |
| Export | Includes rendered pitch/speed, gains, mutes and active solo selections. Optionally export A–B only. |

Space plays/pauses; ⌘O opens import; ⌘P prints the score. Playback uses the Mac's current system audio output. SongLab does not record an input or request microphone access.

## Notes and guitar tabs

Open **Ноты и табы** and click **Получить все партии**. One operation transcribes the complete song across vocals, guitar, bass, drums, piano and other. The full score aligns instruments vertically and displays every page in continuous scrolling. Select an individual part, change the zoom or jump to a measure. Clicking a note or fret seeks to that point in the song.

Guitar and bass have paired staff notation and tabs; piano has treble and bass staves. Verovio engraves chords, rests and ties with embedded musical glyph outlines. The score extends to the end of the audio, including silent tails. Existing transcriptions use the new layout without requiring another model run. Missing parts and partial transcriptions are labeled explicitly.

- Existing full-song parts and manual edits are preserved. The adjacent menu can replace all transcriptions; expanding old A–B fragments asks for confirmation.
- Advanced options include standard, Drop D, Drop C, D Standard, bass and seven-string tunings, capo and selected-part A–B recognition.
- Select a part to edit pitch, start/end time, string and fret, add missing notes or remove false detections. Changing string/fret updates its pitch.
- Export the displayed score as multitrack MIDI, MusicXML with tabs or PDF. MIDI preserves event timings. Individual parts also offer TXT and JSON. Save edits before exporting.

Transcription remains an **editable draft**, with rhythm quantized to 1/16 in 4/4. Drums use approximate spectral onset detection for kick, snare and hi-hat, not a separate AI model. Automatic meter detection, chord symbols and exact original fingering are not provided. [Detailed limitations](docs/LIMITATIONS.md).

## Local and free

Demucs `htdemucs_6s` separates instruments. Spotify Basic Pitch runs with ONNX Runtime for note transcription. librosa handles pitch/tempo DSP, and bundled FFmpeg handles audio decoding and MP3 output. Both models are included in the installer.

Audio files work without a network connection. YouTube import needs internet and can fail when YouTube restricts access. SongLab does not import cookies, use accounts, or bypass protected access; use an audio file when a URL cannot be retrieved.

Projects, stems, renders and edits are stored in `~/Library/Application Support/SongLab`. Choose **Файл → Папка проектов** to open it. No accounts, analytics or cloud audio uploads are used.

## Installation and updates

Quit SongLab before updating. The `.pkg` installs `/Applications/SongLab.app`, preserving user projects. This beta is signed ad hoc and is **not Apple-notarized**. A downloaded package may require a package-specific exception in macOS Privacy & Security. Do not disable system security globally. [Installation notes](INSTALL-RU.txt).

This installer targets Apple Silicon only. Intel Macs, Windows, iPhone and plug-in formats are not included. Reserve about 1.5 GB for the app, plus project audio. Longer songs use more memory; 16 GB RAM is recommended. Files are limited to 500 MB and 30 minutes.

## Development and validation

[Build and tests](docs/BUILD.md) · [Automated checks](https://github.com/maximprokopchuk/SongLab/actions) · [Third-party notices](Licences/THIRD-PARTY.md)

The native application is compiled and its audio engine is tested through offline rendering, without opening the GUI or playing through a device. Python tests cover real-model inference, pitch/tempo processing, exports and the private worker protocol. The release includes the package; installation and interactive GUI verification are left to the user.

Source is [AGPL-3.0](LICENSE), matching the companion [RIFT](https://github.com/maximprokopchuk/RiftAmp) project. Third-party components retain their licenses.
