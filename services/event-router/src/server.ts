import http from "node:http";
import { EventRouter } from "./services/eventRouter.js";

const router = new EventRouter();

function readJsonBody(req: http.IncomingMessage): Promise<unknown> {
  return new Promise((resolve, reject) => {
    const chunks: Buffer[] = [];
    req.on("data", (chunk: Buffer) => chunks.push(chunk));
    req.on("end", () => {
      try {
        const text = Buffer.concat(chunks).toString("utf-8");
        resolve(text ? JSON.parse(text) : {});
      } catch (err) {
        reject(err);
      }
    });
    req.on("error", reject);
  });
}

function sendJson(res: http.ServerResponse, statusCode: number, body: unknown): void {
  const payload = JSON.stringify(body);
  res.writeHead(statusCode, {
    "Content-Type": "application/json",
    "Content-Length": Buffer.byteLength(payload),
  });
  res.end(payload);
}

export function createServer(): http.Server {
  return http.createServer(async (req, res) => {
    const url = req.url ?? "/";
    const method = req.method ?? "GET";

    if (method === "GET" && url === "/health") {
      return sendJson(res, 200, { status: "ok", service: "event-router" });
    }

    if (method === "GET" && url === "/metrics") {
      return sendJson(res, 200, router.getMetrics());
    }

    if (method === "POST" && url === "/v1/events") {
      try {
        const body = await readJsonBody(req);
        const outcome = router.ingestEvent(body);
        const code = outcome.status === "dlq" ? 422 : 202;
        return sendJson(res, code, outcome);
      } catch {
        return sendJson(res, 400, { error: "Invalid JSON payload" });
      }
    }

    if (method === "POST" && url === "/v1/receipts") {
      try {
        const body = await readJsonBody(req);
        const outcome = router.ingestReceipt(body);
        const code = outcome.status === "dlq" ? 422 : 202;
        return sendJson(res, code, outcome);
      } catch {
        return sendJson(res, 400, { error: "Invalid JSON payload" });
      }
    }

    return sendJson(res, 404, { error: "Not found" });
  });
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const port = Number(process.env.PORT ?? 8080);
  createServer().listen(port, () => {
    console.log(`event-router listening on :${port}`);
  });
}
