import { getStore } from "@netlify/blobs";

const STORE_NAME = "bt-inventory-clearance-actions";
const HISTORY_LIMIT = 30;
const MAX_ACTION_LENGTH = 1200;
const MAX_REASON_OPTIONS = 100;

const headers = {
  "Content-Type": "application/json; charset=utf-8",
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
};

const json = (data, status = 200) =>
  new Response(JSON.stringify(data), { status, headers });

const store = () => getStore({ name: STORE_NAME, consistency: "strong" });

function cleanText(value, limit = 240) {
  return String(value || "")
    .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "")
    .trim()
    .slice(0, limit);
}

function cleanAction(value) {
  return String(value || "")
    .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "")
    .trim()
    .slice(0, MAX_ACTION_LENGTH);
}

function splitReasonList(value) {
  return Array.from(
    new Set(
      cleanText(value, 500)
        .split(/[;,；，|]/)
        .map((item) => cleanText(item, 120))
        .filter(Boolean),
    ),
  );
}

function mergeReasonOptions(current, next) {
  return Array.from(new Set([...(current || []), ...splitReasonList(next)]))
    .slice(-MAX_REASON_OPTIONS);
}

function docKey(month) {
  return `month:${encodeURIComponent(month)}`;
}

function nowDisplay() {
  return new Date().toLocaleString("zh-CN", { hour12: false });
}

async function loadMonth(month) {
  const data = await store().get(docKey(month), { type: "json" });
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    return { report_month: month, actions: {}, reason_options: [], updated_at: null };
  }
  return {
    report_month: data.report_month || month,
    actions:
      data.actions && typeof data.actions === "object" && !Array.isArray(data.actions)
        ? data.actions
        : {},
    reason_options: Array.isArray(data.reason_options)
      ? data.reason_options.map((item) => cleanText(item, 120)).filter(Boolean)
      : [],
    updated_at: data.updated_at || null,
  };
}

async function saveMonth(month, data) {
  await store().setJSON(docKey(month), data);
}

function normalizeAction(body, previous) {
  const asin = cleanText(body.asin, 40).toUpperCase();
  const updatedAt = nowDisplay();
  const prev = previous && typeof previous === "object" ? previous : {};
  const prevHistory = Array.isArray(prev.history) ? prev.history : [];
  const snapshot = prev.asin
    ? {
        redundancy_reason: prev.redundancy_reason || "",
        clearance_action: prev.clearance_action || "",
        reviewer: prev.reviewer || "",
        updated_at: prev.updated_at || null,
        revision: Number(prev.revision || 0),
      }
    : null;
  const history = snapshot ? [...prevHistory.slice(-(HISTORY_LIMIT - 1)), snapshot] : prevHistory.slice(-HISTORY_LIMIT);

  return {
    asin,
    sku: cleanText(body.sku, 80),
    line: cleanText(body.line, 200),
    season: cleanText(body.season, 120),
    reason: cleanText(body.reason, 120),
    redundancy_reason: splitReasonList(body.redundancy_reason).join("；"),
    clearance_action: cleanAction(body.clearance_action),
    reviewer: cleanText(body.reviewer || "匿名", 80) || "匿名",
    updated_at: updatedAt,
    revision: Number(prev.revision || 0) + 1,
    history,
  };
}

export default async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers });

  const url = new URL(req.url);
  const month = cleanText(url.searchParams.get("month"), 20);

  if (req.method === "GET") {
    if (!month) return json({ error: "month is required" }, 400);
    const asin = cleanText(url.searchParams.get("asin"), 40).toUpperCase();
    const data = await loadMonth(month);
    if (asin) {
      return json({ action: data.actions[asin] || null });
    }
    return json({
      ...data,
      count: Object.keys(data.actions).length,
    });
  }

  if (req.method === "POST" || req.method === "PUT") {
    let body = {};
    try {
      body = await req.json();
    } catch {
      return json({ error: "invalid json" }, 400);
    }
    const targetMonth = cleanText(body.report_month || month, 20);
    const asin = cleanText(body.asin, 40).toUpperCase();
    const reasonOption = cleanText(body.reason_option, 120);
    if (!targetMonth) return json({ error: "missing field: report_month" }, 400);

    const data = await loadMonth(targetMonth);
    if (reasonOption && !asin) {
      data.reason_options = mergeReasonOptions(data.reason_options || [], reasonOption);
      data.updated_at = nowDisplay();
      await saveMonth(targetMonth, data);
      return json(
        {
          report_month: targetMonth,
          reason_options: data.reason_options,
          updated_at: data.updated_at,
        },
        req.method === "POST" ? 201 : 200,
      );
    }

    if (!asin) return json({ error: "missing field: asin" }, 400);
    const row = normalizeAction({ ...body, asin }, data.actions[asin]);
    if (row.redundancy_reason) {
      data.reason_options = mergeReasonOptions(data.reason_options || [], row.redundancy_reason);
    }
    data.actions[asin] = row;
    data.updated_at = row.updated_at;
    await saveMonth(targetMonth, data);
    return json(row, req.method === "POST" ? 201 : 200);
  }

  if (req.method === "DELETE") {
    if (!month) return json({ error: "month is required" }, 400);
    const asin = cleanText(url.searchParams.get("asin"), 40).toUpperCase();
    const reasonOption = cleanText(url.searchParams.get("reason_option"), 120);
    const data = await loadMonth(month);
    if (reasonOption && !asin) {
      const before = data.reason_options.length;
      data.reason_options = data.reason_options.filter((item) => item !== reasonOption);
      let updatedActions = 0;
      for (const action of Object.values(data.actions || {})) {
        const current = splitReasonList(action.redundancy_reason);
        if (!current.includes(reasonOption)) continue;
        action.redundancy_reason = current.filter((item) => item !== reasonOption).join("；");
        action.updated_at = nowDisplay();
        updatedActions += 1;
      }
      data.updated_at = nowDisplay();
      await saveMonth(month, data);
      return json({
        deleted: before - data.reason_options.length,
        updated_actions: updatedActions,
        reason_options: data.reason_options,
        updated_at: data.updated_at,
      });
    }
    if (!asin) return json({ error: "asin or reason_option is required" }, 400);
    const existed = Object.prototype.hasOwnProperty.call(data.actions, asin);
    delete data.actions[asin];
    data.updated_at = nowDisplay();
    await saveMonth(month, data);
    return json({ deleted: existed ? 1 : 0 });
  }

  return json({ error: "method not allowed" }, 405);
};

export const config = {
  path: "/api/clearance-actions",
};
