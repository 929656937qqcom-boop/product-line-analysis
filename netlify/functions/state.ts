import type { Config } from "@netlify/functions";
import { currentState, json, saveState, type SourceState } from "./_shared/requirements";

export default async (req: Request) => {
  if (req.method === "GET") {
    return json(await currentState());
  }
  if (req.method === "POST") {
    const payload = (await req.json()) as SourceState;
    if (!Array.isArray(payload.records)) {
      return json({ error: "records must be a list" }, { status: 400 });
    }
    payload.metadata = { ...(payload.metadata ?? {}), updatedAt: new Date().toISOString() };
    await saveState(payload);
    return json({ ok: true, storage: "netlify-blobs" });
  }
  return json({ error: "Method not allowed" }, { status: 405 });
};

export const config: Config = {
  path: "/api/state",
  method: ["GET", "POST"]
};
