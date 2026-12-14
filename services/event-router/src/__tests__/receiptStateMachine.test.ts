import { describe, expect, it } from "vitest";
import { ReceiptStateMachine } from "../services/receiptStateMachine.js";
import { IapReceiptEvent } from "../types/events.js";

function makeReceipt(overrides: Partial<IapReceiptEvent> = {}): IapReceiptEvent {
  return {
    transaction_id: "txn_1",
    original_transaction_id: "orig_1",
    app_id: "photo_pulse",
    user_id: "user_1",
    store: "apple",
    event_type: "trial_started",
    gross_amount_usd: 9.99,
    store_fee_pct: 0.3,
    event_ts: "2026-12-01T10:00:00Z",
    ...overrides,
  };
}

describe("ReceiptStateMachine", () => {
  it("tracks trial -> converted -> renewed -> refunded and nets revenue to zero", () => {
    const sm = new ReceiptStateMachine();

    const trial = sm.apply(makeReceipt({ transaction_id: "t1", event_type: "trial_started", gross_amount_usd: 0 }));
    expect(trial.accepted).toBe(true);
    expect(trial.snapshot?.state).toBe("trial");
    expect(trial.netDeltaUsd).toBe(0);

    const conv = sm.apply(
      makeReceipt({
        transaction_id: "t2",
        event_type: "converted",
        gross_amount_usd: 10,
        store_fee_pct: 0.3,
        event_ts: "2026-12-04T10:00:00Z",
      }),
    );
    expect(conv.accepted).toBe(true);
    expect(conv.snapshot?.state).toBe("active");
    expect(conv.snapshot?.net_revenue_usd).toBe(7);

    const ren = sm.apply(
      makeReceipt({
        transaction_id: "t3",
        event_type: "renewed",
        gross_amount_usd: 10,
        store_fee_pct: 0.3,
        event_ts: "2026-12-11T10:00:00Z",
      }),
    );
    expect(ren.snapshot?.net_revenue_usd).toBe(14);

    const ref1 = sm.apply(
      makeReceipt({
        transaction_id: "t4",
        event_type: "refunded",
        gross_amount_usd: 20,
        store_fee_pct: 0.3,
        event_ts: "2026-12-12T10:00:00Z",
      }),
    );
    expect(ref1.accepted).toBe(true);
    expect(ref1.snapshot?.state).toBe("refunded");
    expect(ref1.snapshot?.net_revenue_usd).toBe(0);
  });

  it("handles duplicate transaction_id idempotently with zero revenue delta", () => {
    const sm = new ReceiptStateMachine();
    const r = makeReceipt({ transaction_id: "dup_txn", event_type: "converted", gross_amount_usd: 10, store_fee_pct: 0.15 });

    const first = sm.apply(r);
    const second = sm.apply(r);

    expect(first.idempotentDuplicate).toBe(false);
    expect(first.netDeltaUsd).toBe(8.5);
    expect(second.accepted).toBe(true);
    expect(second.idempotentDuplicate).toBe(true);
    expect(second.netDeltaUsd).toBe(0);
    expect(sm.getSnapshot("orig_1")?.net_revenue_usd).toBe(8.5);
  });

  it("does not regress state on out-of-order late receipt", () => {
    const sm = new ReceiptStateMachine();
    sm.apply(makeReceipt({ transaction_id: "t1", event_type: "trial_started", event_ts: "2026-12-01T10:00:00Z" }));
    sm.apply(
      makeReceipt({
        transaction_id: "t2",
        event_type: "converted",
        gross_amount_usd: 10,
        store_fee_pct: 0.3,
        event_ts: "2026-12-05T10:00:00Z",
      }),
    );

    const lateGrace = sm.apply(
      makeReceipt({
        transaction_id: "t_late",
        event_type: "grace_period",
        gross_amount_usd: 0,
        event_ts: "2026-12-03T10:00:00Z",
      }),
    );

    expect(lateGrace.accepted).toBe(true);
    expect(lateGrace.ignoredOutOfOrder).toBe(true);
    expect(sm.getSnapshot("orig_1")?.state).toBe("active");
  });

  it("rejects invalid transition from refunded to active", () => {
    const sm = new ReceiptStateMachine();
    sm.apply(makeReceipt({ transaction_id: "t1", event_type: "converted", gross_amount_usd: 10, store_fee_pct: 0.3 }));
    sm.apply(
      makeReceipt({
        transaction_id: "t2",
        event_type: "refunded",
        gross_amount_usd: 10,
        store_fee_pct: 0.3,
        event_ts: "2026-12-02T10:00:00Z",
      }),
    );

    const invalid = sm.apply(
      makeReceipt({
        transaction_id: "t3",
        event_type: "renewed",
        gross_amount_usd: 10,
        store_fee_pct: 0.3,
        event_ts: "2026-12-03T10:00:00Z",
      }),
    );

    expect(invalid.accepted).toBe(false);
    expect(invalid.reason).toContain("Invalid transition");
  });
});
