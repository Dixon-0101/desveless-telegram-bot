import logging
import os
import subprocess
import tempfile

logger = logging.getLogger(__name__)


class MediaProcessingError(Exception):
    """Raised when ffprobe/ffmpeg cannot process the media file."""


class NoAudioStreamError(MediaProcessingError):
    """Raised when the media file has no audio track to transcribe."""


def _stream_types(file_path: str) -> set[str]:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
         "-of", "csv=p=0", file_path],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        detail = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "ffprobe failed"
        raise MediaProcessingError(detail)
    return {line.strip() for line in result.stdout.splitlines() if line.strip()}


def extract_audio(file_path: str) -> str:
    """Extract the first audio track as 16 kHz mono WAV and return its temp path."""
    fd, wav_path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    result = subprocess.run(
        ["ffmpeg", "-y", "-i", file_path, "-vn", "-sn", "-dn",
         "-map", "0:a:0", "-ar", "16000", "-ac", "1",
         "-c:a", "pcm_s16le", wav_path],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        try:
            os.remove(wav_path)
        except FileNotFoundError:
            pass
        detail = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "ffmpeg failed"
        raise MediaProcessingError(detail)
    return wav_path


def prepare_audio(file_path: str) -> str:
    """Return a path with transcribable audio.

    Audio-only files are returned as-is. Video files get their audio track
    extracted to a temporary 16 kHz mono WAV file.
    """
    streams = _stream_types(file_path)
    if "audio" not in streams:
        raise NoAudioStreamError("No audio stream found")
    if "video" not in streams:
        return file_path

    logger.info("Extrayendo audio del video (%s)", os.path.basename(file_path))
    return extract_audio(file_path)
