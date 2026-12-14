import { describe, expect, it } from "vitest";
import { EventRouter } from "../services/eventRouter.js";

describe("EventRouter", () => {
  const validEvent = {
    event_id: "evt_001",
    app_id: "lingua_ai",
    user_id: "usr_42",
    session_id: "sess_9",
    event_name: "paywall_viewed",
    event_ts: "2026-12-10T12:00:00Z",
    received_ts: "2026-12-10T12:00:05Z",
    country_code: "DE",
    platform: "ios",
    channel: "meta_ads",
  };

  it("accepts valid events and suppresses duplicates", () => {
    const router = new EventRouter();

    const first = router.ingestEvent(validEvent, 1_000);
    const dup = router.ingestEvent(validEvent, 2_000);

    expect(first.status).toBe("accepted");
    expect(first.clockSkewFlagged).toBe(false);
    expect(dup.status).toBe("duplicate");
    expect(router.getMetrics().ingested).toBe(1);
    expect(router.getMetrics().deduplicated).toBe(1);
    expect(router.getAcceptedEvents()).toHaveLength(1);
  });

  it("routes malformed payloads to DLQ with structured errors", () => {
    const router = new EventRouter();
    const outcome = router.ingestEvent({
      event_id: "",
      app_id: "unknown_app",
      country_code: "DEU",
    });

    expect(outcome.status).toBe("dlq");
    expect(outcome.dlqRecord?.errors.length).toBeGreaterThan(0);
    expect(router.getMetrics().dlq).toBe(1);
    expect(router.getDeadLetterQueue()).toHaveLength(1);
  });

  it("flags clock-skewed / late-arriving mobile events without dropping them", () => {
    const router = new EventRouter();
    const lateOutcome = router.ingestEvent({
      ...validEvent,
      event_id: "evt_late",
      event_ts: "2026-12-08T12:00:00Z",
      received_ts: "2026-12-10T12:00:00Z",
    });

    expect(lateOutcome.status).toBe("accepted");
    expect(lateOutcome.clockSkewFlagged).toBe(true);
    expect(router.getMetrics().clockSkewFlagged).toBe(1);
  });
});
