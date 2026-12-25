# SongLab · Backing tracks, scores and tabs

**Download · macOS 0.2.1 Beta 1 / Windows UI 2**<br>
**[macOS PKG · Apple Silicon](https://github.com/maximprokopchuk/SongLab/releases/download/v0.2.1-beta.1/SongLab-0.2.1-beta.1-macOS-arm64.pkg)** · [SHA-256](https://github.com/maximprokopchuk/SongLab/releases/download/v0.2.1-beta.1/SHA256SUMS.txt)<br>
**[Windows UI 2 · EXE x64](https://github.com/maximprokopchuk/SongLab/releases/download/v0.2.1-beta.1-windows.2/SongLab-0.2.1-beta.1-windows.2-x64-setup.exe)** · [SHA-256](https://github.com/maximprokopchuk/SongLab/releases/download/v0.2.1-beta.1-windows.2/SHA256SUMS-windows.txt) · [Windows guide](docs/WINDOWS.md)


**English** · [Русский](README.ru.md) · [Quick start](#start) · [Installation](#installation) · [Help](#help) · [All files](https://github.com/maximprokopchuk/SongLab/releases)

Make a backing track from a recording, follow the guitar part in a score and loop the difficult bars at your own speed. **SongLab runs locally on macOS 14+ (Apple Silicon) and Windows 10/11 x64.**

The Mac app opens in English. Choose **Русский** or **English** at the bottom of the sidebar. SongLab remembers your choice. Windows UI 2 is currently in Russian: [Windows guide](docs/WINDOWS.md), [screenshots and verification](docs/WINDOWS-UI-2-VERIFICATION.md). The steps and screenshots below describe macOS.

![SongLab mixer with the guitar muted and the bass and drum levels adjusted](Assets/mixer-en.png)

<a id="start"></a>

## Quick start

1. Open **SongLab** in Applications. Choose **Try the demo** or press **⌘O** to add an MP3, WAV, FLAC or M4A. Leave separation enabled.
2. In **Mixer**, select **No guitar**. Press **Space** to play. Use **M** to mute a part or **S** to hear it alone.
3. For tabs, press **⇧⌘O** and import a matching MusicXML, XML or MXL file. You can practise with audio alone.

## Make your own mix

The bundled Demucs model creates **six audio stems** — vocals, guitar, bass, drums, piano and other sounds. Balance them, compare with the full recording and export your backing track as WAV or MP3.

All guitar audio shares one stem. A score can show rhythm and lead guitars separately when the imported file has separate parts. The notes and fingerings come from the score. SongLab does not transcribe the audio.

## Learn a phrase

![Lead guitar tablature with the first bar highlighted and a loop at 75 percent speed](Assets/score-en.png)

- **Tempo** — Change speed from 25% to 200% without changing pitch. Use **[** and **]** for 5% steps, hold **Option** for 1% steps, or press **⌘0** to reset.
- **Key** — Transpose by up to 12 semitones in either direction. Displayed tuning changes with the notes. The original fret numbers stay in place.
- **Loop** — Mark A and B, enable repeat and choose a count-in of zero, one or two bars. Start at 75% and increase by 5% when the phrase feels comfortable.

## Match the score to the recording

Open **Score and tabs → Sync…**. Seek to a known downbeat, enter the bar and beat, then choose **Add point here**. Repeat near the end and apply. Check the middle and add points wherever the timing drifts.

![Lead guitar, rhythm guitar and bass parts aligned on one timeline](Assets/parts-en.png)

Switch between one part and the full score, click a note to seek or follow playback. Export synchronized MIDI, MusicXML or JSON. Use **⌘P** for print or PDF. The screenshots use a sample arrangement rendered in the native app views.

<a id="installation"></a>

## Installation

**macOS 14+ · Apple Silicon**. Quit SongLab and open the PKG. The installer places the native app in `/Applications` with its audio tools, Python worker and Demucs model. Launch SongLab from Applications. Projects live in `~/Library/Application Support/SongLab`.

> The Mac package has no Developer ID signature or Apple notarization. Verify the source and checksum before opening the file.

<details>
<summary>Verify your download</summary>

Download the SHA-256 list above. Run the command in your download folder and compare all 64 characters with the entry for your file. If they differ, discard the download.

| System | Command |
|---|---|
| macOS | `shasum -a 256 SongLab-0.2.1-beta.1-macOS-arm64.pkg` |

</details>

<a id="help"></a>

## Help and resources

- **No tabs** — Import a score for the same arrangement. Match the intro, repeats and cuts before placing sync points.
- **Import limits** — Audio up to 500 MB and 30 minutes. MusicXML up to 32 MB, 5,000 playback measures and 200,000 source note events.
- Local files work offline. Importing an available YouTube link requires internet access. Local separation needs no API key or subscription.
- [Practice guide in Russian](docs/QUICKSTART.md) · [Limitations](docs/LIMITATIONS.md) · [Build and tests](docs/BUILD.md) · [AGPL-3.0](LICENSE) · [Third-party notices](Licences/THIRD-PARTY.md)
