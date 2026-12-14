import {
  AppEvent,
  AppEventSchema,
  DeadLetterRecord,
  IapReceiptEventSchema,
} from "../types/events.js";
import { EventDeduplicator } from "./deduplicator.js";
import { ReceiptApplyResult, ReceiptStateMachine } from "./receiptStateMachine.js";

const FIVE_MINUTES_MS = 5 * 60 * 1000;

export interface RouterMetrics {
  ingested: number;
  deduplicated: number;
  dlq: number;
  clockSkewFlagged: number;
  receiptsProcessed: number;
  receiptsRejected: number;
}

export interface EventRouteOutcome {
  status: "accepted" | "duplicate" | "dlq";
  clockSkewFlagged: boolean;
  event?: AppEvent;
  dlqRecord?: DeadLetterRecord;
}

export class EventRouter {
  private readonly deduplicator: EventDeduplicator;
  private readonly receiptMachine: ReceiptStateMachine;
  private readonly dlqStore: DeadLetterRecord[] = [];
  private readonly acceptedEvents: AppEvent[] = [];
  private readonly metrics: RouterMetrics = {
    ingested: 0,
    deduplicated: 0,
    dlq: 0,
    clockSkewFlagged: 0,
    receiptsProcessed: 0,
    receiptsRejected: 0,
  };

  constructor(options?: { deduplicator?: EventDeduplicator; receiptMachine?: ReceiptStateMachine }) {
    this.deduplicator = options?.deduplicator ?? new EventDeduplicator();
    this.receiptMachine = options?.receiptMachine ?? new ReceiptStateMachine();
  }

  ingestEvent(rawPayload: unknown, nowMs: number = Date.now()): EventRouteOutcome {
    const parsed = AppEventSchema.safeParse(rawPayload);
    if (!parsed.success) {
      const record: DeadLetterRecord = {
        rawPayload,
        errors: parsed.error.issues.map((i) => `${i.path.join(".") || "root"}: ${i.message}`),
        rejectedAt: new Date(nowMs).toISOString(),
      };
      this.dlqStore.push(record);
      this.metrics.dlq += 1;
      return { status: "dlq", clockSkewFlagged: false, dlqRecord: record };
    }

    const event = parsed.data;
    const dedup = this.deduplicator.checkAndRecord(event.event_id, nowMs);
    if (dedup.isDuplicate) {
      this.metrics.deduplicated += 1;
      return { status: "duplicate", clockSkewFlagged: false, event };
    }

    const skewMs = Math.abs(Date.parse(event.received_ts) - Date.parse(event.event_ts));
    const clockSkewFlagged = skewMs > FIVE_MINUTES_MS;
    if (clockSkewFlagged) {
      this.metrics.clockSkewFlagged += 1;
    }

    this.acceptedEvents.push(event);
    this.metrics.ingested += 1;
    return { status: "accepted", clockSkewFlagged, event };
  }

  ingestReceipt(rawPayload: unknown): {
    status: "accepted" | "dlq";
    result?: ReceiptApplyResult;
    dlqRecord?: DeadLetterRecord;
  } {
    const parsed = IapReceiptEventSchema.safeParse(rawPayload);
    if (!parsed.success) {
      const record: DeadLetterRecord = {
        rawPayload,
        errors: parsed.error.issues.map((i) => `${i.path.join(".") || "root"}: ${i.message}`),
        rejectedAt: new Date().toISOString(),
      };
      this.dlqStore.push(record);
      this.metrics.dlq += 1;
      this.metrics.receiptsRejected += 1;
      return { status: "dlq", dlqRecord: record };
    }

    const result = this.receiptMachine.apply(parsed.data);
    if (result.accepted) {
      this.metrics.receiptsProcessed += 1;
    } else {
      this.metrics.receiptsRejected += 1;
    }
    return { status: "accepted", result };
  }

  getMetrics(): RouterMetrics {
    return { ...this.metrics };
  }

  getDeadLetterQueue(): readonly DeadLetterRecord[] {
    return this.dlqStore;
  }

  getAcceptedEvents(): readonly AppEvent[] {
    return this.acceptedEvents;
  }
}
