import math
import os
import subprocess
import tempfile

CHUNK_SECONDS = 600  # 10 minutos por fragmento


def get_duration(file_path: str) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", file_path],
        capture_output=True, text=True, check=True,
    )
    return float(result.stdout.strip())


def split_audio(file_path: str, chunk_seconds: int = CHUNK_SECONDS) -> list[tuple[str, float]]:
    """Divide el audio en fragmentos WAV. Retorna lista de (ruta, offset_segundos)."""
    duration = get_duration(file_path)
    n = math.ceil(duration / chunk_seconds)

    chunks = []
    for i in range(n):
        offset = i * chunk_seconds
        fd, wav = tempfile.mkstemp(suffix=f"_chunk{i}.wav")
        os.close(fd)
        subprocess.run(
            ["ffmpeg", "-y", "-i", file_path,
             "-ss", str(offset), "-t", str(chunk_seconds),
             "-ar", "16000", "-ac", "1", wav],
            check=True, capture_output=True,
        )
        chunks.append((wav, float(offset)))

    return chunks


def cleanup_chunks(chunks: list[tuple[str, float]], original_path: str) -> None:
    for path, _ in chunks:
        if path != original_path and os.path.exists(path):
            os.remove(path)
