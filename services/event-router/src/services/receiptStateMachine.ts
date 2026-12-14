import {
  IapReceiptEvent,
  ReceiptEventType,
  SubscriptionState,
} from "../types/events.js";

const EVENT_TO_STATE: Record<ReceiptEventType, SubscriptionState> = {
  trial_started: "trial",
  converted: "active",
  renewed: "active",
  billing_retry: "billing_retry",
  grace_period: "grace_period",
  cancelled: "cancelled",
  refunded: "refunded",
};

const ALLOWED_TRANSITIONS: Record<SubscriptionState | "initial", Set<SubscriptionState>> = {
  initial: new Set(["trial", "active"]),
  trial: new Set(["active", "cancelled", "grace_period", "billing_retry", "refunded"]),
  active: new Set(["active", "grace_period", "billing_retry", "cancelled", "refunded"]),
  grace_period: new Set(["active", "billing_retry", "cancelled", "refunded"]),
  billing_retry: new Set(["active", "grace_period", "cancelled", "refunded"]),
  cancelled: new Set(["active", "refunded"]),
  refunded: new Set([]),
};

export interface SubscriptionSnapshot {
  original_transaction_id: string;
  app_id: string;
  user_id: string;
  state: SubscriptionState;
  last_event_ts: number;
  net_revenue_usd: number;
  processed_transactions: Set<string>;
}

export interface ReceiptApplyResult {
  accepted: boolean;
  idempotentDuplicate: boolean;
  ignoredOutOfOrder: boolean;
  reason?: string;
  snapshot?: SubscriptionSnapshot;
  netDeltaUsd: number;
}

/**
 * Deterministic IAP subscription state machine for Apple App Store and Google Play
 * server notifications. Enforces idempotency, transition guards, out-of-order
 * timestamp ordering, and net revenue reversal on refunds.
 */
export class ReceiptStateMachine {
  private readonly subscriptions = new Map<string, SubscriptionSnapshot>();
  private readonly seenTransactions = new Set<string>();

  apply(receipt: IapReceiptEvent): ReceiptApplyResult {
    if (this.seenTransactions.has(receipt.transaction_id)) {
      const existing = this.subscriptions.get(receipt.original_transaction_id);
      return {
        accepted: true,
        idempotentDuplicate: true,
        ignoredOutOfOrder: false,
        snapshot: existing,
        netDeltaUsd: 0,
      };
    }

    const eventTsMs = Date.parse(receipt.event_ts);
    const existing = this.subscriptions.get(receipt.original_transaction_id);
    const currentState: SubscriptionState | "initial" = existing?.state ?? "initial";
    const targetState = EVENT_TO_STATE[receipt.event_type];

    // Out-of-order late arrival older than the latest committed state transition:
    // record transaction idempotently for revenue adjustment if needed, but do not regress state.
    if (existing && eventTsMs < existing.last_event_ts) {
      this.seenTransactions.add(receipt.transaction_id);
      existing.processed_transactions.add(receipt.transaction_id);
      const lateDelta = this.computeNetDelta(receipt);
      existing.net_revenue_usd = roundCents(existing.net_revenue_usd + lateDelta);
      return {
        accepted: true,
        idempotentDuplicate: false,
        ignoredOutOfOrder: true,
        snapshot: existing,
        netDeltaUsd: lateDelta,
      };
    }

    if (!ALLOWED_TRANSITIONS[currentState].has(targetState)) {
      return {
        accepted: false,
        idempotentDuplicate: false,
        ignoredOutOfOrder: false,
        reason: `Invalid transition from '${currentState}' to '${targetState}'`,
        snapshot: existing,
        netDeltaUsd: 0,
      };
    }

    const netDelta = this.computeNetDelta(receipt);
    this.seenTransactions.add(receipt.transaction_id);

    if (!existing) {
      const snapshot: SubscriptionSnapshot = {
        original_transaction_id: receipt.original_transaction_id,
        app_id: receipt.app_id,
        user_id: receipt.user_id,
        state: targetState,
        last_event_ts: eventTsMs,
        net_revenue_usd: netDelta,
        processed_transactions: new Set([receipt.transaction_id]),
      };
      this.subscriptions.set(receipt.original_transaction_id, snapshot);
      return {
        accepted: true,
        idempotentDuplicate: false,
        ignoredOutOfOrder: false,
        snapshot,
        netDeltaUsd: netDelta,
      };
    }

    existing.state = targetState;
    existing.last_event_ts = eventTsMs;
    existing.net_revenue_usd = roundCents(existing.net_revenue_usd + netDelta);
    existing.processed_transactions.add(receipt.transaction_id);

    return {
      accepted: true,
      idempotentDuplicate: false,
      ignoredOutOfOrder: false,
      snapshot: existing,
      netDeltaUsd: netDelta,
    };
  }

  getSnapshot(originalTransactionId: string): SubscriptionSnapshot | undefined {
    return this.subscriptions.get(originalTransactionId);
  }

  private computeNetDelta(receipt: IapReceiptEvent): number {
    const netAmount = receipt.gross_amount_usd * (1 - receipt.store_fee_pct);
    if (receipt.event_type === "refunded") {
      return -roundCents(netAmount);
    }
    if (receipt.event_type === "converted" || receipt.event_type === "renewed") {
      return roundCents(netAmount);
    }
    return 0;
  }
}

function roundCents(value: number): number {
  return Math.round(value * 100) / 100;
}
