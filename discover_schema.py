"""
discover_schema.py
Discovers your PostGIS schema using ONLY stdlib (no psycopg2 needed).
Uses asyncpg which is already in requirements.txt.

Usage:
    python discover_schema.py

Edit the CONNECTION block below with your credentials.
"""

import asyncio
import json
import sys
import os

# ── EDIT THESE 4 LINES ───────────────────────────────────────────
DB_HOST     = "localhost"
DB_PORT     = 5432
DB_NAME     = "your_database_name"   # ← change this
DB_USER     = "postgres"              # ← change this
DB_PASSWORD = "your_password"         # ← change this
# ─────────────────────────────────────────────────────────────────


async def discover():
    try:
        import asyncpg
    except ImportError:
        print("❌ asyncpg not installed. Run: pip install asyncpg")
        sys.exit(1)

    print(f"\n{'='*60}")
    print("📡  Connecting to PostgreSQL...")
    print(f"    Host: {DB_HOST}:{DB_PORT}")
    print(f"    DB:   {DB_NAME}")
    print(f"    User: {DB_USER}")
    print(f"{'='*60}")

    try:
        conn = await asyncpg.connect(
            host=DB_HOST,
            port=DB_PORT,
            database=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD,
            timeout=10,
        )
    except Exception as e:
        print(f"\n❌ Connection failed: {e}")
        print("\nCommon fixes:")
        print("  1. Check DB_NAME, DB_USER, DB_PASSWORD above")
        print("  2. Make sure PostgreSQL is running on localhost")
        print("  3. Check pg_hba.conf allows local connections")
        print("  4. Try: psql -U postgres -d your_database_name")
        return

    print("✅ Connected!\n")

    # ── PostgreSQL + PostGIS version ──────────────────────────────
    pg_ver   = await conn.fetchval("SELECT version()")
    try:
        pgis_ver = await conn.fetchval("SELECT PostGIS_Version()")
    except Exception:
        pgis_ver = "PostGIS NOT installed (install with: CREATE EXTENSION postgis)"

    print(f"PostgreSQL: {pg_ver[:60]}...")
    print(f"PostGIS:    {pgis_ver}")

    # ── All tables with sizes and row counts ──────────────────────
    print(f"\n{'─'*60}")
    print("📋 ALL TABLES IN PUBLIC SCHEMA:")
    print(f"{'─'*60}")
    print(f"  {'Table':<35} {'Size':>10}  {'Rows':>10}  {'Cols':>5}")
    print(f"  {'─'*35} {'─'*10}  {'─'*10}  {'─'*5}")

    tables = await conn.fetch("""
        SELECT
            t.table_name,
            pg_size_pretty(pg_total_relation_size(quote_ident(t.table_name))) AS size,
            pg_total_relation_size(quote_ident(t.table_name)) AS size_bytes,
            (SELECT COUNT(*) FROM information_schema.columns c
             WHERE c.table_name = t.table_name
               AND c.table_schema = 'public') AS col_count
        FROM information_schema.tables t
        WHERE t.table_schema = 'public'
          AND t.table_type = 'BASE TABLE'
        ORDER BY pg_total_relation_size(quote_ident(t.table_name)) DESC NULLS LAST
    """)

    table_names = []
    for t in tables:
        table_names.append(t["table_name"])
        # Get approximate row count from stats (fast)
        try:
            rc = await conn.fetchval(
                "SELECT reltuples::bigint FROM pg_class WHERE relname = $1",
                t["table_name"]
            )
        except Exception:
            rc = -1
        print(f"  {t['table_name']:<35} {t['size']:>10}  {rc:>10,}  {t['col_count']:>5}")

    # ── Geometry columns ──────────────────────────────────────────
    print(f"\n{'─'*60}")
    print("🗺️  TABLES WITH GEOMETRY (PostGIS):")
    print(f"{'─'*60}")

    try:
        geom_tables = await conn.fetch("""
            SELECT
                f_table_name   AS table_name,
                f_geometry_column AS geom_col,
                srid,
                type
            FROM geometry_columns
            ORDER BY f_table_name
        """)

        if not geom_tables:
            print("  ⚠️  No geometry columns found.")
            print("     Make sure PostGIS is installed: CREATE EXTENSION postgis;")
        else:
            print(f"  {'Table':<30} {'Geom Col':<18} {'SRID':>6}  {'Type'}")
            print(f"  {'─'*30} {'─'*18} {'─'*6}  {'─'*20}")
            for g in geom_tables:
                print(f"  {g['table_name']:<30} {g['geom_col']:<18} {g['srid']:>6}  {g['type']}")

    except Exception as e:
        print(f"  ❌ Could not query geometry_columns: {e}")
        geom_tables = []

    # ── Full schema for each geometry table ───────────────────────
    print(f"\n{'─'*60}")
    print("📐 COLUMN DETAILS (for tables with geometry):")
    print(f"{'─'*60}")

    schema_info = {}
    for g in geom_tables:
        tname = g["table_name"]
        print(f"\n  TABLE: {tname}")
        print(f"  {'Column':<30} {'Data Type':<25} {'Nullable'}")
        print(f"  {'─'*30} {'─'*25} {'─'*8}")

        cols = await conn.fetch("""
            SELECT
                column_name,
                data_type,
                is_nullable,
                character_maximum_length
            FROM information_schema.columns
            WHERE table_name   = $1
              AND table_schema = 'public'
            ORDER BY ordinal_position
        """, tname)

        schema_info[tname] = []
        for c in cols:
            dtype = c["data_type"]
            if c["character_maximum_length"]:
                dtype += f"({c['character_maximum_length']})"
            nullable = "YES" if c["is_nullable"] == "YES" else "NO"
            print(f"  {c['column_name']:<30} {dtype:<25} {nullable}")
            schema_info[tname].append({
                "column": c["column_name"],
                "type":   dtype,
            })

        # Sample 2 rows (text columns only, no geometry)
        safe_cols = [
            c["column_name"] for c in cols
            if c["data_type"] not in ("USER-DEFINED", "ARRAY")
        ][:8]

        if safe_cols:
            try:
                sample_sql = f"SELECT {', '.join(safe_cols)} FROM {tname} LIMIT 2"
                rows = await conn.fetch(sample_sql)
                print(f"\n  Sample rows:")
                for row in rows:
                    d = {k: str(v)[:40] for k, v in dict(row).items()}
                    print(f"    {d}")
            except Exception as e:
                print(f"  (Could not fetch sample: {e})")

    # ── Indexes ───────────────────────────────────────────────────
    print(f"\n{'─'*60}")
    print("🔍 SPATIAL INDEXES (GiST):")
    print(f"{'─'*60}")

    try:
        indexes = await conn.fetch("""
            SELECT tablename, indexname
            FROM pg_indexes
            WHERE schemaname = 'public'
              AND indexdef ILIKE '%gist%'
            ORDER BY tablename
        """)
        if indexes:
            for idx in indexes:
                print(f"  {idx['tablename']:<30} {idx['indexname']}")
        else:
            print("  No GiST indexes found (may need: CREATE INDEX ON khasras USING GIST(geom))")
    except Exception as e:
        print(f"  Could not query indexes: {e}")

    # ── Summary JSON ──────────────────────────────────────────────
    summary = {
        "connection": {
            "host":     DB_HOST,
            "database": DB_NAME,
            "user":     DB_USER,
        },
        "tables":   table_names,
        "geometry_tables": [
            {
                "table":    g["table_name"],
                "geom_col": g["geom_col"],
                "srid":     g["srid"],
                "type":     g["type"],
            }
            for g in geom_tables
        ],
        "schema": schema_info,
    }

    print(f"\n{'─'*60}")
    print("📦 SCHEMA SUMMARY (copy this and share with Claude):")
    print(f"{'─'*60}")
    print(json.dumps(summary, indent=2, default=str))

    # ── .env recommendations ──────────────────────────────────────
    print(f"\n{'─'*60}")
    print("💡 RECOMMENDED .env SETTINGS:")
    print(f"{'─'*60}")
    print(f"DB_NAME={DB_NAME}")
    print(f"DB_USER={DB_USER}")

    if geom_tables:
        g = geom_tables[0]
        tname = g["table_name"]
        print(f"\nKHASRA_TABLE={tname}")
        print(f"KHASRA_GEOM_COL={g['geom_col']}")
        print(f"KHASRA_SRID={g['srid']}")

        # Try to guess common column names
        cols_in_table = [c["column"] for c in schema_info.get(tname, [])]
        print(f"\n# Columns found in {tname}:")
        for col in cols_in_table:
            print(f"#   {col}")

        id_guesses = ["parcel_id","id","gid","plot_id","khasra_id","survey_no"]
        no_guesses = ["parcel_no","khasra_no","khasra_number","plot_no","survey_number"]
        vl_guesses = ["village_lgd","lgd_code","village_id","village_code","vill_code"]

        found_id = next((c for c in id_guesses if c in cols_in_table), cols_in_table[0] if cols_in_table else "id")
        found_no = next((c for c in no_guesses if c in cols_in_table), "parcel_no")
        found_vl = next((c for c in vl_guesses if c in cols_in_table), "village_lgd")

        print(f"\nKHASRA_ID_COL={found_id}")
        print(f"KHASRA_NO_COL={found_no}")
        print(f"KHASRA_VILLAGE_COL={found_vl}")

    await conn.close()
    print(f"\n{'='*60}")
    print("✅ Done! Copy the .env settings above into your .env file.")
    print("   Then run: python test_connection.py")
    print(f"{'='*60}\n")

    # Save results to file
    output_file = "schema_discovery_results.json"
    with open(output_file, "w") as f:
        json.dump(summary, f, indent=2, default=str)
    print(f"📄 Results saved to: {output_file}")


if __name__ == "__main__":
    # Allow passing credentials as command line args
    if len(sys.argv) >= 4:
        DB_NAME     = sys.argv[1]
        DB_USER     = sys.argv[2]
        DB_PASSWORD = sys.argv[3]
        if len(sys.argv) >= 5:
            DB_HOST = sys.argv[4]

    asyncio.run(discover())
