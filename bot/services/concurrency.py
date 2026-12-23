import asyncio

_active:  int = 0
_waiting: int = 0
_cond: asyncio.Condition | None = None


def _get_cond() -> asyncio.Condition:
    global _cond
    if _cond is None:
        _cond = asyncio.Condition()
    return _cond


def active() -> int:
    return _active


def queued() -> int:
    return _waiting


class TranscriptionSlot:
    """Limita las transcripciones concurrentes según el límite guardado en BD."""

    def __init__(self) -> None:
        self.waited = False

    async def __aenter__(self) -> "TranscriptionSlot":
        global _active, _waiting
        from db.config import get_config
        cfg   = await get_config()
        limit = int(cfg.get("max_concurrent_transcriptions", 3))

        cond = _get_cond()
        async with cond:
            if _active >= limit:
                self.waited = True
                _waiting += 1
                while _active >= limit:
                    await cond.wait()
                    cfg   = await get_config()
                    limit = int(cfg.get("max_concurrent_transcriptions", 3))
                _waiting -= 1
            _active += 1
        return self

    async def __aexit__(self, *_) -> None:
        global _active
        cond = _get_cond()
        async with cond:
            _active -= 1
            cond.notify_all()
