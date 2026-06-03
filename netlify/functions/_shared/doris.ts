import mysql from "mysql2/promise";

declare const process: { env: Record<string, string | undefined> };

export type Row = Record<string, unknown>;

export function env(name: string, fallback = ""): string {
  const netlifyEnv = (globalThis as unknown as { Netlify?: { env?: { get(key: string): string | undefined } } }).Netlify?.env?.get(name);
  return netlifyEnv ?? process.env[name] ?? fallback;
}

export function configuredSchemas(): string[] {
  return env("DB_SCHEMAS", "ods,dwd,dim,ads,dws,sqt_bi")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function quoteIdent(identifier: string): string {
  if (!/^[A-Za-z0-9_]+$/.test(identifier)) {
    throw new Error(`Unsafe identifier: ${identifier}`);
  }
  return `\`${identifier}\``;
}

export function splitTableName(value: string, defaultSchema = "dwd"): { schema: string; table: string } {
  const clean = value.trim().replace(/^`|`$/g, "");
  if (!clean) throw new Error("Empty table name");
  if (clean.includes(".")) {
    const [schema, table] = clean.split(".", 2);
    return { schema, table };
  }
  return { schema: defaultSchema, table: clean };
}

export async function withDoris<T>(fn: (conn: mysql.Connection) => Promise<T>): Promise<T> {
  const host = env("DB_HOST");
  const port = Number(env("DB_PORT", "19330"));
  const user = env("DB_USER");
  const password = env("DB_PASSWORD");
  if (!host || !user || !password) {
    throw new Error("Missing Doris env vars: DB_HOST, DB_USER, DB_PASSWORD");
  }
  const conn = await mysql.createConnection({
    host,
    port,
    user,
    password,
    charset: "utf8mb4",
    connectTimeout: 10000
  });
  try {
    return await fn(conn);
  } finally {
    await conn.end();
  }
}

export async function query(conn: mysql.Connection, sql: string): Promise<Row[]> {
  const verb = sql.trim().split(/\s+/, 1)[0]?.toLowerCase();
  if (!verb || !["show", "describe", "desc", "select"].includes(verb)) {
    throw new Error(`SQL verb not allowed: ${verb}`);
  }
  if (verb === "select" && !/\blimit\s+\d+\b/i.test(sql)) {
    throw new Error("SELECT must include LIMIT");
  }
  const [rows] = await conn.query(sql);
  return rows as Row[];
}

export async function tableExists(conn: mysql.Connection, schema: string, table: string): Promise<boolean> {
  const rows = await query(conn, `SHOW TABLES FROM ${quoteIdent(schema)}`);
  return rows.some((row) => Object.values(row).some((value) => String(value) === table));
}

export async function resolveTable(
  conn: mysql.Connection,
  token: string,
  schemas = configuredSchemas()
): Promise<{ schema: string; table: string } | null> {
  const clean = token.trim().replace(/^`|`$/g, "");
  if (!clean) return null;
  if (clean.includes(".")) {
    const { schema, table } = splitTableName(clean);
    return (await tableExists(conn, schema, table)) ? { schema, table } : null;
  }
  for (const schema of schemas) {
    if (await tableExists(conn, schema, clean)) return { schema, table: clean };
  }
  return null;
}

export async function describeTable(conn: mysql.Connection, schema: string, table: string): Promise<Row[]> {
  const columns = await query(conn, `DESCRIBE ${quoteIdent(schema)}.${quoteIdent(table)}`);
  let comments: Record<string, string> = {};
  try {
    const full = await query(conn, `SHOW FULL COLUMNS FROM ${quoteIdent(schema)}.${quoteIdent(table)}`);
    comments = Object.fromEntries(
      full.map((row) => [String(row.Field ?? row.Column ?? ""), String(row.Comment ?? row.comment ?? "")])
    );
  } catch {
    comments = {};
  }
  return columns.map((row) => {
    const name = String(row.Field ?? row.Column ?? row.column_name ?? "");
    return {
      name,
      type: String(row.Type ?? row.type ?? ""),
      nullable: String(row.Null ?? row.nullable ?? ""),
      key: String(row.Key ?? row.key ?? ""),
      default: row.Default ?? row.default ?? "",
      extra: String(row.Extra ?? row.extra ?? ""),
      comment: comments[name] ?? ""
    };
  });
}

export async function sampleRows(conn: mysql.Connection, schema: string, table: string, limit: number): Promise<Row[]> {
  const safeLimit = Math.max(1, Math.min(Number(limit) || 10, 10));
  return query(conn, `SELECT * FROM ${quoteIdent(schema)}.${quoteIdent(table)} LIMIT ${safeLimit}`);
}
