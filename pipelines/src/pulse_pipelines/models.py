from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

AppId = Literal["photo_pulse", "lingua_ai", "fit_mind"]
Channel = Literal["meta_ads", "tiktok_ads", "google_ads", "organic"]
PaidChannel = Literal["meta_ads", "tiktok_ads", "google_ads"]
Platform = Literal["ios", "android", "web"]


class AdSpendRecord(BaseModel):
    """Daily marketing campaign performance metric."""

    spend_date: date
    app_id: AppId
    channel: PaidChannel
    campaign_id: str = Field(min_length=1)
    country_code: str = Field(min_length=2, max_length=2)
    spend_usd: float = Field(ge=0.0)
    impressions: int = Field(ge=0)
    clicks: int = Field(ge=0)


class AppEventRecord(BaseModel):
    """Raw mobile application event with client and server timestamps."""

    event_id: str = Field(min_length=1)
    app_id: AppId
    user_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    event_name: str = Field(min_length=1)
    event_ts: datetime
    received_ts: datetime
    country_code: str = Field(min_length=2, max_length=2)
    platform: Platform
    channel: Channel
    campaign_id: str | None = None
    click_ts: datetime | None = None


class SubscriptionRecord(BaseModel):
    """IAP subscription lifecycle receipt event."""

    transaction_id: str = Field(min_length=1)
    original_transaction_id: str = Field(min_length=1)
    app_id: AppId
    user_id: str = Field(min_length=1)
    store: Literal["apple", "google"]
    event_type: Literal["trial_started", "converted", "renewed", "cancelled", "refunded"]
    gross_amount_usd: float = Field(ge=0.0)
    store_fee_pct: float = Field(ge=0.0, le=0.5)
    event_ts: datetime


class QualityCheckResult(BaseModel):
    """Structured outcome of a single warehouse quality or reconciliation check."""

    check_name: str
    passed: bool
    observed_value: float
    details: str
