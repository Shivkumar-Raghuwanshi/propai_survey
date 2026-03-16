"""
test_connection.py  — FIXED
Tests your PostGIS connection. Uses asyncpg (already in requirements.txt).

Usage:
    python test_connection.py
    python test_connection.py mydb myuser mypassword
"""

import asyncio, sys, os

def load_env():
    env = {}
    if os.path.exists(".env"):
        with open(".env") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, _, v = line.partition("=")
                    env[k.strip()] = v.strip().strip('"').strip("'")
    return env

async def test():
    try:
        import asyncpg
    except ImportError:
        print("ERROR: asyncpg not installed. Run: pip install asyncpg")
        sys.exit(1)

    env  = load_env()
    host = env.get("DB_HOST", "localhost")
    port = int(env.get("DB_PORT", "5432"))
    db   = env.get("DB_NAME", "postgres")
    user = env.get("DB_USER", "postgres")
    pwd  = env.get("DB_PASSWORD", "")

    if len(sys.argv) >= 4:
        db = sys.argv[1]; user = sys.argv[2]; pwd = sys.argv[3]

    khasra_table  = env.get("KHASRA_TABLE",      "khasras")
    geom_col      = env.get("KHASRA_GEOM_COL",   "geom")
    id_col        = env.get("KHASRA_ID_COL",     "parcel_id")
    no_col        = env.get("KHASRA_NO_COL",      "parcel_no")
    village_col   = env.get("KHASRA_VILLAGE_COL", "village_lgd")
    village_table = env.get("VILLAGE_TABLE",      "villages")

    print("\n" + "="*60)
    print("MP Agri Audit - Connection Test")
    print("="*60)
    print(f"  DB: {db} at {user}@{host}:{port}")
    print(f"  Khasra table: {khasra_table} | Geom col: {geom_col}")

    # 1. Connect
    print("\n[1] Connecting...")
    try:
        conn = await asyncpg.connect(
            host=host, port=port, database=db,
            user=user, password=pwd, timeout=10)
        print(f"  OK: Connected to '{db}'")
    except asyncpg.InvalidPasswordError:
        print(f"  FAIL: Wrong password. Fix DB_PASSWORD in .env"); return
    except asyncpg.InvalidCatalogNameError:
        print(f"  FAIL: Database '{db}' not found. Fix DB_NAME in .env"); return
    except ConnectionRefusedError:
        print(f"  FAIL: PostgreSQL not running on {host}:{port}"); return
    except Exception as e:
        print(f"  FAIL: {e}"); return

    # 2. PostGIS
    print("\n[2] PostGIS version...")
    try:
        v = await conn.fetchval("SELECT PostGIS_Version()")
        print(f"  OK: PostGIS {v}")
    except Exception:
        print("  FAIL: PostGIS not installed. Run: CREATE EXTENSION postgis;")
        await conn.close(); return

    # 3. Khasra table
    print(f"\n[3] Table '{khasra_table}'...")
    try:
        n = await conn.fetchval(f"SELECT COUNT(*) FROM {khasra_table}")
        print(f"  OK: {n:,} rows")
    except asyncpg.UndefinedTableError:
        print(f"  FAIL: Table '{khasra_table}' not found. Available tables:")
        ts = await conn.fetch(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema='public' ORDER BY table_name")
        for t in ts: print(f"    - {t['table_name']}")
        print(f"  Fix: set KHASRA_TABLE=<correct name> in .env")
        await conn.close(); return

    # 4. Geometry column
    print(f"\n[4] Geometry column '{geom_col}'...")
    try:
        g = await conn.fetchrow(
            "SELECT f_geometry_column, srid, type FROM geometry_columns "
            "WHERE f_table_name=$1 AND f_geometry_column=$2",
            khasra_table, geom_col)
        if g:
            print(f"  OK: {g['type']} SRID={g['srid']}")
            if g['srid'] != 4326:
                print(f"  NOTE: SRID={g['srid']} — update KHASRA_SRID={g['srid']} in .env")
        else:
            any_g = await conn.fetch(
                "SELECT f_geometry_column,srid,type FROM geometry_columns "
                "WHERE f_table_name=$1", khasra_table)
            print(f"  WARN: '{geom_col}' not found. Geometry cols in this table:")
            for x in any_g:
                print(f"    - {x['f_geometry_column']} ({x['type']}, SRID={x['srid']})")
            if any_g:
                print(f"  Fix: KHASRA_GEOM_COL={any_g[0]['f_geometry_column']}")
    except Exception as e:
        print(f"  ERROR: {e}")

    # 5. Spatial query
    print(f"\n[5] Spatial query (ST_AsGeoJSON, ST_Area)...")
    try:
        row = await conn.fetchrow(f"""
            SELECT
                {id_col}  AS pid,
                {no_col}  AS pno,
                {village_col} AS vill,
                ST_Y(ST_Centroid({geom_col})) AS lat,
                ST_X(ST_Centroid({geom_col})) AS lon,
                ROUND(ST_Area(ST_Transform({geom_col},32644))/10000.0,4) AS ha,
                LEFT(ST_AsGeoJSON({geom_col}),50) AS boundary_preview
            FROM {khasra_table}
            WHERE {geom_col} IS NOT NULL
            LIMIT 1
        """)
        if row:
            print(f"  OK: parcel_id={row['pid']}  parcel_no={row['pno']}")
            print(f"      village={row['vill']}")
            print(f"      lat={row['lat']:.4f}  lon={row['lon']:.4f}")
            print(f"      area={row['ha']} ha")
            print(f"      boundary={row['boundary_preview']}...")
        else:
            print(f"  WARN: No valid geometry found in table")
    except asyncpg.UndefinedColumnError as e:
        cols = await conn.fetch(
            "SELECT column_name, data_type FROM information_schema.columns "
            f"WHERE table_name='{khasra_table}' ORDER BY ordinal_position")
        print(f"  FAIL: Column not found: {e}")
        print(f"  Actual columns in '{khasra_table}':")
        for c in cols:
            print(f"    {c['column_name']:<30} {c['data_type']}")
        print("\n  Update .env with correct column names:")
        print("    KHASRA_ID_COL      = <unique ID column>")
        print("    KHASRA_NO_COL      = <khasra number, e.g. '16/1'>")
        print("    KHASRA_VILLAGE_COL = <village join key>")
    except Exception as e:
        print(f"  FAIL: {e}")

    # 6. Village table
    print(f"\n[6] Village table '{village_table}'...")
    try:
        vc = await conn.fetchval(f"SELECT COUNT(*) FROM {village_table}")
        print(f"  OK: {vc:,} villages")
    except asyncpg.UndefinedTableError:
        print(f"  WARN: Not found. Set VILLAGE_TABLE in .env")

    # 7. Coverage stats
    print(f"\n[7] Geometry coverage...")
    try:
        total = await conn.fetchval(f"SELECT COUNT(*) FROM {khasra_table}")
        wgeom = await conn.fetchval(
            f"SELECT COUNT(*) FROM {khasra_table} WHERE {geom_col} IS NOT NULL")
        pct = wgeom/total*100 if total else 0
        print(f"  Total khasras:  {total:,}")
        print(f"  With geometry:  {wgeom:,}  ({pct:.1f}%)")
        if pct < 90:
            print(f"  WARN: Only {pct:.0f}% have geometry — satellite pipeline will skip others")
    except Exception as e:
        print(f"  ERROR: {e}")

    await conn.close()
    print("\n" + "="*60)
    print("Test complete. Fix any FAIL/WARN above, then:")
    print("  Step 1: alembic upgrade head")
    print("  Step 2: uvicorn apps.api.main:app --reload")
    print("  Step 3: POST /api/v1/survey/trigger?season=kharif_2024")
    print("="*60 + "\n")

if __name__ == "__main__":
    asyncio.run(test())
