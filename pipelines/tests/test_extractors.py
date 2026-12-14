from datetime import date

import pytest

from pulse_pipelines.extractors import (
    GoogleAdsExtractor,
    MetaAdsExtractor,
    TikTokAdsExtractor,
    TransientExtractorError,
    extract_all_channels,
)


def test_deterministic_repeatability_and_matrix_coverage() -> None:
    target = date(2026, 12, 10)
    run1 = extract_all_channels(target, target)
    run2 = extract_all_channels(target, target)

    # 3 channels * 3 apps * 10 countries = 90 records per day
    assert len(run1) == 90
    assert run1 == run2
    assert all(r.spend_usd >= 0 and r.clicks <= r.impressions for r in run1)


def test_retry_recovers_from_transient_rate_limits() -> None:
    meta = MetaAdsExtractor(max_retries=3, base_delay_seconds=0.0, simulate_transient_failures=2)
    records = meta.extract_daily(date(2026, 12, 11))
    assert len(records) == 30


def test_retry_exhaustion_raises() -> None:
    tiktok = TikTokAdsExtractor(max_retries=1, base_delay_seconds=0.0, simulate_transient_failures=3)
    with pytest.raises(TransientExtractorError):
        tiktok.extract_daily(date(2026, 12, 11))


def test_google_ads_extractor_records() -> None:
    google = GoogleAdsExtractor()
    records = google.extract_daily(date(2026, 12, 12))
    assert len(records) == 30
    assert {r.channel for r in records} == {"google_ads"}
