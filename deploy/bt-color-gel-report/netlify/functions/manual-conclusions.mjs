import { getStore } from "@netlify/blobs";

const STORE_NAME = "bt-color-gel-manual-conclusions";
const MAX_CONTENT_LENGTH = 6000;
const LOCK_TTL_MS = 5 * 60 * 1000;

const headers = {
  "Content-Type": "application/json; charset=utf-8",
};

const json = (data, status = 200) =>
  new Response(JSON.stringify(data), { status, headers });

const getManualStore = () => getStore({ name: STORE_NAME, consistency: "strong" });

function cleanText(value, limit = 200) {
  return String(value || "")
    .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "")
    .trim()
    .slice(0, limit);
}

function cleanContent(value) {
  return String(value || "")
    .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "")
    .slice(0, MAX_CONTENT_LENGTH);
}

function docKey(doc) {
  return `doc:${encodeURIComponent(doc)}`;
}

function nowDisplay() {
  return new Date().toLocaleString("zh-CN", { hour12: false });
}

function nowMs() {
  return Date.now();
}

function normalizeSection(row, sectionId) {
  const data = row && typeof row === "object" ? row : {};
  return {
    section_id: data.section_id || sectionId,
    section_title: data.section_title || sectionId,
    content: typeof data.content === "string" ? data.content : "",
    author: data.author || "",
    created_at: data.created_at || null,
    updated_at: data.updated_at || null,
    revision: Number.isFinite(Number(data.revision)) ? Number(data.revision) : 0,
  };
}

function activeLock(data, sectionId, clientId) {
  const lock = data.locks?.[sectionId];
  if (!lock || Number(lock.expires_at_ms || 0) <= nowMs()) return null;
  if (clientId && lock.client_id === clientId) return null;
  return lock;
}

function lockPayload(sectionId, clientId, author) {
  const ts = nowMs();
  return {
    section_id: sectionId,
    client_id: clientId,
    author,
    locked_at: nowDisplay(),
    locked_at_ms: ts,
    expires_at_ms: ts + LOCK_TTL_MS,
  };
}

async function loadDoc(doc) {
  const data = await getManualStore().get(docKey(doc), { type: "json" });
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    return { doc, sections: {}, locks: {}, updated_at: null };
  }
  return {
    doc,
    sections: data.sections && typeof data.sections === "object" ? data.sections : {},
    locks: data.locks && typeof data.locks === "object" ? data.locks : {},
    updated_at: data.updated_at || null,
  };
}

async function saveDoc(doc, data) {
  await getManualStore().setJSON(docKey(doc), data);
}

function pruneExpiredLocks(data) {
  Object.entries(data.locks || {}).forEach(([key, value]) => {
    if (!value || Number(value.expires_at_ms || 0) <= nowMs()) delete data.locks[key];
  });
}

export default async (req) => {
  const url = new URL(req.url);
  const doc = cleanText(url.searchParams.get("doc"), 120);

  if (req.method === "GET") {
    if (!doc) return json({ error: "doc is required" }, 400);
    const sectionId = cleanText(url.searchParams.get("section"), 80);
    const data = await loadDoc(doc);
    pruneExpiredLocks(data);
    if (sectionId) {
      return json({
        section: data.sections[sectionId] ? normalizeSection(data.sections[sectionId], sectionId) : null,
        lock: data.locks[sectionId] || null,
      });
    }
    return json(data);
  }

  if (req.method === "POST" || req.method === "PUT") {
    let body = {};
    try {
      body = await req.json();
    } catch {
      return json({ error: "invalid json" }, 400);
    }

    const bodyDoc = cleanText(body.doc, 120);
    const targetDoc = bodyDoc || doc;
    const sectionId = cleanText(body.section_id, 80);
    const sectionTitle = cleanText(body.section_title, 160);
    const author = cleanText(body.author || "匿名", 80) || "匿名";
    const clientId = cleanText(body.client_id, 120);
    const action = cleanText(body.action || "save", 40);
    const content = cleanContent(body.content);

    if (!targetDoc || !sectionId) {
      return json({ error: "missing fields: doc/section_id" }, 400);
    }

    const data = await loadDoc(targetDoc);
    pruneExpiredLocks(data);
    const lock = activeLock(data, sectionId, clientId);
    if (lock) return json({ error: "section_locked", lock }, 423);

    if (action === "lock") {
      if (!clientId) return json({ error: "client_id is required" }, 400);
      data.locks[sectionId] = lockPayload(sectionId, clientId, author);
      data.updated_at = nowDisplay();
      await saveDoc(targetDoc, data);
      return json({ lock: data.locks[sectionId] });
    }

    if (action === "unlock") {
      if (data.locks[sectionId] && (!clientId || data.locks[sectionId].client_id === clientId)) {
        delete data.locks[sectionId];
        data.updated_at = nowDisplay();
        await saveDoc(targetDoc, data);
      }
      return json({ unlocked: 1 });
    }

    const previous = normalizeSection(data.sections[sectionId], sectionId);
    const baseRevision = Number.isFinite(Number(body.base_revision)) ? Number(body.base_revision) : null;
    const force = body.force === true;
    if (!force && baseRevision !== null && previous.revision !== baseRevision) {
      return json({ error: "revision_conflict", current: previous }, 409);
    }

    const row = {
      section_id: sectionId,
      section_title: sectionTitle || previous.section_title || sectionId,
      content,
      author,
      created_at: previous.created_at || nowDisplay(),
      updated_at: nowDisplay(),
      revision: previous.revision + 1,
    };

    data.sections[sectionId] = row;
    if (body.release_lock !== false && data.locks[sectionId] && (!clientId || data.locks[sectionId].client_id === clientId)) {
      delete data.locks[sectionId];
    }
    data.updated_at = row.updated_at;
    await saveDoc(targetDoc, data);
    return json(row, req.method === "POST" ? 201 : 200);
  }

  if (req.method === "DELETE") {
    const sectionId = cleanText(url.searchParams.get("section"), 80);
    const clientId = cleanText(url.searchParams.get("client_id"), 120);
    const baseRevisionRaw = url.searchParams.get("base_revision");
    const baseRevision = Number.isFinite(Number(baseRevisionRaw)) ? Number(baseRevisionRaw) : null;
    if (!doc || !sectionId) {
      return json({ error: "missing fields: doc/section" }, 400);
    }
    const data = await loadDoc(doc);
    pruneExpiredLocks(data);
    const lock = activeLock(data, sectionId, clientId);
    if (lock) return json({ error: "section_locked", lock }, 423);
    const previous = normalizeSection(data.sections[sectionId], sectionId);
    if (baseRevision !== null && previous.revision !== baseRevision) {
      return json({ error: "revision_conflict", current: previous }, 409);
    }
    const existed = Object.prototype.hasOwnProperty.call(data.sections, sectionId);
    delete data.sections[sectionId];
    if (data.locks[sectionId] && (!clientId || data.locks[sectionId].client_id === clientId)) {
      delete data.locks[sectionId];
    }
    data.updated_at = nowDisplay();
    await saveDoc(doc, data);
    return json({ deleted: existed ? 1 : 0 });
  }

  return json({ error: "method not allowed" }, 405);
};

export const config = {
  path: "/api/manual-conclusions",
};
