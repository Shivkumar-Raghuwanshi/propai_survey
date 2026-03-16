# PropAI — Deployment Guide
## VM: instance-20260316-203647

---

## Container layout

```
instance-20260316-203647
├── propai-db       → port 5432  (PostgreSQL 16 + PostGIS 3.4)
├── propai-redis    → port 6379  (Redis 7)
├── propai-backend  → port 8000  (FastAPI + Celery)
├── propai-worker-satellite  (internal)
├── propai-worker-audit      (internal)
├── propai-scheduler         (internal)
└── propai-flower   → port 5555  (localhost only)

All on: propai-network (Docker bridge)
```

---

## Step 1 — Clone repo and set up workspace

```bash
# In VS Code Remote SSH terminal
mkdir -p /opt/propai
cd /opt/propai
git clone https://github.com/your-org/propai-backend.git app
cd app
```

---

## Step 2 — Create .env

```bash
cp .env.example .env
chmod 600 .env

# Generate secrets
python3 -c "import secrets; print(secrets.token_hex(32))"
# Run twice — once for JWT_SECRET, once for SECRET_KEY

nano .env
# Required changes:
#   DB_PASSWORD=your_strong_password
#   JWT_SECRET=<generated above>
#   SECRET_KEY=<generated above>
#   COPERNICUS_USER=your@email.com
#   COPERNICUS_PASSWORD=your_password
```

---

## Step 3 — Build propai-backend image

```bash
cd /opt/propai/app
docker build -f infra/docker/Dockerfile -t propai-backend:latest .
```

This takes ~3-5 minutes first time (installs GDAL + Python packages).

---

## Step 4 — Copy compose file and start everything

```bash
# Copy compose file to /opt/propai (where .env lives)
cp infra/docker/docker-compose.prod.yml /opt/propai/
cp infra/docker/init_db.sql /opt/propai/

cd /opt/propai

# Start all containers
docker compose -f docker-compose.prod.yml up -d

# Watch startup (Ctrl+C to stop watching, containers keep running)
docker compose -f docker-compose.prod.yml logs -f
```

---

## Step 5 — Verify everything started

```bash
# Check all containers are healthy
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"

# Expected output:
# propai-db               Up (healthy)   0.0.0.0:5432->5432/tcp
# propai-redis            Up (healthy)   0.0.0.0:6379->6379/tcp
# propai-backend          Up (healthy)   0.0.0.0:8000->8000/tcp
# propai-worker-satellite Up             
# propai-worker-audit     Up             
# propai-scheduler        Up             
# propai-flower           Up             127.0.0.1:5555->5555/tcp

# Test API
curl http://localhost:8000/health
```

---

## Step 6 — Run migrations (create PropAI audit tables)

```bash
docker exec propai-backend alembic upgrade head

# Verify tables created
docker exec propai-db psql -U postgres -d propai -c "\dt propai_*"
```

---

## Step 7 — Forward ports in VS Code

Terminal → Ports tab → Add Port:

| Port | Service | URL on your laptop |
|------|---------|-------------------|
| 8000 | PropAI API | http://localhost:8000/docs |
| 5432 | PostgreSQL | Use in DBeaver / pgAdmin |
| 5555 | Flower | http://localhost:5555 |

---

## Daily workflow (VS Code)

```bash
# Edit code in VS Code → rebuild just the backend (30 sec)
cd /opt/propai/app
docker build -f infra/docker/Dockerfile -t propai-backend:latest . \
  && docker compose -f /opt/propai/docker-compose.prod.yml restart propai-backend

# Or use Ctrl+Shift+P → Tasks: Run Task → "🔁 Rebuild + restart backend"
```

---

## Useful commands

```bash
# All container status
docker ps

# Stream logs
docker compose -f /opt/propai/docker-compose.prod.yml logs -f propai-backend

# Shell into backend
docker exec -it propai-backend bash

# Shell into PostGIS
docker exec -it propai-db psql -U postgres -d propai

# Check PostGIS works
docker exec propai-db psql -U postgres -d propai -c "SELECT PostGIS_Version();"

# Test connection from backend
docker exec propai-backend python test_connection.py

# Stop everything
docker compose -f /opt/propai/docker-compose.prod.yml down

# Stop + delete volumes (WARNING: deletes all khasra data)
docker compose -f /opt/propai/docker-compose.prod.yml down -v
```

---

## Loading khasra data (when ready)

```bash
# Option A: restore from pg_dump backup
docker exec -i propai-db psql -U postgres -d propai < backup.sql

# Option B: copy dump file into container then restore
docker cp propai_backup.dump propai-db:/tmp/
docker exec propai-db pg_restore -U postgres -d propai /tmp/propai_backup.dump

# After loading — create spatial indexes
docker exec propai-db psql -U postgres -d propai << 'SQL'
CREATE INDEX IF NOT EXISTS idx_khasra_geom ON propai_khasra_parcels USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_khasra_village ON propai_khasra_parcels (village_id);
CREATE INDEX IF NOT EXISTS idx_khasra_ulpin ON propai_khasra_parcels (ulpin);
CREATE INDEX IF NOT EXISTS idx_demography_name ON propai_demography USING GIN (name gin_trgm_ops);
SQL
```

---

## Auto-start on VM reboot

```bash
# Create systemd service
sudo tee /etc/systemd/system/propai.service << 'SERVICE'
[Unit]
Description=PropAI
Requires=docker.service
After=docker.service network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/opt/propai
ExecStart=/usr/bin/docker compose -f docker-compose.prod.yml up -d
ExecStop=/usr/bin/docker compose  -f docker-compose.prod.yml down
TimeoutStartSec=120

[Install]
WantedBy=multi-user.target
SERVICE

sudo systemctl daemon-reload
sudo systemctl enable propai.service
```
