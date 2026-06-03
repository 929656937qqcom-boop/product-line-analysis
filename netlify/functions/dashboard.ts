import type { Config } from "@netlify/functions";
import { getStore } from "@netlify/blobs";
import { json } from "./_shared/requirements";

const STORE_NAME = "color-gel-source-admin";
const DASHBOARD_KEY = "dashboard.json";

export default async () => {
  const store = getStore({ name: STORE_NAME, consistency: "strong" });
  const dashboard = (await store.get(DASHBOARD_KEY, { type: "json" })) ?? { scans: [], relations: [] };
  return json(dashboard);
};

export const config: Config = {
  path: "/api/dashboard",
  method: ["GET"]
};
