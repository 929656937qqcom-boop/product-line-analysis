import type { Config } from "@netlify/functions";
import { getStore } from "@netlify/blobs";
import { currentState, json } from "./_shared/requirements";

const STORE_NAME = "color-gel-source-admin";

function cell(value: unknown): string {
  return String(value ?? "").replace(/\n/g, "<br>").replace(/\|/g, "\\|");
}

export default async () => {
  const state = await currentState();
  const lines = [
    "# Doris 表登记台账",
    "",
    `更新时间：${new Date().toISOString()}`,
    "",
    "| ID | 板块 / 数据对象 | Doris 表名 | 用在报告哪里 | 推荐粒度 | 状态 | 备注 |",
    "|---|---|---|---|---|---|---|"
  ];
  for (const record of state.records.filter((item) => item.id !== "D001")) {
    const table = record.tableOrReport || record.confirmedSource || record.candidateSource || "";
    const status = table.trim() ? record.status || "已登记" : "未登记";
    lines.push(
      "| " +
        [record.id, record.name, table, record.reportPages, record.grain, status, record.notes].map(cell).join(" | ") +
        " |"
    );
  }
  const markdown = lines.join("\n");
  const store = getStore({ name: STORE_NAME, consistency: "strong" });
  await store.set("tracker.md", markdown);
  return json({ ok: true, storage: "netlify-blobs", key: "tracker.md" });
};

export const config: Config = {
  path: "/api/sync-tracker",
  method: ["POST"]
};
