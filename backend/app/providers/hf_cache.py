from __future__ import annotations

import threading
from dataclasses import dataclass
from functools import lru_cache
from typing import Any


@dataclass
class CachedPipeline:
    pipeline: Any
    lock: threading.Lock

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        # Transformers pipelines are heavyweight and not guaranteed thread-safe.
        with self.lock:
            return self.pipeline(*args, **kwargs)


@lru_cache(maxsize=4)
def get_asr_pipeline(model_id: str) -> CachedPipeline:
    import torch
    from transformers import pipeline

    device = 0 if torch.cuda.is_available() else -1
    return CachedPipeline(
        pipeline=pipeline(
            "automatic-speech-recognition",
            model=model_id,
            device=device,
        ),
        lock=threading.Lock(),
    )


@lru_cache(maxsize=4)
def get_text_generation_pipeline(model_id: str) -> CachedPipeline:
    from transformers import pipeline

    return CachedPipeline(
        pipeline=pipeline(
            "text-generation",
            model=model_id,
            device_map="auto",
            torch_dtype="auto",
        ),
        lock=threading.Lock(),
    )
