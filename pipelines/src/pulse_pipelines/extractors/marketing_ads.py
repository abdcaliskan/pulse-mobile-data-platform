from __future__ import annotations

from datetime import date
import hashlib
import random

from pulse_pipelines.extractors.base import BaseExtractor, TransientExtractorError
from pulse_pipelines.models import AdSpendRecord, AppId, PaidChannel

APPS: tuple[AppId, ...] = ("photo_pulse", "lingua_ai", "fit_mind")
COUNTRIES: tuple[str, ...] = ("US", "GB", "DE", "ES", "FR", "TR", "BR", "JP", "CA", "AU")

COUNTRY_WEIGHTS: dict[str, float] = {
    "US": 2.4,
    "GB": 1.3,
    "DE": 1.25,
    "ES": 0.9,
    "FR": 1.0,
    "TR": 0.75,
    "BR": 0.85,
    "JP": 1.15,
    "CA": 1.05,
    "AU": 0.95,
}


class DeterministicAdsExtractor(BaseExtractor):
    """
    Deterministic multi-market marketing spend extractor simulating Meta, TikTok,
    and Google Ads APIs with retryable transient rate-limit handling.
    """

    def __init__(
        self,
        channel: PaidChannel,
        base_daily_budget_usd: float,
        max_retries: int = 3,
        base_delay_seconds: float = 0.05,
        simulate_transient_failures: int = 0,
    ) -> None:
        super().__init__(max_retries=max_retries, base_delay_seconds=base_delay_seconds)
        self.channel_name = channel
        self.channel: PaidChannel = channel
        self.base_daily_budget_usd = base_daily_budget_usd
        self._remaining_failures = simulate_transient_failures

    def extract_daily(self, target_date: date) -> list[AdSpendRecord]:
        def _pull() -> list[AdSpendRecord]:
            if self._remaining_failures > 0:
                self._remaining_failures -= 1
                raise TransientExtractorError(f"{self.channel} HTTP 429 rate limit")

            seed_bytes = f"{self.channel}:{target_date.isoformat()}".encode("utf-8")
            seed = int(hashlib.sha256(seed_bytes).hexdigest()[:16], 16)
            rng = random.Random(seed)

            records: list[AdSpendRecord] = []
            for app_id in APPS:
                app_multiplier = 1.25 if app_id == "photo_pulse" else (1.0 if app_id == "lingua_ai" else 0.85)
                for country in COUNTRIES:
                    weight = COUNTRY_WEIGHTS[country]
                    noise = rng.uniform(0.85, 1.18)
                    spend = round(self.base_daily_budget_usd * app_multiplier * weight * noise, 2)
                    cpm = rng.uniform(5.5, 16.0)
                    impressions = max(100, int((spend / cpm) * 1000))
                    ctr = rng.uniform(0.011, 0.032)
                    clicks = max(1, int(impressions * ctr))
                    records.append(
                        AdSpendRecord(
                            spend_date=target_date,
                            app_id=app_id,
                            channel=self.channel,
                            campaign_id=f"{self.channel}_{app_id}_{country.lower()}_acq",
                            country_code=country,
                            spend_usd=spend,
                            impressions=impressions,
                            clicks=clicks,
                        )
                    )
            return records

        return self.fetch_with_retry(_pull)


class MetaAdsExtractor(DeterministicAdsExtractor):
    def __init__(self, **kwargs: object) -> None:
        super().__init__(channel="meta_ads", base_daily_budget_usd=420.0, **kwargs)  # type: ignore[arg-type]


class TikTokAdsExtractor(DeterministicAdsExtractor):
    def __init__(self, **kwargs: object) -> None:
        super().__init__(channel="tiktok_ads", base_daily_budget_usd=310.0, **kwargs)  # type: ignore[arg-type]


class GoogleAdsExtractor(DeterministicAdsExtractor):
    def __init__(self, **kwargs: object) -> None:
        super().__init__(channel="google_ads", base_daily_budget_usd=360.0, **kwargs)  # type: ignore[arg-type]


def extract_all_channels(start_date: date, end_date: date) -> list[AdSpendRecord]:
    """Extract unified marketing spend across Meta, TikTok, and Google Ads."""
    extractors: list[BaseExtractor] = [
        MetaAdsExtractor(),
        TikTokAdsExtractor(),
        GoogleAdsExtractor(),
    ]
    all_records: list[AdSpendRecord] = []
    cur = start_date
    while cur <= end_date:
        for extractor in extractors:
            all_records.extend(extractor.extract_daily(cur))
        cur = date.fromordinal(cur.toordinal() + 1)
    return all_records
