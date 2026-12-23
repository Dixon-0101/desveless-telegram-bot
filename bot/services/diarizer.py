import asyncio
import logging
import os
import subprocess
import tempfile
import numpy as np

logger = logging.getLogger(__name__)

# Máximo de frames que se pasan a KMeans — limita RAM en audios largos
_MAX_CLUSTER_FRAMES = 10_000


async def diarize(file_path: str, num_speakers: int = 2) -> list[dict]:
    return await asyncio.get_running_loop().run_in_executor(None, _diarize_sync, file_path, num_speakers)


def _to_wav(file_path: str) -> str:
    wav = tempfile.mktemp(suffix=".wav")
    subprocess.run(
        # 8kHz es suficiente para identificar hablantes y usa la mitad de RAM que 16kHz
        ["ffmpeg", "-y", "-i", file_path, "-ar", "8000", "-ac", "1", wav],
        check=True,
        capture_output=True,
    )
    return wav


def _log_mem(tag: str) -> None:
    try:
        import psutil
        proc = psutil.Process()
        rss_mb = proc.memory_info().rss / 1024 / 1024
        avail_mb = psutil.virtual_memory().available / 1024 / 1024
        logger.info("[MEM] %s → proceso=%.0f MB  disponible=%.0f MB", tag, rss_mb, avail_mb)
    except ImportError:
        pass


def _diarize_sync(file_path: str, num_speakers: int) -> list[dict]:
    import librosa
    from sklearn.cluster import KMeans
    from sklearn.preprocessing import StandardScaler

    _log_mem("inicio diarización")
    wav_path = _to_wav(file_path)
    _log_mem("después de ffmpeg")
    try:
        # sr=None para usar el 8kHz ya establecido por ffmpeg; evita re-resamplear
        y, sr = librosa.load(wav_path, sr=None, mono=True)
    finally:
        os.remove(wav_path)

    _log_mem("después de librosa.load")
    hop_length = 512
    mfccs = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13, hop_length=hop_length)
    del y  # liberar el array de audio antes de KMeans
    n_frames = mfccs.shape[1]

    scaler = StandardScaler()
    X_all = scaler.fit_transform(mfccs.T)  # (n_frames, 13)
    del mfccs

    # Para audios largos, submuestrear frames antes de KMeans
    step = max(1, n_frames // _MAX_CLUSTER_FRAMES)
    X_sub = X_all[::step]

    _log_mem("antes de KMeans")
    actual_speakers = _detect_speakers(X_sub, max_speakers=num_speakers)
    logger.info(
        "Diarización: %d hablantes detectados | frames totales=%d muestra=%d step=%d",
        actual_speakers, n_frames, len(X_sub), step,
    )

    if actual_speakers == 1:
        labels = np.zeros(n_frames, dtype=int)
    else:
        km = KMeans(n_clusters=actual_speakers, random_state=42, n_init=10)
        km.fit(X_sub)          # ajustar en la muestra
        labels = km.predict(X_all)  # predecir en todos los frames
    _log_mem("después de KMeans")

    frame_sec = hop_length / sr
    segments = []
    current = labels[0]
    start = 0.0

    for i, label in enumerate(labels[1:], start=1):
        if label != current:
            segments.append({"start": start, "end": i * frame_sec, "speaker": f"SPEAKER_{current:02d}"})
            current = label
            start = i * frame_sec

    segments.append({"start": start, "end": n_frames * frame_sec, "speaker": f"SPEAKER_{current:02d}"})
    return segments


def _detect_speakers(X: np.ndarray, max_speakers: int, threshold: float = 0.15) -> int:
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score

    best_k = 1
    best_score = -1.0

    for k in range(2, max_speakers + 1):
        labels = KMeans(n_clusters=k, random_state=42, n_init=10).fit_predict(X)
        score = silhouette_score(X, labels, sample_size=min(2000, len(X)))
        logger.debug("k=%d silhouette=%.3f", k, score)
        if score > best_score + threshold:
            best_score = score
            best_k = k

    return best_k


def _fmt_time(seconds: float) -> str:
    h, r = divmod(int(seconds), 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def merge_speakers(transcription_segments: list[dict], diarization_segments: list[dict]) -> str:
    labeled = []
    for tseg in transcription_segments:
        t_mid = (tseg["start"] + tseg["end"]) / 2
        speaker = "Hablante ?"
        for dseg in diarization_segments:
            if dseg["start"] <= t_mid <= dseg["end"]:
                idx = int(dseg["speaker"].split("_")[-1]) + 1
                speaker = f"Hablante {idx}"
                break
        labeled.append({"speaker": speaker, "text": tseg["text"], "start": tseg["start"]})

    lines = []
    prev_speaker = None
    buffer = []
    seg_start = 0.0

    for seg in labeled:
        if seg["speaker"] != prev_speaker:
            if buffer:
                lines.append(f"`{_fmt_time(seg_start)}` *{prev_speaker}:* {' '.join(buffer)}")
            prev_speaker = seg["speaker"]
            buffer = [seg["text"]]
            seg_start = seg["start"]
        else:
            buffer.append(seg["text"])
    if buffer:
        lines.append(f"`{_fmt_time(seg_start)}` *{prev_speaker}:* {' '.join(buffer)}")

    return "\n\n".join(lines)
