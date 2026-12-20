"""Offline audio processing using public Demucs weights and conventional DSP."""
import math
import os
import subprocess
import uuid
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from . import storage

SR = 44100
STEMS = ["vocals", "guitar", "bass", "drums", "piano", "other"]
LABELS = {"vocals": "Вокал", "guitar": "Гитара", "bass": "Бас", "drums": "Ударные",
          "piano": "Клавиши", "other": "Остальное", "original": "Оригинал"}
_separator = None


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def command(args, timeout=900):
    result = subprocess.run([ffmpeg(), "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *map(str, args)],
                            capture_output=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError("Ошибка аудиофайла: " + result.stderr.decode(errors="replace")[-600:])


def waveform(path, points=480):
    # Stream instead of reading an entire long file solely to draw its waveform.
    info = sf.info(path)
    block = max(1, math.ceil(info.frames / points))
    peaks = []
    with sf.SoundFile(path) as file:
        for _ in range(points):
            data = file.read(block, dtype="float32", always_2d=True)
            if not len(data):
                break
            peaks.append(round(float(np.max(np.abs(data))), 4))
    return peaks


def read(path, sr=SR):
    import librosa
    data, rate = sf.read(path, dtype="float32", always_2d=True)
    data = data.T
    if rate != sr:
        data = librosa.resample(data, orig_sr=rate, target_sr=sr)
    if data.shape[0] == 1:
        data = np.repeat(data, 2, axis=0)
    return data[:2]


def analyze(path):
    import librosa
    # Aggregate excerpts across the track so a quiet intro does not dominate the estimate.
    info = sf.info(path)
    duration = info.duration
    excerpts = []
    with sf.SoundFile(path) as file:
        for position in np.linspace(0, max(0, duration - 24), min(5, max(1, math.ceil(duration / 24)))):
            file.seek(int(position * info.samplerate))
            chunk = file.read(int(24 * info.samplerate), dtype="float32", always_2d=True).mean(axis=1)
            excerpts.append(librosa.resample(chunk, orig_sr=info.samplerate, target_sr=22050))
    y = np.concatenate(excerpts)
    if len(y) < 2048 or np.max(np.abs(y)) < 1e-5:
        return {"key": "—", "root": None, "mode": None, "confidence": 0, "bpm": 120,
                "estimated": True, "alternatives": []}
    harmonic = librosa.effects.harmonic(y)
    chroma = librosa.feature.chroma_stft(y=harmonic, sr=22050, n_fft=4096).mean(axis=1)
    major = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
    minor = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
    names = ["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"]
    candidates = []
    for mode, profile in (("major", major), ("minor", minor)):
        for root in range(12):
            value = float(np.corrcoef(chroma, np.roll(profile, root))[0, 1])
            candidates.append({"key": names[root] + (" major" if mode == "major" else " minor"),
                               "root": root, "mode": mode, "score": round(value if np.isfinite(value) else 0, 3)})
    candidates.sort(key=lambda x: x["score"], reverse=True)
    tempo = float(np.asarray(librosa.feature.tempo(y=y, sr=22050)).reshape(-1)[0])
    best = candidates[0]
    # A heuristic ranking score, never a calibrated probability of correctness.
    confidence = round(max(0, min(1, (best["score"] - candidates[1]["score"]) * 5)), 2)
    return {**best, "confidence": confidence, "bpm": round(tempo, 1), "estimated": True,
            "alternatives": candidates[1:4]}


def import_audio(job, project_id, input_path, separate_after=False):
    directory = storage.project_dir(project_id)
    job.report(4, "Чтение аудиофайла…")
    original = directory / "original.wav"
    # Enforce the duration limit during decoding, not after allocating unbounded memory.
    command(["-i", input_path, "-vn", "-t", "1801", "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", original])
    duration = sf.info(original).duration
    if duration > 1800:
        original.unlink(missing_ok=True)
        raise ValueError("Песня длиннее 30 минут. Загрузите более короткий фрагмент.")
    if duration < 0.1:
        raise ValueError("В файле слишком мало аудио")
    job.report(10, "Определение темпа и тональности…")
    analysis = analyze(original)
    storage.update(project_id, duration=duration, analysis=analysis, waveform=waveform(original))
    Path(input_path).unlink(missing_ok=True)
    job.check()
    if separate_after:
        return separate(job, project_id)
    return storage.load(project_id)


def separator(job=None):
    global _separator
    if _separator is None:
        import torch
        from demucs.pretrained import get_model
        torch.set_num_threads(min(6, os.cpu_count() or 4))
        if job:
            job.report(12, "Загрузка локальной модели Demucs (при первом запуске — скачивание)…")
        _separator = get_model("htdemucs_6s")
        _separator.eval()
    return _separator


def separate(job, project_id):
    import torch
    from demucs.apply import apply_model
    model = separator(job)
    directory = storage.project_dir(project_id)
    mix = read(directory / "original.wav", model.samplerate)
    if np.max(np.abs(mix)) < 1e-7:
        raise ValueError("В записи тишина: выделить партии невозможно")
    reference = mix.mean(axis=0)
    mean, std = float(reference.mean()), max(float(reference.std()), 1e-6)
    normalized = torch.from_numpy((mix - mean) / std)
    total = normalized.shape[-1]
    # Explicit overlapping chunks provide honest progress and cancellation between chunks.
    segment = int(6 * model.samplerate)
    overlap = int(1 * model.samplerate)
    offsets = list(range(0, total, segment - overlap))
    accum = np.zeros((len(model.sources), 2, total), dtype=np.float32)
    weights = np.zeros(total, dtype=np.float32)
    for index, offset in enumerate(offsets):
        job.report(17 + 70 * index / len(offsets), f"Разделение партий · фрагмент {index + 1} из {len(offsets)}")
        chunk = normalized[:, offset:offset + segment]
        with torch.inference_mode():
            result = apply_model(model, chunk[None], device="cpu", shifts=0, split=True,
                                 segment=6, overlap=0.25, progress=False)[0].cpu().numpy()
        length = result.shape[-1]
        window = np.ones(length, dtype=np.float32)
        fade = min(overlap, length)
        if offset > 0:
            window[:fade] *= np.linspace(1e-5, 1, fade)
        if offset + length < total:
            window[-fade:] *= np.linspace(1, 1e-5, fade)
        accum[:, :, offset:offset + length] += result * window
        weights[offset:offset + length] += window
    accum /= np.maximum(weights, 1e-8)
    accum *= std
    accum += mean / len(model.sources)
    # Preserve the input mixture at unity gains; send residual to the 'other' group.
    accum[list(model.sources).index("other")] += mix - accum.sum(axis=0)
    tracks = []
    for name in STEMS:
        job.check()
        path = directory / f"{name}.wav"
        sf.write(path, accum[list(model.sources).index(name)].T, model.samplerate, subtype="FLOAT")
        tracks.append({"id": name, "label": LABELS[name], "file": path.name, "waveform": waveform(path)})
    job.report(96, "Сохранение дорожек…")
    settings = storage.load(project_id)["settings"]
    settings["semitones"], settings["tempo"] = 0, 1
    return storage.update(project_id, stems=tracks, settings=settings, render=None, audio_revision=time.time())


def render(job, project_id, semitones, tempo):
    import librosa
    directory = storage.project_dir(project_id)
    project = storage.load(project_id)
    sources = [track["id"] for track in project["stems"]] or ["original"]
    tag = f"p{int(semitones):+d}_t{int(round(tempo * 100)):03d}"
    target = directory / "renders" / tag
    target.mkdir(parents=True, exist_ok=True)
    rendered = {}
    for index, name in enumerate(sources):
        job.report(3 + 92 * index / len(sources), f"Транспонирование и темп · {LABELS[name]}")
        if semitones == 0 and tempo == 1:
            rendered[name] = f"{name}.wav"
            continue
        output = target / f"{name}.wav"
        if not output.exists():
            y = read(directory / f"{name}.wav")
            if semitones:
                y = librosa.effects.pitch_shift(y, sr=SR, n_steps=semitones)
            if tempo != 1:
                y = librosa.effects.time_stretch(y, rate=tempo)
            temporary = output.with_suffix(".tmp.wav")
            sf.write(temporary, y.T, SR, subtype="FLOAT")
            temporary.replace(output)
        rendered[name] = str(output.relative_to(directory))
    settings = storage.load(project_id)["settings"]
    settings.update(semitones=semitones, tempo=tempo)
    return storage.update(project_id, settings=settings, render=rendered, audio_revision=time.time())


def export_mix(job, project_id, gains, muted, fmt, start=0, end=0, original=False):
    project = storage.load(project_id)
    directory = storage.project_dir(project_id)
    sources = [track["id"] for track in project["stems"]] or ["original"]
    if original:
        sources = ["original"]
    render_files = project.get("render") or {}
    tempo = project["settings"]["tempo"] if not original else 1
    start_frame = int(start / tempo * SR)
    end_frame = int((end or project["duration"]) / tempo * SR)
    mix = None
    for index, name in enumerate(sources):
        job.report(5 + 65 * index / len(sources), f"Сведение · {LABELS[name]}")
        if name in muted:
            continue
        gain = float(gains.get(name, 1))
        path = directory / (render_files.get(name, f"{name}.wav") if not original else "original.wav")
        with sf.SoundFile(path) as file:
            file.seek(min(start_frame, len(file)))
            data = file.read(max(0, end_frame - start_frame), dtype="float32", always_2d=True)
        if mix is None:
            mix = np.zeros_like(data)
        length = min(len(mix), len(data))
        mix[:length] += data[:length] * gain
    if mix is None or not len(mix):
        raise ValueError("Включите хотя бы одну дорожку и выберите непустой фрагмент")
    # Only reduce gain when needed; never normalize quiet music upward.
    peak = float(np.max(np.abs(mix)))
    if peak > 0.98:
        mix *= 0.98 / peak
    export_dir = directory / "exports"
    export_dir.mkdir(exist_ok=True)
    suffix = uuid.uuid4().hex[:8]
    wav = export_dir / f"SongLab-mix-{suffix}.wav"
    sf.write(wav, mix, SR, subtype="PCM_24")
    job.report(85, "Сохранение минуса…")
    output = wav
    if fmt == "mp3":
        output = wav.with_suffix(".mp3")
        command(["-i", wav, "-codec:a", "libmp3lame", "-b:a", "320k", output])
        wav.unlink()
    return {"file": str(output.relative_to(directory)), "name": output.name,
            "peak_reduction_db": round(20 * math.log10(peak / 0.98), 2) if peak > 0.98 else 0}
