<img src="Assets/songlab-1024.png" align="right" width="96" alt="SongLab icon">

# SongLab · Your song. Your mix.

**English** · [Русский](README.ru.md)

Native macOS practice workspace: separate a recording into stems, import an authored MusicXML score, and play notes and tabs over your backing track.

**[Download the PKG](https://github.com/maximprokopchuk/SongLab/releases/tag/v0.2.0-beta.1)** · [Quick start](docs/QUICKSTART.md) · [Limitations](docs/LIMITATIONS.md) · [Build](docs/BUILD.md)

**0.2.0 Beta 1 · macOS 14+ · Apple Silicon.** Free, local, no API keys or subscription. Russian interface. The installer includes Python, Demucs weights and audio tools.

## Practice

- Import MP3, WAV, FLAC, M4A or an available YouTube audio link. Demucs separates vocals, guitar, bass, drums, piano and other. Mute or solo stems and export your backing track.
- Import `.musicxml`, `.xml` or compressed `.mxl` into the current audio project. Parts remain distinct, including separate rhythm and lead guitars when supplied by the file. Notes and techniques come from the score; audio-to-notes transcription has been removed.
- View all parts or one part as tabs, standard notation or both. Measures reflow to the window. Click notes to seek, enable follow scrolling, or jump to a measure.
- Synchronize with at least two score/audio anchors. More anchors handle tempo drift and edits. The initial mapping follows the score's tempo map; check it against the recording. Synchronization is manual, not automatic audio recognition.
- Change speed **25–200% live**, independently of pitch. Use ±5% buttons, the slider or 50/75/100% presets. `[` / `]` changes 5%; Option plus these keys changes 1%.
- Transpose **−12…+12 semitones live**. Notes and displayed tuning transpose; authored fret positions are preserved. Retune or use an appropriate capo to play the same fingering in a different key.
- Start with **0, 1 or 2 bars of count-in**, and repeat an A–B section continuously. Count-in occurs on user-initiated play, not every loop wrap or seek.
- Export backing audio as WAV/MP3, a score as MusicXML/JSON, synchronized MIDI, and engraved PDF/print. MusicXML and PDF retain source score notation; the interactive player renders a practical subset.

Space plays/pauses, ⌘O adds audio, ⇧⌘O imports MusicXML, ⌘P prints, and ⌘0 resets speed. A full mix switch plays the source recording with the same live pitch and tempo settings.

## Native and local

SwiftUI/AppKit interface, AVAudioEngine playback, AVAudioUnitTimePitch for live rate/pitch, and Apple's peak limiter. AppKit draws interactive tabs; Verovio engraves print/PDF and provides music glyphs. Python communicates over private pipes. No WebView, browser interface or HTTP server.

Demucs `htdemucs_6s` is the only bundled learned model. No note transcription models or gated weights are required. Audio files and score imports work offline; YouTube needs internet and availability varies. No cloud audio uploads, accounts or telemetry.

Multiple guitar parts in MusicXML remain separate **score tracks**. Demucs supplies one combined guitar **audio stem**; it cannot mute rhythm and lead guitars independently. Score quality depends on the imported file, and score and recording must be the same arrangement.

## Install and build

Quit SongLab before updating. Install the PKG from [Releases](https://github.com/maximprokopchuk/SongLab/releases). User projects are preserved. This beta is signed ad hoc and **not Apple-notarized**. See [installation notes](INSTALL-RU.txt).

Projects live in `~/Library/Application Support/SongLab`. Old automatic transcriptions are ignored; original user files are not deleted. Audio is limited to 500 MB / 30 minutes. MusicXML is limited to 32 MB, 5,000 playback measures and 200,000 source note events. Intel is not included in this installer.

[Build and tests](docs/BUILD.md) · [Actions](https://github.com/maximprokopchuk/SongLab/actions) · [Third-party notices](Licences/THIRD-PARTY.md)

Source: [AGPL-3.0](LICENSE), matching companion [RIFT](https://github.com/maximprokopchuk/RiftAmp). Third-party licenses remain applicable. Release checks use headless workers, offline audio rendering and offscreen score previews. Building does not install or open the application.
