#!/bin/bash
# Quick update and deploy script for RichBooks

set -e

cd "$(dirname "$0")"

echo "🔄 RichBooks Update & Deploy"
echo ""

# Check if .env has real API key
if grep -q "sk-your-openai-api-key-here" .env; then
    echo "❌ ERROR: Please update .env file with your real OpenAI API key!"
    echo "   Edit: nano .env"
    echo "   or:   open -e .env"
    exit 1
fi

# Source the .env file
source .env

if [ -z "$OPENAI_API_KEY" ] || [ "$OPENAI_API_KEY" = "sk-your-openai-api-key-here" ]; then
    echo "❌ ERROR: OPENAI_API_KEY not set or still placeholder"
    exit 1
fi

echo "✓ OpenAI API key found"
echo ""

# Update Kubernetes secret
echo "📝 Updating Kubernetes secret..."
kubectl delete secret openai-secret -n richbooks 2>/dev/null || true
kubectl create secret generic openai-secret \
  --from-literal=OPENAI_API_KEY="$OPENAI_API_KEY" \
  -n richbooks

echo "✓ Secret updated"
echo ""

# Rebuild images in Minikube's Docker
echo "🔨 Rebuilding images in Minikube..."
eval $(minikube docker-env)

docker build -t gcr.io/smart-sales-464807/richbooks-mcp:latest ./mcp
docker build -t gcr.io/smart-sales-464807/richbooks-cfo:latest ./agents/cfo
docker build -t gcr.io/smart-sales-464807/richbooks-bookkeeper:latest ./agents/bookkeeper
docker build -t gcr.io/smart-sales-464807/richbooks-frontend:latest ./frontend

echo "✓ Images rebuilt"
echo ""

# Restart deployments
echo "🔄 Restarting pods..."
kubectl rollout restart deployment -n richbooks

echo "✓ Pods restarted"
echo ""

# Wait for pods
echo "⏳ Waiting for pods to be ready..."
kubectl wait --for=condition=ready pod -l app=mcp -n richbooks --timeout=120s || true
kubectl wait --for=condition=ready pod -l app=cfo-agent -n richbooks --timeout=120s || true
kubectl wait --for=condition=ready pod -l app=bookkeeper-agent -n richbooks --timeout=120s || true
kubectl wait --for=condition=ready pod -l app=frontend -n richbooks --timeout=120s || true

echo ""
echo "📊 Pod Status:"
kubectl get pods -n richbooks

echo ""
echo "🎉 Deployment complete!"
echo ""
echo "🌐 Access the application:"
echo "   minikube service frontend -n richbooks"
echo ""
echo "Or use port-forward:"
echo "   kubectl port-forward -n richbooks svc/frontend 8080:80"
echo "   open http://localhost:8080"
echo ""

