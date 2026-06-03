# Doris Readonly Workflow

This project uses a readonly Doris account through the MySQL-compatible protocol.

## Safety Rules

- Allowed SQL: `SHOW`, `DESCRIBE`, `DESC`, `SELECT`, `EXPLAIN`.
- Forbidden SQL: `CREATE`, `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, `REPLACE`, `GRANT`, `REVOKE`.
- Sample extraction must use `LIMIT`, defaulting to `10`.
- Do not write to online `ods` or `dwd`.
- Offline outputs are written only under `offline/`.
- Real credentials must stay in `.env.local` or process environment variables.

## First Run

1. Copy `.env.example` to `.env.local`.
2. Fill in the Doris readonly credentials locally.
3. Run:

```powershell
py -3 scripts\doris_readonly_inventory.py
```

The script writes:

- `offline/metadata/doris_schema_inventory.json`
- `offline/metadata/doris_schema_inventory.csv`
- `docs/source_inventory.md`

No password or connection secret is written to the outputs.
