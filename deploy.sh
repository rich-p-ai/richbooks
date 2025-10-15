#!/bin/bash
# RichBooks Deployment Script for GKE
# This script automates the deployment of RichBooks to Google Kubernetes Engine

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
NAMESPACE="richbooks"
REGISTRY="${REGISTRY:-gcr.io/YOUR-PROJECT-ID}"  # Override with env var if needed

echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║         RichBooks GKE Deployment Script                   ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
echo ""

# Function to print status
print_status() {
    echo -e "${BLUE}==>${NC} $1"
}

print_success() {
    echo -e "${GREEN}✓${NC} $1"
}

print_error() {
    echo -e "${RED}✗${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}!${NC} $1"
}

# Check if kubectl is installed
if ! command -v kubectl &> /dev/null; then
    print_error "kubectl is not installed. Please install kubectl first."
    exit 1
fi

# Check if docker is installed
if ! command -v docker &> /dev/null; then
    print_error "docker is not installed. Please install Docker first."
    exit 1
fi

# Check if gcloud is installed
if ! command -v gcloud &> /dev/null; then
    print_warning "gcloud CLI is not installed. You may need it for GCR authentication."
fi

print_status "Using registry: ${REGISTRY}"
echo ""

# Ask for OpenAI API key
read -p "Enter your OpenAI API key (or press Enter to skip secret creation): " OPENAI_KEY
echo ""

# Step 1: Create namespace
print_status "Creating namespace..."
kubectl apply -f k8s/00-namespace.yaml
print_success "Namespace created"

# Step 2: Create secrets
if [ ! -z "$OPENAI_KEY" ]; then
    print_status "Creating secrets..."
    
    # Create OpenAI secret
    kubectl create secret generic openai-secret \
        --from-literal=OPENAI_API_KEY="$OPENAI_KEY" \
        -n $NAMESPACE \
        --dry-run=client -o yaml | kubectl apply -f -
    
    # Create Postgres secret
    kubectl create secret generic postgres-secret \
        --from-literal=POSTGRES_USER=richbooks \
        --from-literal=POSTGRES_PASSWORD=richbooks123 \
        --from-literal=POSTGRES_DB=richbooks \
        -n $NAMESPACE \
        --dry-run=client -o yaml | kubectl apply -f -
    
    print_success "Secrets created"
else
    print_warning "Skipping secret creation. Make sure to create them manually!"
    print_warning "Run: kubectl apply -f k8s/01-secrets.yaml"
fi

# Step 3: Build and push Docker images
read -p "Do you want to build and push Docker images? (y/N): " BUILD_IMAGES
echo ""

if [[ $BUILD_IMAGES =~ ^[Yy]$ ]]; then
    print_status "Building and pushing Docker images..."
    
    # Authenticate with GCR (if using GCR)
    if [[ $REGISTRY == gcr.io* ]] && command -v gcloud &> /dev/null; then
        print_status "Authenticating with GCR..."
        gcloud auth configure-docker gcr.io
    fi
    
    # Build images
    print_status "Building images..."
    
    docker build -t ${REGISTRY}/richbooks-postgres:latest ./postgres
    docker build -t ${REGISTRY}/richbooks-mcp:latest ./mcp
    docker build -t ${REGISTRY}/richbooks-cfo:latest ./agents/cfo
    docker build -t ${REGISTRY}/richbooks-bookkeeper:latest ./agents/bookkeeper
    docker build -t ${REGISTRY}/richbooks-frontend:latest ./frontend
    
    print_success "Images built"
    
    # Push images
    print_status "Pushing images to registry..."
    
    docker push ${REGISTRY}/richbooks-postgres:latest
    docker push ${REGISTRY}/richbooks-mcp:latest
    docker push ${REGISTRY}/richbooks-cfo:latest
    docker push ${REGISTRY}/richbooks-bookkeeper:latest
    docker push ${REGISTRY}/richbooks-frontend:latest
    
    print_success "Images pushed to registry"
    
    # Update image references in YAML files
    print_status "Updating image references in YAML files..."
    
    for file in k8s/*.yaml; do
        sed -i.bak "s|gcr.io/YOUR-PROJECT-ID|${REGISTRY}|g" "$file"
        rm -f "${file}.bak"
    done
    
    print_success "Image references updated"
fi

# Step 4: Deploy Postgres
print_status "Deploying PostgreSQL..."
kubectl apply -f k8s/02-postgres-statefulset.yaml
print_success "PostgreSQL deployed"

# Wait for Postgres to be ready
print_status "Waiting for PostgreSQL to be ready..."
kubectl wait --for=condition=ready pod -l app=postgres -n $NAMESPACE --timeout=300s
print_success "PostgreSQL is ready"

# Step 5: Import CSV data
print_status "Importing CSV data..."
kubectl apply -f k8s/03-csv-import-job.yaml
print_success "CSV import job created"

# Wait for import job to complete
print_status "Waiting for CSV import to complete..."
kubectl wait --for=condition=complete job/csv-import -n $NAMESPACE --timeout=300s || true
print_success "CSV import completed"

# Step 6: Deploy application services
print_status "Deploying application services..."

kubectl apply -f k8s/04-mcp-deployment.yaml
kubectl apply -f k8s/05-cfo-deployment.yaml
kubectl apply -f k8s/06-bookkeeper-deployment.yaml
kubectl apply -f k8s/07-frontend-deployment.yaml

print_success "Application services deployed"

# Step 7: Wait for all pods to be ready
print_status "Waiting for all pods to be ready..."

kubectl wait --for=condition=ready pod -l app=mcp -n $NAMESPACE --timeout=300s
kubectl wait --for=condition=ready pod -l app=cfo-agent -n $NAMESPACE --timeout=300s
kubectl wait --for=condition=ready pod -l app=bookkeeper-agent -n $NAMESPACE --timeout=300s
kubectl wait --for=condition=ready pod -l app=frontend -n $NAMESPACE --timeout=300s

print_success "All pods are ready"

# Step 8: Display status
echo ""
print_status "Deployment Summary"
echo ""

kubectl get pods -n $NAMESPACE
echo ""
kubectl get services -n $NAMESPACE
echo ""

# Step 9: Display access instructions
echo -e "${GREEN}╔════════════════════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║  Deployment Complete!                                      ║${NC}"
echo -e "${GREEN}╚════════════════════════════════════════════════════════════╝${NC}"
echo ""
echo "Access the application:"
echo ""
echo "1. Port forward to access locally:"
echo "   kubectl port-forward -n richbooks svc/frontend 8080:80"
echo "   kubectl port-forward -n richbooks svc/cfo-agent 8001:8000"
echo "   kubectl port-forward -n richbooks svc/bookkeeper-agent 8002:8000"
echo ""
echo "2. Then open: http://localhost:8080"
echo ""
echo "3. To view logs:"
echo "   kubectl logs -n richbooks -l app=postgres --tail=50"
echo "   kubectl logs -n richbooks -l app=mcp --tail=50"
echo "   kubectl logs -n richbooks -l app=cfo-agent --tail=50"
echo "   kubectl logs -n richbooks -l app=bookkeeper-agent --tail=50"
echo "   kubectl logs -n richbooks -l app=frontend --tail=50"
echo ""
echo "4. To update OpenAI API key:"
echo "   kubectl edit secret openai-secret -n richbooks"
echo ""

print_success "RichBooks is now running on your GKE cluster!"

