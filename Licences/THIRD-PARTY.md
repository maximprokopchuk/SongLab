# Third-party components

SongLab source is AGPL-3.0. Dependencies and model artifacts retain their own licenses. Package notices and the version manifest are included in [packages/](packages/) and [packages.json](packages.json), as well as in embedded Python distribution metadata.

| Component | Purpose | License / source |
|---|---|---|
| SwiftUI, AppKit, AVFoundation, AudioToolbox | Native macOS UI, drawing, file dialogs, printing and audio playback | Apple system frameworks; not third-party binaries bundled by SongLab |
| CPython 3.11 | Self-contained model runtime | PSF; [Python source](https://www.python.org/downloads/source/), [python-build-standalone](https://github.com/astral-sh/python-build-standalone) |
| Demucs 4.0.1, htdemucs_6s | Six-source music separation and public pretrained weights | MIT; [facebookresearch/demucs](https://github.com/facebookresearch/demucs) |
| Basic Pitch 0.4.0 | Polyphonic note transcription, packaged nmp.onnx | Apache-2.0; [spotify/basic-pitch](https://github.com/spotify/basic-pitch) |
| PyTorch / torchaudio 2.5.1 | Demucs inference | BSD-style; [pytorch/pytorch](https://github.com/pytorch/pytorch) |
| ONNX Runtime | Basic Pitch inference | MIT; [microsoft/onnxruntime](https://github.com/microsoft/onnxruntime) |
| librosa | Pitch/tempo DSP, key and beat features | ISC; [librosa/librosa](https://github.com/librosa/librosa) |
| FFmpeg 9.0 via imageio-ffmpeg | Audio conversion and MP3 | GPL-enabled binary; [source](https://ffmpeg.org/releases/ffmpeg-9.0.tar.xz), [build recipes](https://github.com/imageio/imageio-ffmpeg/tree/main/binaries), [configuration](FFmpeg-build.txt) |
| imageio-ffmpeg | FFmpeg binary discovery | BSD-2-Clause; [imageio/imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) |
| music21 | MusicXML export | BSD; [cuthbertLab/music21](https://github.com/cuthbertLab/music21) |
| pretty_midi | MIDI export | MIT; [craffel/pretty-midi](https://github.com/craffel/pretty-midi) |
| yt-dlp | Best-effort public YouTube audio import | Unlicense; [yt-dlp/yt-dlp](https://github.com/yt-dlp/yt-dlp) |

The original synthesized demo and SongLab icon are supplied with SongLab's source license. No third-party song recording is bundled.

Demucs weights come from the original project's official public model endpoint. Basic Pitch's ONNX model comes from its Python package. Both run locally without a paid inference service.
