export interface DeduplicationResult {
  isDuplicate: boolean;
  firstSeenAt?: number;
}

/**
 * Bounded in-memory event deduplicator using a configurable TTL window
 * and FIFO/LRU-style eviction to cap memory usage under burst load.
 */
export class EventDeduplicator {
  private readonly seen = new Map<string, number>();
  private readonly ttlMs: number;
  private readonly maxCapacity: number;

  constructor(options?: { ttlMs?: number; maxCapacity?: number }) {
    this.ttlMs = options?.ttlMs ?? 24 * 60 * 60 * 1000;
    this.maxCapacity = options?.maxCapacity ?? 100_000;
  }

  checkAndRecord(eventId: string, nowMs: number = Date.now()): DeduplicationResult {
    this.evictExpired(nowMs);

    const existingTs = this.seen.get(eventId);
    if (existingTs !== undefined) {
      // Refresh recency for LRU-style ordering.
      this.seen.delete(eventId);
      this.seen.set(eventId, existingTs);
      return { isDuplicate: true, firstSeenAt: existingTs };
    }

    if (this.seen.size >= this.maxCapacity) {
      const oldestKey = this.seen.keys().next().value;
      if (oldestKey !== undefined) {
        this.seen.delete(oldestKey);
      }
    }

    this.seen.set(eventId, nowMs);
    return { isDuplicate: false };
  }

  get size(): number {
    return this.seen.size;
  }

  private evictExpired(nowMs: number): void {
    const cutoff = nowMs - this.ttlMs;
    for (const [id, recordedAt] of this.seen.entries()) {
      if (recordedAt < cutoff) {
        this.seen.delete(id);
      } else {
        break;
      }
    }
  }
}
