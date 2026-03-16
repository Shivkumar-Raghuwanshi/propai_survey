-- Runs automatically when propai-db container starts for the first time.
-- Enables PostGIS and required extensions.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_topology;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS pg_trgm;

SELECT PostGIS_Version() AS postgis_ready;
