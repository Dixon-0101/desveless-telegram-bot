import logging
import os
import re
import shutil
import tempfile

import yt_dlp

logger = logging.getLogger(__name__)

_TIKTOK_URL_RE = re.compile(r"^https?://(?:[a-z0-9-]+\.)*tiktok\.com(?:/|$)", re.IGNORECASE)
_YOUTUBE_URL_RE = re.compile(
    r"^https?://(?:[a-z0-9-]+\.)*(?:youtube\.com|youtu\.be)(?:/|$)", re.IGNORECASE
)

_DEFAULT_COOKIES_FILE = "/app/cookies/youtube.txt"


def _cookies_file() -> str | None:
    path = os.environ.get("YTDLP_COOKIES_FILE") or _DEFAULT_COOKIES_FILE
    if path and os.path.isfile(path):
        return path
    return None


class VideoDownloadError(Exception):
    """Raised when yt-dlp cannot extract or download a supported video."""


def _platform(url: str) -> str | None:
    if _TIKTOK_URL_RE.match(url):
        return "TikTok"
    if _YOUTUBE_URL_RE.match(url):
        return "YouTube"
    return None


def is_supported_video_url(url: str) -> bool:
    return _platform(url) is not None


def platform_name(url: str) -> str:
    return _platform(url) or "video"


def download_audio(url: str) -> str:
    """Download a TikTok/YouTube video's audio with yt-dlp and return its temp path."""
    tmp_dir = tempfile.mkdtemp(prefix="video_")
    options = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
        "cachedir": False,
        "format": "bestaudio/best",
        "outtmpl": os.path.join(tmp_dir, "media.%(ext)s"),
    }
    cookies = _cookies_file()
    if cookies:
        options["cookiefile"] = cookies

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=True)
            if not info:
                raise VideoDownloadError("yt-dlp returned no video info")

            requested = info.get("requested_downloads") or []
            downloaded = requested[0].get("filepath") if requested else None
            if not downloaded:
                downloaded = ydl.prepare_filename(info)

            if not downloaded or not os.path.exists(downloaded):
                candidates = [
                    os.path.join(tmp_dir, name)
                    for name in os.listdir(tmp_dir)
                    if os.path.isfile(os.path.join(tmp_dir, name))
                ]
                if not candidates:
                    raise VideoDownloadError("yt-dlp did not produce a file")
                downloaded = candidates[0]

            ext = os.path.splitext(downloaded)[1] or ".mp3"
            fd, final_path = tempfile.mkstemp(prefix="video_", suffix=ext)
            os.close(fd)
            try:
                shutil.move(downloaded, final_path)
            except Exception:
                os.remove(final_path)
                raise
            return final_path
    except VideoDownloadError:
        raise
    except Exception as e:
        logger.warning("Error descargando video %s: %s", url, e)
        raise VideoDownloadError(str(e)) from e
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
