#!/bin/bash
# infra/gcp/vm_setup.sh
# One-time setup for GCP VM — installs Docker, Nginx, creates folders.
# Run this after SSHing into the VM for the first time.
#
# From VS Code Remote SSH terminal:
#   bash infra/gcp/vm_setup.sh

set -e

echo ""
echo "🛰️  PropAI — GCP VM Setup"
echo "=========================="

# ── 1. System update ──────────────────────────────────────────
echo "[1] Updating system..."
sudo apt-get update -qq && sudo apt-get upgrade -y -qq

# ── 2. Docker Engine ──────────────────────────────────────────
echo "[2] Installing Docker Engine..."
sudo apt-get install -y -qq ca-certificates curl gnupg

sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | \
    sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg

echo "deb [arch=$(dpkg --print-architecture) \
  signed-by=/etc/apt/keyrings/docker.gpg] \
  https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt-get update -qq
sudo apt-get install -y -qq \
    docker-ce docker-ce-cli containerd.io \
    docker-compose-plugin docker-buildx-plugin

sudo usermod -aG docker $USER
echo "  ✅ Docker $(docker --version | cut -d' ' -f3 | tr -d ',')"

# ── 3. Nginx + Certbot ────────────────────────────────────────
echo "[3] Installing Nginx + Certbot..."
sudo apt-get install -y -qq nginx certbot python3-certbot-nginx
sudo systemctl enable nginx
echo "  ✅ Nginx ready"

# ── 4. Google Cloud SDK ───────────────────────────────────────
echo "[4] Checking gcloud..."
if ! command -v gcloud &>/dev/null; then
    echo "  Installing gcloud..."
    curl -sSL https://sdk.cloud.google.com | bash -s -- --disable-prompts --install-dir=$HOME
    source $HOME/google-cloud-sdk/path.bash.inc
fi
echo "  ✅ gcloud ready"

# Configure Artifact Registry
gcloud auth configure-docker asia-south1-docker.pkg.dev --quiet 2>/dev/null || true

# ── 5. PropAI directories ─────────────────────────────────────
echo "[5] Creating PropAI workspace..."
sudo mkdir -p /opt/propai/{data/{satellite,models,reports},logs}
sudo chown -R $USER:$USER /opt/propai
chmod 755 /opt/propai
echo "  ✅ /opt/propai/ created"

# ── 6. Systemd service ────────────────────────────────────────
echo "[6] Creating systemd service for auto-restart on reboot..."
sudo tee /etc/systemd/system/propai.service > /dev/null << 'SERVICE'
[Unit]
Description=PropAI Satellite Survey Platform
Requires=docker.service
After=docker.service network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/opt/propai
ExecStart=/usr/bin/docker compose -f docker-compose.prod.yml up -d
ExecStop=/usr/bin/docker compose  -f docker-compose.prod.yml down
TimeoutStartSec=120
User=propai_user
Restart=on-failure
RestartSec=15

[Install]
WantedBy=multi-user.target
SERVICE

# Replace propai_user with actual username
sudo sed -i "s/propai_user/$USER/" /etc/systemd/system/propai.service
sudo systemctl daemon-reload
sudo systemctl enable propai.service
echo "  ✅ systemd service enabled"

# ── 7. Firewall ───────────────────────────────────────────────
echo "[7] Firewall rules..."
# Note: GCP VPC firewall rules take precedence over ufw
# Make sure port 80 and 443 are open in GCP Console → VPC → Firewall
sudo ufw allow 22/tcp  comment "SSH"   2>/dev/null || true
sudo ufw allow 80/tcp  comment "HTTP"  2>/dev/null || true
sudo ufw allow 443/tcp comment "HTTPS" 2>/dev/null || true
sudo ufw --force enable 2>/dev/null || true
echo "  ✅ Ports 22, 80, 443 open (check GCP VPC firewall rules too)"

echo ""
echo "════════════════════════════════════════════"
echo "✅ VM setup complete!"
echo ""
echo "Next steps (in VS Code Remote SSH terminal):"
echo ""
echo "  # 1. Clone your repo"
echo "  cd /opt/propai"
echo "  git clone https://github.com/your-org/propai-survey.git propai-survey"
echo ""
echo "  # 2. Create and fill .env"
echo "  cp propai-survey/infra/gcp/.env.production .env"
echo "  nano .env   # fill in Supabase credentials"
echo "  chmod 600 .env"
echo ""
echo "  # 3. Copy docker-compose to /opt/propai"
echo "  cp propai-survey/infra/docker/docker-compose.prod.yml ."
echo ""
echo "  # 4. Build propai-survey image on VM"
echo "  cd propai-survey"
echo "  docker build -f infra/docker/Dockerfile -t propai-survey:latest ."
echo ""
echo "  # 5. Start everything"
echo "  cd /opt/propai && docker compose -f docker-compose.prod.yml up -d"
echo ""
echo "  # 6. Set up SSL"
echo "  sudo cp propai-survey/infra/nginx/propai.conf /etc/nginx/sites-available/propai"
echo "  sudo ln -s /etc/nginx/sites-available/propai /etc/nginx/sites-enabled/"
echo "  sudo certbot --nginx -d your-domain.com"
echo ""
echo "  # Forward ports in VS Code (Terminal → Ports tab):"
echo "  8000 → http://localhost:8000/docs"
echo "  5555 → http://localhost:5555 (Flower)"
echo "════════════════════════════════════════════"
echo ""
echo "⚠️  Log out and log back in for docker group to take effect"
