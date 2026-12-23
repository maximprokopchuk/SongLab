# Third-party components

SongLab source is AGPL-3.0. Dependencies and model artifacts retain their own licenses. Package notices and the version manifest are included in [packages/](packages/) and [packages.json](packages.json), as well as in embedded Python distribution metadata.

| Component | Purpose | License / source |
|---|---|---|
| SwiftUI, AppKit, AVFoundation, AudioToolbox | Native macOS UI, drawing, file dialogs, printing and audio playback | Apple system frameworks; not third-party binaries bundled by SongLab |
| CPython 3.11 | Self-contained model runtime | PSF; [Python source](https://www.python.org/downloads/source/), [python-build-standalone](https://github.com/astral-sh/python-build-standalone) |
| Demucs 4.0.1, htdemucs_6s | Six-source music separation and public pretrained weights | MIT; [facebookresearch/demucs](https://github.com/facebookresearch/demucs) |
| PyTorch / torchaudio 2.5.1 | Demucs inference | BSD-style; [pytorch/pytorch](https://github.com/pytorch/pytorch) |
| librosa | Pitch/tempo DSP, key and beat features | ISC; [librosa/librosa](https://github.com/librosa/librosa) |
| FFmpeg 9.0 via imageio-ffmpeg | Audio conversion and MP3 | GPL-enabled binary; [source](https://ffmpeg.org/releases/ffmpeg-9.0.tar.xz), [build recipes](https://github.com/imageio/imageio-ffmpeg/tree/main/binaries), [configuration](FFmpeg-build.txt) |
| imageio-ffmpeg | FFmpeg binary discovery | BSD-2-Clause; [imageio/imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) |
| music21 | MusicXML repeat expansion | BSD; [cuthbertLab/music21](https://github.com/cuthbertLab/music21) |
| Verovio 6.4.1 | Offline MusicXML engraving and embedded glyph outlines | LGPL-3.0-only; [exact upstream source](https://github.com/rism-digital/verovio/tree/fbe8f4695ab0a123cb096e0cf92354b44f7a2fb8), [license](packages/verovio/licenses/COPYING.LESSER) |
| resvg-py 0.5.0 / resvg | Offline SVG-to-PNG rendering | MIT / MIT or Apache-2.0; [Python bindings](https://github.com/baseplate-admin/resvg-py), [resvg source](https://github.com/linebender/resvg), [license](packages/resvg-py/licenses/LICENSE) |
| Mido | MIDI export with UTF-8 track names | MIT; [mido/mido](https://github.com/mido/mido) |
| yt-dlp | Best-effort public YouTube audio import | Unlicense; [yt-dlp/yt-dlp](https://github.com/yt-dlp/yt-dlp) |

The original synthesized demo and SongLab icon are supplied with SongLab's source license. No third-party song recording is bundled.

Demucs weights come from the original project's official public model endpoint and run locally without a paid inference service.


Verovio is used unmodified through its dynamically loaded Python extension, including the upstream resource data. Its source, license and copyright notices remain available at the links above and in the embedded distribution metadata. The replaceable module and data are located at `SongLab.app/Contents/Resources/python/lib/python3.11/site-packages/verovio`; SongLab does not prohibit modifying or replacing this LGPL library. An altered app bundle needs a new local code signature to run on macOS. Verovio is credited in the About dialog. The application's own source and build instructions are public in this repository.

## Windows desktop

Windows uses PySide6 Essentials / Qt 6.8.3 (LGPL-3.0 / GPL-3.0), dynamically loaded and replaceable, instead of Apple UI frameworks. [Qt for Python source](https://code.qt.io/cgit/pyside/pyside-setup.git/tag/?h=v6.8.3). SoundTouch 2.3.3 (LGPL-2.1-or-later) supplies tempo/pitch DSP through a replaceable DLL; the complete upstream source archive and license are included in the installer. [SoundTouch source](https://www.surina.net/soundtouch/soundtouch-2.3.3.tar.gz). The only build adjustment moves compiler flags to the correct CMake option; `Tools/build-windows.ps1` records it.

PortAudio / sounddevice supply device playback under their distribution licenses (MIT); Inno Setup builds the installer. Unmodified Microsoft Visual C++ runtime DLLs are included under Microsoft's redistribution terms. Full notices, installed package versions, Python metadata, Qt LGPL texts, SoundTouch source and licenses ship in the runtime and `Licences/` folder. This application does not restrict replacing or rebuilding its LGPL libraries. Windows uses the same AGPL SongLab source license.
