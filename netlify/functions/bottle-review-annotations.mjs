import { getStore } from "@netlify/blobs";

const STORE_NAME = "bt-bottle-detector-annotations";
const HISTORY_LIMIT = 30;
const MAX_NOTE_LENGTH = 1200;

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

function cleanNote(value) {
  return String(value || "")
    .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "")
    .trim()
    .slice(0, MAX_NOTE_LENGTH);
}

function cleanBbox(value) {
  if (Array.isArray(value)) {
    const nums = value.map((v) => Number(v));
    if (nums.length === 4 && nums.every((v) => Number.isFinite(v))) {
      return nums.map((v) => Math.round(v)).join(",");
    }
  }
  const text = cleanText(value, 80);
  if (!text) return "";
  const parts = text.split(",").map((v) => Number(v.trim()));
  if (parts.length !== 4 || !parts.every((v) => Number.isFinite(v))) return "";
  return parts.map((v) => Math.round(v)).join(",");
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
    return { report_month: month, annotations: {}, updated_at: null };
  }
  return {
    report_month: data.report_month || month,
    annotations:
      data.annotations && typeof data.annotations === "object" && !Array.isArray(data.annotations)
        ? data.annotations
        : {},
    updated_at: data.updated_at || null,
  };
}

async function saveMonth(month, data) {
  await store().setJSON(docKey(month), data);
}

function normalizeAnnotation(body, previous) {
  const asin = cleanText(body.asin, 40).toUpperCase();
  const updatedAt = nowDisplay();
  const prev = previous && typeof previous === "object" ? previous : {};
  const prevHistory = Array.isArray(prev.history) ? prev.history : [];
  const snapshot = prev.asin
    ? {
        review_label: prev.review_label || "",
        corrected_bbox: prev.corrected_bbox || "",
        review_note: prev.review_note || "",
        reviewer: prev.reviewer || "",
        updated_at: prev.updated_at || null,
        revision: Number(prev.revision || 0),
      }
    : null;
  const history = snapshot ? [...prevHistory.slice(-(HISTORY_LIMIT - 1)), snapshot] : prevHistory.slice(-HISTORY_LIMIT);

  return {
    asin,
    image_url: cleanText(body.image_url, 800),
    predicted_label: cleanText(body.predicted_label, 80),
    predicted_bbox: cleanBbox(body.predicted_bbox),
    review_label: cleanText(body.review_label, 80),
    corrected_bbox: cleanBbox(body.corrected_bbox),
    review_note: cleanNote(body.review_note),
    reviewer: cleanText(body.reviewer || "匿名", 80) || "匿名",
    record_rank: Number.isFinite(Number(body.record_rank)) ? Number(body.record_rank) : null,
    brand: cleanText(body.brand, 160),
    title: cleanText(body.title, 500),
    sales: Number.isFinite(Number(body.sales)) ? Number(body.sales) : null,
    updated_at: updatedAt,
    revision: Number(prev.revision || 0) + 1,
    history,
  };
}

export default async (req) => {
  if (req.method === "OPTIONS") return new Response("", { status: 204, headers });

  const url = new URL(req.url);
  const month = cleanText(url.searchParams.get("month"), 20);

  if (req.method === "GET") {
    if (!month) return json({ error: "month is required" }, 400);
    const data = await loadMonth(month);
    return json({
      ...data,
      count: Object.keys(data.annotations).length,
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
    if (!targetMonth || !asin) return json({ error: "missing fields: report_month/asin" }, 400);

    const data = await loadMonth(targetMonth);
    const row = normalizeAnnotation({ ...body, asin }, data.annotations[asin]);
    data.annotations[asin] = row;
    data.updated_at = row.updated_at;
    await saveMonth(targetMonth, data);
    return json(row, req.method === "POST" ? 201 : 200);
  }

  if (req.method === "DELETE") {
    if (!month) return json({ error: "month is required" }, 400);
    const asin = cleanText(url.searchParams.get("asin"), 40).toUpperCase();
    if (!asin) return json({ error: "asin is required" }, 400);
    const data = await loadMonth(month);
    const existed = Object.prototype.hasOwnProperty.call(data.annotations, asin);
    delete data.annotations[asin];
    data.updated_at = nowDisplay();
    await saveMonth(month, data);
    return json({ deleted: existed ? 1 : 0 });
  }

  return json({ error: "method not allowed" }, 405);
};

export const config = {
  path: "/api/bottle-review-annotations",
};
