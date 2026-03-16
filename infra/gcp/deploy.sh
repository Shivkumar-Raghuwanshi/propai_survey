#!/bin/bash
# infra/gcp/deploy.sh
# Build propai-survey image, push to Artifact Registry, deploy to GCP VM
#
# Usage:
#   bash infra/gcp/deploy.sh
#   bash infra/gcp/deploy.sh --tag v1.2.0
#   bash infra/gcp/deploy.sh --skip-build    (if image already pushed)

set -e

# ── Config — edit these ───────────────────────────────────────
GCP_PROJECT_ID="your-gcp-project-id"   # ← your GCP project ID
GCP_REGION="asia-south1"                # ← Mumbai region (closest to MP)
GCP_VM_NAME="propai-vm"                 # ← your VM instance name
GCP_VM_ZONE="asia-south1-a"            # ← your VM zone
REGISTRY="${GCP_REGION}-docker.pkg.dev"
IMAGE="${REGISTRY}/${GCP_PROJECT_ID}/propai/propai-survey"
# ─────────────────────────────────────────────────────────────

# Parse args
TAG="${1:-$(git rev-parse --short HEAD 2>/dev/null || echo 'latest')}"
SKIP_BUILD=false
for arg in "$@"; do
    case $arg in
        --tag=*)     TAG="${arg#*=}" ;;
        --tag)       shift; TAG="$1" ;;
        --skip-build)SKIP_BUILD=true ;;
    esac
done

echo ""
echo "🛰️  PropAI Deploy"
echo "===================="
echo "  Project:  $GCP_PROJECT_ID"
echo "  Region:   $GCP_REGION"
echo "  VM:       $GCP_VM_NAME ($GCP_VM_ZONE)"
echo "  Image:    $IMAGE:$TAG"
echo ""

# ── 1. Auth ───────────────────────────────────────────────────
echo "[1] Authenticating to GCP..."
gcloud auth configure-docker "$REGISTRY" --quiet
echo "  ✅ Artifact Registry auth configured"

if [ "$SKIP_BUILD" = false ]; then
    # ── 2. Build ──────────────────────────────────────────────
    echo "[2] Building propai-survey image..."
    docker build \
        -f infra/docker/Dockerfile \
        -t "$IMAGE:$TAG" \
        -t "$IMAGE:latest" \
        --target production \
        --label "git-sha=$(git rev-parse HEAD 2>/dev/null || echo unknown)" \
        --label "build-date=$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
        .
    echo "  ✅ Image built: $IMAGE:$TAG"

    # ── 3. Push ───────────────────────────────────────────────
    echo "[3] Pushing to Artifact Registry..."
    docker push "$IMAGE:$TAG"
    docker push "$IMAGE:latest"
    echo "  ✅ Pushed"
else
    echo "[2] Skipping build (--skip-build)"
    echo "[3] Skipping push (--skip-build)"
fi

# ── 4. Deploy to VM via gcloud SSH ───────────────────────────
echo "[4] Deploying to GCP VM: $GCP_VM_NAME..."

gcloud compute ssh "$GCP_VM_NAME" \
    --zone="$GCP_VM_ZONE" \
    --command="
        set -e
        echo '  Pulling image...'
        gcloud auth configure-docker ${REGISTRY} --quiet
        docker pull ${IMAGE}:${TAG}

        cd /opt/propai

        # Update image tag
        sed -i 's|IMAGE_TAG=.*|IMAGE_TAG=${TAG}|' .env

        echo '  Restarting containers...'
        docker compose -f docker-compose.prod.yml pull
        docker compose -f docker-compose.prod.yml up -d --no-build --remove-orphans

        echo '  Waiting for API health...'
        for i in \$(seq 1 12); do
            curl -sf http://localhost:8000/health && echo '' && break
            echo \"  Attempt \$i/12...\"
            sleep 5
        done

        docker compose -f docker-compose.prod.yml ps
        docker image prune -f --filter 'until=48h'
        echo '✅ Deploy complete: ${TAG}'
    "

echo ""
echo "════════════════════════════════════════"
echo "✅ PropAI deployed!"
echo ""
echo "  API:     https://your-domain.com/docs"
echo "  Health:  https://your-domain.com/health"
echo "  Flower:  https://your-domain.com/flower"
echo "  Image:   $IMAGE:$TAG"
echo "════════════════════════════════════════"
