from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
import random

from pulse_pipelines.extractors.marketing_ads import APPS, COUNTRIES
from pulse_pipelines.models import AppEventRecord, AppId, Channel, Platform, SubscriptionRecord

CHANNELS: tuple[Channel, ...] = ("meta_ads", "tiktok_ads", "google_ads", "organic")
CHANNEL_WEIGHTS: tuple[float, ...] = (0.34, 0.26, 0.24, 0.16)
PLATFORMS: tuple[Platform, ...] = ("ios", "android", "web")
PLATFORM_WEIGHTS: tuple[float, ...] = (0.62, 0.31, 0.07)

APP_PRICES: dict[AppId, float] = {
    "photo_pulse": 9.99,
    "lingua_ai": 14.99,
    "fit_mind": 12.99,
}


def generate_synthetic_mobile_data(
    start_date: date,
    end_date: date,
    num_users: int = 2000,
    seed: int = 42,
) -> tuple[list[AppEventRecord], list[SubscriptionRecord]]:
    """
    Generate realistic consumer-AI mobile app events and IAP receipts including
    intentional production anomalies (~4% duplicate events, ~3% late-arriving offline
    events delayed 1-3 days, ~5% refunds, and minor clock skew) so downstream
    deduplication, lookback windows, and reconciliation checks are exercised end to end.
    """
    if end_date < start_date:
        raise ValueError("end_date must be >= start_date")

    span_days = (end_date - start_date).days + 1
    events: list[AppEventRecord] = []
    subscriptions: list[SubscriptionRecord] = []

    for idx in range(num_users):
        user_seed = int(
            hashlib.sha256(f"{seed}:{start_date.isoformat()}:{idx}".encode("utf-8")).hexdigest()[:16],
            16,
        )
        rng = random.Random(user_seed)

        app_id: AppId = rng.choice(APPS)
        country = rng.choice(COUNTRIES)
        platform: Platform = rng.choices(PLATFORMS, weights=PLATFORM_WEIGHTS, k=1)[0]
        channel: Channel = rng.choices(CHANNELS, weights=CHANNEL_WEIGHTS, k=1)[0]

        cohort_offset = rng.randint(0, max(0, span_days - 1))
        install_day = start_date + timedelta(days=cohort_offset)
        install_dt = datetime(
            install_day.year,
            install_day.month,
            install_day.day,
            rng.randint(0, 23),
            rng.randint(0, 59),
            rng.randint(0, 59),
            tzinfo=timezone.utc,
        )
        user_id = f"usr_{start_date.strftime('%Y%m%d')}_{idx:06d}"
        campaign_id = None if channel == "organic" else f"{channel}_{app_id}_{country.lower()}_acq"
        click_ts = (
            install_dt - timedelta(hours=rng.randint(1, 96)) if channel != "organic" else None
        )

        def _append_event(event_name: str, ev_dt: datetime, sess_num: int) -> None:
            late_roll = rng.random()
            if late_roll < 0.03:
                # 3% late-arriving offline mobile event (1-3 days delayed, capped only naturally)
                delay = timedelta(days=rng.randint(1, 3), minutes=rng.randint(5, 180))
            elif late_roll < 0.08:
                # Minor clock skew
                delay = timedelta(seconds=rng.randint(-120, 600))
            else:
                delay = timedelta(seconds=rng.randint(1, 35))

            ev = AppEventRecord(
                event_id=f"evt_{user_id}_{sess_num}_{event_name}_{int(ev_dt.timestamp())}",
                app_id=app_id,
                user_id=user_id,
                session_id=f"sess_{user_id}_{sess_num}",
                event_name=event_name,
                event_ts=ev_dt,
                received_ts=ev_dt + delay,
                country_code=country,
                platform=platform,
                channel=channel,
                campaign_id=campaign_id,
                click_ts=click_ts,
            )
            events.append(ev)
            # ~4% exact at-least-once delivery duplicates
            if rng.random() < 0.04:
                events.append(
                    ev.model_copy(update={"received_ts": ev.received_ts + timedelta(seconds=2)})
                )

        _append_event("app_installed", install_dt, 0)

        if rng.random() < 0.84:
            _append_event("onboarding_completed", install_dt + timedelta(minutes=rng.randint(2, 12)), 0)
            if rng.random() < 0.68:
                paywall_dt = install_dt + timedelta(minutes=rng.randint(14, 25))
                _append_event("paywall_viewed", paywall_dt, 0)

                if rng.random() < 0.36:
                    trial_dt = paywall_dt + timedelta(minutes=2)
                    _append_event("trial_started", trial_dt, 0)
                    orig_txn = f"orig_{user_id}"
                    store = "apple" if platform in ("ios", "web") else "google"
                    fee = 0.30 if store == "apple" else 0.15
                    price = APP_PRICES[app_id]

                    subscriptions.append(
                        SubscriptionRecord(
                            transaction_id=f"txn_{user_id}_trial",
                            original_transaction_id=orig_txn,
                            app_id=app_id,
                            user_id=user_id,
                            store=store,
                            event_type="trial_started",
                            gross_amount_usd=0.0,
                            store_fee_pct=fee,
                            event_ts=trial_dt,
                        )
                    )

                    if rng.random() < 0.48:
                        conv_dt = min(
                            trial_dt + timedelta(days=3),
                            datetime(end_date.year, end_date.month, end_date.day, 23, 55, tzinfo=timezone.utc),
                        )
                        if conv_dt >= trial_dt:
                            _append_event("subscription_converted", conv_dt, 1)
                            subscriptions.append(
                                SubscriptionRecord(
                                    transaction_id=f"txn_{user_id}_conv",
                                    original_transaction_id=orig_txn,
                                    app_id=app_id,
                                    user_id=user_id,
                                    store=store,
                                    event_type="converted",
                                    gross_amount_usd=price,
                                    store_fee_pct=fee,
                                    event_ts=conv_dt,
                                )
                            )
                            if rng.random() < 0.05:
                                refund_dt = min(
                                    conv_dt + timedelta(days=1),
                                    datetime(end_date.year, end_date.month, end_date.day, 23, 59, tzinfo=timezone.utc),
                                )
                                subscriptions.append(
                                    SubscriptionRecord(
                                        transaction_id=f"txn_{user_id}_refund",
                                        original_transaction_id=orig_txn,
                                        app_id=app_id,
                                        user_id=user_id,
                                        store=store,
                                        event_type="refunded",
                                        gross_amount_usd=price,
                                        store_fee_pct=fee,
                                        event_ts=refund_dt,
                                    )
                                )

        # Retention sessions on D1, D7, D14, D30 when inside [start_date, end_date]
        for day_offset, prob in ((1, 0.42), (7, 0.24), (14, 0.16), (30, 0.11)):
            target_day = install_day + timedelta(days=day_offset)
            if target_day <= end_date and rng.random() < prob:
                sess_dt = datetime(
                    target_day.year,
                    target_day.month,
                    target_day.day,
                    rng.randint(8, 22),
                    rng.randint(0, 59),
                    tzinfo=timezone.utc,
                )
                _append_event("ai_generation_completed", sess_dt, day_offset)
                if rng.random() < 0.55:
                    _append_event("feature_shared", sess_dt + timedelta(minutes=4), day_offset)

    return events, subscriptions
