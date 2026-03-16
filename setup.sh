#!/bin/bash
# setup.sh — One-command setup for MP Agri Audit
# Run: bash setup.sh

set -e
echo ""
echo "🛰️  MP Agri Audit — Setup"
echo "========================="

# ── Check Python ─────────────────────────────────────────────────
python3 --version | grep -q "3\.[1-9][1-9]" || {
    echo "❌ Python 3.11+ required"
    exit 1
}
echo "✅ Python: $(python3 --version)"

# ── Check PostgreSQL ──────────────────────────────────────────────
psql --version > /dev/null 2>&1 && echo "✅ psql found" || echo "⚠️  psql not in PATH (OK if using pgAdmin)"

# ── Create .env ───────────────────────────────────────────────────
if [ ! -f .env ]; then
    cp .env.example .env
    echo "✅ .env created — EDIT with your DB credentials before continuing"
    echo ""
    echo "   Required settings:"
    echo "   DB_NAME=your_database_name"
    echo "   DB_USER=your_username"
    echo "   DB_PASSWORD=your_password"
    echo "   KHASRA_TABLE=your_khasra_table_name"
    echo ""
    read -p "Press Enter after editing .env to continue..."
fi

# ── Install Python packages ───────────────────────────────────────
echo ""
echo "📦 Installing Python packages..."
echo "   (GDAL must be installed first: apt-get install gdal-bin libgdal-dev)"
pip install -r requirements.txt -q
echo "✅ Packages installed"

# ── Discover schema ───────────────────────────────────────────────
echo ""
echo "🔍 Discovering your PostGIS schema..."
python3 discover_schema.py
echo ""
echo "👆 Check that KHASRA_TABLE in .env matches your actual table name"
read -p "Press Enter to continue..."

# ── Test connection ───────────────────────────────────────────────
echo ""
echo "🔌 Testing PostGIS connection..."
python3 test_connection.py

# ── Run migrations ────────────────────────────────────────────────
echo ""
read -p "Create audit tables? (y/n): " confirm
if [ "$confirm" = "y" ]; then
    alembic upgrade head
    echo "✅ Audit tables created"
fi

# ── Create data dirs ──────────────────────────────────────────────
mkdir -p data/satellite data/models data/reports logs
echo "✅ Data directories created"

# ── Start Redis (Docker) ──────────────────────────────────────────
echo ""
read -p "Start Redis via Docker? (y/n): " redis_confirm
if [ "$redis_confirm" = "y" ]; then
    docker run -d --name propai_redis -p 6379:6379 redis:7-alpine
    echo "✅ Redis started on localhost:6379"
fi

echo ""
echo "════════════════════════════════════════"
echo "✅ Setup complete!"
echo ""
echo "Start the API:"
echo "  uvicorn apps.api.main:app --reload"
echo ""
echo "Start satellite worker:"
echo "  celery -A apps.worker.celery_app worker -Q satellite -c 4 --loglevel=info"
echo ""
echo "Start audit worker:"
echo "  celery -A apps.worker.celery_app worker -Q audit,reports -c 2 --loglevel=info"
echo ""
echo "Trigger Kharif 2024 survey:"
echo "  curl -X POST 'http://localhost:8000/api/v1/survey/trigger?season=kharif_2024&year=2024'"
echo ""
echo "API docs: http://localhost:8000/docs"
echo "════════════════════════════════════════"
