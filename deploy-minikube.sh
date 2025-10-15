#!/bin/bash
# RichBooks Minikube Deployment Script
# Deploys to local minikube using the same registry as GKE cluster

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║    RichBooks Minikube Deployment (GCR Registry)           ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
echo ""

# Check prerequisites
check_command() {
    if ! command -v $1 &> /dev/null; then
        echo -e "${RED}✗ $1 is not installed${NC}"
        exit 1
    fi
    echo -e "${GREEN}✓ $1 is installed${NC}"
}

echo "Checking prerequisites..."
check_command minikube
check_command kubectl
check_command docker
check_command gcloud

# Get GCP project from gcloud config
GCP_PROJECT=$(gcloud config get-value project 2>/dev/null)

if [ -z "$GCP_PROJECT" ]; then
    echo -e "${RED}✗ No GCP project configured${NC}"
    echo "Run: gcloud config set project YOUR-PROJECT-ID"
    exit 1
fi

REGISTRY="gcr.io/${GCP_PROJECT}"
echo -e "${GREEN}✓ Using registry: ${REGISTRY}${NC}"
echo ""

# Check if minikube is running
echo "Checking Minikube status..."
if ! minikube status &> /dev/null; then
    echo -e "${YELLOW}Minikube is not running. Starting...${NC}"
    minikube start --cpus=4 --memory=8192 --disk-size=20g
    echo -e "${GREEN}✓ Minikube started${NC}"
else
    echo -e "${GREEN}✓ Minikube is running${NC}"
fi
echo ""

# Authenticate with GCR
echo "Authenticating with GCR..."
gcloud auth configure-docker gcr.io --quiet
echo -e "${GREEN}✓ GCR authentication configured${NC}"
echo ""

# Build images
echo -e "${BLUE}Building Docker images...${NC}"
echo ""

docker build -t ${REGISTRY}/richbooks-postgres:latest ./postgres
echo -e "${GREEN}✓ Built postgres image${NC}"

docker build -t ${REGISTRY}/richbooks-mcp:latest ./mcp
echo -e "${GREEN}✓ Built mcp image${NC}"

docker build -t ${REGISTRY}/richbooks-cfo:latest ./agents/cfo
echo -e "${GREEN}✓ Built cfo image${NC}"

docker build -t ${REGISTRY}/richbooks-bookkeeper:latest ./agents/bookkeeper
echo -e "${GREEN}✓ Built bookkeeper image${NC}"

docker build -t ${REGISTRY}/richbooks-frontend:latest ./frontend
echo -e "${GREEN}✓ Built frontend image${NC}"
echo ""

# Option to push images
read -p "Push images to GCR? (y/N): " PUSH_IMAGES
echo ""

if [[ $PUSH_IMAGES =~ ^[Yy]$ ]]; then
    echo "Pushing images to GCR..."
    docker push ${REGISTRY}/richbooks-postgres:latest
    docker push ${REGISTRY}/richbooks-mcp:latest
    docker push ${REGISTRY}/richbooks-cfo:latest
    docker push ${REGISTRY}/richbooks-bookkeeper:latest
    docker push ${REGISTRY}/richbooks-frontend:latest
    echo -e "${GREEN}✓ Images pushed to GCR${NC}"
    echo ""
fi

# Create k8s-minikube directory with updated manifests
echo "Preparing Kubernetes manifests for Minikube..."
rm -rf k8s-minikube
mkdir -p k8s-minikube
cp k8s/*.yaml k8s-minikube/

# Update image references
for file in k8s-minikube/*.yaml; do
    sed -i '' "s|gcr.io/YOUR-PROJECT-ID|${REGISTRY}|g" "$file"
done

echo -e "${GREEN}✓ Manifests prepared${NC}"
echo ""

# Configure minikube to pull from GCR
echo "Configuring Minikube to use GCR..."
minikube addons enable registry-creds

# Set GCR credentials in minikube
kubectl create secret docker-registry gcr-json-key \
  --docker-server=gcr.io \
  --docker-username=_json_key \
  --docker-password="$(cat ~/.config/gcloud/application_default_credentials.json 2>/dev/null || echo '{}')" \
  --docker-email=user@example.com \
  -n default --dry-run=client -o yaml | kubectl apply -f - || true

echo -e "${GREEN}✓ Minikube configured for GCR${NC}"
echo ""

# Check for OpenAI API key
if [ -f .env ]; then
    source .env
fi

if [ -z "$OPENAI_API_KEY" ]; then
    echo -e "${YELLOW}OpenAI API key not found in .env file${NC}"
    read -p "Enter your OpenAI API key: " OPENAI_API_KEY
    echo ""
fi

# Create namespace
echo "Creating namespace and secrets..."
kubectl create namespace richbooks --dry-run=client -o yaml | kubectl apply -f -

# Create secrets
kubectl create secret generic openai-secret \
  --from-literal=OPENAI_API_KEY="$OPENAI_API_KEY" \
  -n richbooks \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl create secret generic postgres-secret \
  --from-literal=POSTGRES_USER=richbooks \
  --from-literal=POSTGRES_PASSWORD=richbooks123 \
  --from-literal=POSTGRES_DB=richbooks \
  -n richbooks \
  --dry-run=client -o yaml | kubectl apply -f -

echo -e "${GREEN}✓ Secrets created${NC}"
echo ""

# Deploy PostgreSQL
echo "Deploying PostgreSQL..."
kubectl apply -f k8s-minikube/02-postgres-statefulset.yaml
echo -e "${YELLOW}Waiting for PostgreSQL to be ready...${NC}"
kubectl wait --for=condition=ready pod -l app=postgres -n richbooks --timeout=300s
echo -e "${GREEN}✓ PostgreSQL is ready${NC}"
echo ""

# Import CSV data
echo "Importing CSV data..."
kubectl apply -f k8s-minikube/03-csv-import-job.yaml
echo -e "${YELLOW}Waiting for CSV import to complete...${NC}"
kubectl wait --for=condition=complete job/csv-import -n richbooks --timeout=300s || true
echo -e "${GREEN}✓ CSV import completed${NC}"

# Check import logs
echo ""
echo "CSV Import logs:"
kubectl logs -n richbooks -l app=csv-import --tail=20
echo ""

# Deploy application services
echo "Deploying application services..."
kubectl apply -f k8s-minikube/04-mcp-deployment.yaml
kubectl apply -f k8s-minikube/05-cfo-deployment.yaml
kubectl apply -f k8s-minikube/06-bookkeeper-deployment.yaml
kubectl apply -f k8s-minikube/07-frontend-deployment.yaml
echo -e "${GREEN}✓ Services deployed${NC}"
echo ""

# Wait for all pods
echo "Waiting for all pods to be ready..."
kubectl wait --for=condition=ready pod -l app=mcp -n richbooks --timeout=300s
kubectl wait --for=condition=ready pod -l app=cfo-agent -n richbooks --timeout=300s
kubectl wait --for=condition=ready pod -l app=bookkeeper-agent -n richbooks --timeout=300s
kubectl wait --for=condition=ready pod -l app=frontend -n richbooks --timeout=300s
echo -e "${GREEN}✓ All pods are ready${NC}"
echo ""

# Display status
echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║  Deployment Complete!                                      ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
echo ""

kubectl get pods -n richbooks
echo ""
kubectl get services -n richbooks
echo ""

# Get service URLs
echo -e "${GREEN}Service URLs:${NC}"
echo ""

FRONTEND_URL=$(minikube service frontend -n richbooks --url 2>/dev/null)
CFO_URL=$(minikube service cfo-agent -n richbooks --url 2>/dev/null)
BOOKKEEPER_URL=$(minikube service bookkeeper-agent -n richbooks --url 2>/dev/null)

echo "Frontend:   ${FRONTEND_URL}"
echo "CFO Agent:  ${CFO_URL}"
echo "Bookkeeper: ${BOOKKEEPER_URL}"
echo ""

# Access instructions
echo -e "${YELLOW}To access the application:${NC}"
echo ""
echo "Option 1: Use Minikube service URLs above"
echo ""
echo "Option 2: Port forward"
echo "  kubectl port-forward -n richbooks svc/frontend 8080:80 &"
echo "  kubectl port-forward -n richbooks svc/cfo-agent 8001:8000 &"
echo "  kubectl port-forward -n richbooks svc/bookkeeper-agent 8002:8000 &"
echo "  open http://localhost:8080"
echo ""
echo "Option 3: Open in browser directly"
echo "  minikube service frontend -n richbooks"
echo ""

# Offer to open frontend
read -p "Open frontend in browser now? (Y/n): " OPEN_BROWSER
if [[ ! $OPEN_BROWSER =~ ^[Nn]$ ]]; then
    minikube service frontend -n richbooks
fi

echo ""
echo -e "${GREEN}✓ RichBooks is now running on Minikube!${NC}"
echo ""
echo "Useful commands:"
echo "  kubectl get pods -n richbooks"
echo "  kubectl logs -n richbooks -l app=cfo-agent -f"
echo "  minikube dashboard"
echo "  kubectl delete namespace richbooks  # To cleanup"
echo ""

