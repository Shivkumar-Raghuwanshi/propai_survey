-- infra/scripts/init_postgis.sql
-- Run this ONCE on your existing database to ensure PostGIS is enabled
-- Connect as superuser: psql -U postgres -d your_database -f init_postgis.sql

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_topology;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Verify
SELECT PostGIS_Version() AS postgis_version;
SELECT version()         AS pg_version;

-- Check your khasra geometry
-- UPDATE the table name if different
SELECT
    f_table_name   AS table_name,
    f_geometry_column AS geom_col,
    srid,
    type
FROM geometry_columns
ORDER BY f_table_name;
