#!/bin/bash
# infra/gcp/iam_setup.sh
# Creates GCP service accounts and assigns minimum required permissions.
#
# Run ONCE from your local machine (requires gcloud with Owner role):
#   bash infra/gcp/iam_setup.sh

set -e

# ── Config — edit these ───────────────────────────────────────
GCP_PROJECT_ID="your-gcp-project-id"   # ← your project ID
GCP_REGION="asia-south1"
# ─────────────────────────────────────────────────────────────

echo ""
echo "🔐 PropAI — GCP IAM Setup"
echo "=========================="

# ── 1. Enable required APIs ───────────────────────────────────
echo "[1] Enabling GCP APIs..."
gcloud services enable \
    compute.googleapis.com \
    artifactregistry.googleapis.com \
    cloudresourcemanager.googleapis.com \
    --project="$GCP_PROJECT_ID"
echo "  ✅ APIs enabled"

# ── 2. Create Artifact Registry repository ────────────────────
echo "[2] Creating Artifact Registry repo..."
gcloud artifacts repositories create propai \
    --repository-format=docker \
    --location="$GCP_REGION" \
    --description="PropAI Docker images" \
    --project="$GCP_PROJECT_ID" 2>/dev/null || echo "  (already exists)"
echo "  ✅ Registry: ${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT_ID}/propai"

# ── 3. Service account for GitHub Actions CI/CD ───────────────
echo "[3] Creating GitHub Actions service account..."
SA_CI="propai-cicd@${GCP_PROJECT_ID}.iam.gserviceaccount.com"

gcloud iam service-accounts create propai-cicd \
    --display-name="PropAI CI/CD (GitHub Actions)" \
    --project="$GCP_PROJECT_ID" 2>/dev/null || echo "  (already exists)"

# CI/CD needs: push images + SSH into VM
gcloud projects add-iam-policy-binding "$GCP_PROJECT_ID" \
    --member="serviceAccount:$SA_CI" \
    --role="roles/artifactregistry.writer" --quiet

gcloud projects add-iam-policy-binding "$GCP_PROJECT_ID" \
    --member="serviceAccount:$SA_CI" \
    --role="roles/compute.osLogin" --quiet

echo "  ✅ Service account: $SA_CI"

# Generate key for GitHub Actions secret
KEY_FILE="propai-cicd-key.json"
gcloud iam service-accounts keys create "$KEY_FILE" \
    --iam-account="$SA_CI" \
    --project="$GCP_PROJECT_ID"
echo "  ✅ Key saved: $KEY_FILE"
echo ""
echo "  ⚠️  Add this file content to GitHub Secret: GCP_SA_KEY"
echo "  cat $KEY_FILE | base64"

# ── 4. VM service account for pulling images ──────────────────
echo ""
echo "[4] Granting VM service account Artifact Registry read access..."
# The VM uses its default Compute Engine service account
# Grant it permission to pull images
VM_SA="$(gcloud compute instances describe propai-vm \
    --zone="${GCP_REGION}-a" \
    --format='value(serviceAccounts[0].email)' \
    --project="$GCP_PROJECT_ID" 2>/dev/null || echo 'not-found')"

if [ "$VM_SA" != "not-found" ]; then
    gcloud projects add-iam-policy-binding "$GCP_PROJECT_ID" \
        --member="serviceAccount:$VM_SA" \
        --role="roles/artifactregistry.reader" --quiet
    echo "  ✅ VM service account can pull images"
else
    echo "  ⚠️  VM not found — grant roles/artifactregistry.reader to VM service account manually"
fi

echo ""
echo "════════════════════════════════════════"
echo "✅ IAM setup complete!"
echo ""
echo "GitHub Secrets to add (Settings → Secrets → Actions):"
echo "  GCP_PROJECT_ID   = $GCP_PROJECT_ID"
echo "  GCP_REGION       = $GCP_REGION"
echo "  GCP_VM_NAME      = propai-vm"
echo "  GCP_VM_ZONE      = ${GCP_REGION}-a"
echo "  GCP_SA_KEY       = (contents of $KEY_FILE, base64 encoded)"
echo "  GCP_SSH_PRIVATE_KEY = (your SSH private key for the VM)"
echo "════════════════════════════════════════"
