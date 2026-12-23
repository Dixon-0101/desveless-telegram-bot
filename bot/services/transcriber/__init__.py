from services.transcriber.base import TranscriberBase

_cache: dict = {}


def _get_transcriber(backend: str) -> TranscriberBase:
    if backend not in _cache:
        if backend == "groq":
            from services.transcriber.groq_transcriber import GroqTranscriber
            _cache[backend] = GroqTranscriber()
        elif backend == "assemblyai":
            from services.transcriber.assemblyai_transcriber import AssemblyAITranscriber
            _cache[backend] = AssemblyAITranscriber()
        else:
            raise ValueError(f"Backend desconocido: '{backend}'. Opciones: groq, assemblyai")
    return _cache[backend]


async def transcribe_audio_long(file_path: str, backend: str) -> str:
    return await _get_transcriber(backend).transcribe_long(file_path)


async def transcribe_with_segments_long(file_path: str, backend: str) -> list[dict]:
    return await _get_transcriber(backend).transcribe_with_segments_long(file_path)


def transcriber_supports_diarization(backend: str) -> bool:
    return _get_transcriber(backend).supports_diarization()


async def transcribe_with_diarization_long(file_path: str, backend: str, num_speakers: int | None = None) -> str:
    return await _get_transcriber(backend).transcribe_with_diarization_long(file_path, num_speakers)
