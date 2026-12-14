from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
import time
from typing import Callable, TypeVar

from pulse_pipelines.models import AdSpendRecord

T = TypeVar("T")


class TransientExtractorError(RuntimeError):
    """Raised on transient rate-limit (HTTP 429) or upstream 5xx responses."""


class BaseExtractor(ABC):
    """Abstract base extractor with deterministic exponential backoff retries."""

    channel_name: str

    def __init__(self, max_retries: int = 3, base_delay_seconds: float = 0.25) -> None:
        self.max_retries = max_retries
        self.base_delay_seconds = base_delay_seconds

    def fetch_with_retry(self, fn: Callable[[], T]) -> T:
        """Execute `fn` with exponential backoff on `TransientExtractorError`."""
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                return fn()
            except TransientExtractorError as exc:
                last_error = exc
                if attempt == self.max_retries:
                    break
                delay = self.base_delay_seconds * (2**attempt)
                if delay > 0:
                    time.sleep(delay)
        assert last_error is not None
        raise last_error

    @abstractmethod
    def extract_daily(self, target_date: date) -> list[AdSpendRecord]:
        """Extract validated ad-spend records for a single UTC date."""
