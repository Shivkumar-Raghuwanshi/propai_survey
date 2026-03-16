# 🛰️ PropAI — Satellite Crop Survey & Land Audit
### Madhya Pradesh | Independent girdawari fraud detection

---

## Stack

```
GCP VM: instance-20260316-203647
├── propai-db       (PostgreSQL 16 + PostGIS 3.4)  port 5432
├── propai-redis    (Redis 7)                       port 6379
├── propai-backend  (FastAPI + Celery)              port 8000
├── propai-worker-satellite
├── propai-worker-audit
├── propai-scheduler
└── propai-flower                                   port 5555
```

---

## Quick start

```bash
# 1. Set up workspace
mkdir -p /opt/propai && cd /opt/propai
git clone https://github.com/your-org/propai.git app
cd app

# 2. Configure
cp .env.example .env && chmod 600 .env
nano .env   # set DB_PASSWORD, JWT_SECRET, SECRET_KEY

# 3. Copy compose files
cp infra/docker/docker-compose.prod.yml /opt/propai/
cp infra/docker/init_db.sql /opt/propai/

# 4. Build backend image
docker build -f infra/docker/Dockerfile -t propai-backend:latest .

# 5. Start everything
cd /opt/propai
docker compose -f docker-compose.prod.yml up -d

# 6. Create audit tables
docker exec propai-backend alembic upgrade head

# 7. Verify
curl http://localhost:8000/health
```

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health + PostGIS version |
| GET | `/api/v1/khasra/by-number?khasra_no=16/1&village_id=99291` | Khasra lookup |
| GET | `/api/v1/khasra/by-ulpin/{ulpin}` | ULPIN lookup |
| GET | `/api/v1/khasra/at-point?lat=23.25&lon=77.41` | GPS → khasra |
| POST | `/api/v1/survey/trigger?season=kharif_2024` | Start satellite survey |
| GET | `/api/v1/survey/progress/{season}` | Per-district progress |
| POST | `/api/v1/audit/run/{season}` | Run fraud detection |
| GET | `/api/v1/audit/discrepancies?season=` | List fraud cases |
| GET | `/api/v1/audit/heatmap/{season}` | District fraud map |
| GET | `/api/v1/audit/trend?seasons=kharif_2022,kharif_2023,kharif_2024` | 5-year trend |
| GET | `/api/v1/reports/girdawari/{district}?season=` | Download CSV |
| GET | `/api/v1/admin/stats` | System stats |

See **DEPLOYMENT.md** for full setup guide.
