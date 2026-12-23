import logging
import os
import re
import shutil
import tempfile

import yt_dlp

logger = logging.getLogger(__name__)

_TIKTOK_URL_RE = re.compile(r"^https?://(?:[a-z0-9-]+\.)*tiktok\.com(?:/|$)", re.IGNORECASE)


class TikTokDownloadError(Exception):
    """Raised when yt-dlp cannot extract or download a TikTok video."""


def is_tiktok_url(url: str) -> bool:
    return bool(_TIKTOK_URL_RE.match(url))


def download_audio(url: str) -> str:
    """Download a TikTok video's audio with yt-dlp and return its temp path."""
    tmp_dir = tempfile.mkdtemp(prefix="tiktok_")
    options = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
        "cachedir": False,
        "format": "bestaudio/best",
        "outtmpl": os.path.join(tmp_dir, "media.%(ext)s"),
    }

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=True)
            if not info:
                raise TikTokDownloadError("yt-dlp returned no video info")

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
                    raise TikTokDownloadError("yt-dlp did not produce a file")
                downloaded = candidates[0]

            ext = os.path.splitext(downloaded)[1] or ".mp3"
            fd, final_path = tempfile.mkstemp(prefix="tiktok_", suffix=ext)
            os.close(fd)
            try:
                shutil.move(downloaded, final_path)
            except Exception:
                os.remove(final_path)
                raise
            return final_path
    except TikTokDownloadError:
        raise
    except Exception as e:
        logger.warning("Error descargando TikTok %s: %s", url, e)
        raise TikTokDownloadError(str(e)) from e
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
