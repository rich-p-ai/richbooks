# RichBooks POC - Restaurant Ledger Management System

## Overview
RichBooks is a Kubernetes-based application for managing restaurant ledger data with AI-powered agents for financial insights and data entry operations.

## Architecture

### Components
1. **Postgres Database**: Stores ledger transactions (StatefulSet with persistent storage)
2. **MCP Service**: Natural language to SQL query router using OpenAI
3. **CFO Agent**: Financial insights agent using OpenAI Assistants API
4. **Bookkeeper Agent**: Data entry agent using OpenAI Assistants API  
5. **Frontend**: Simple web interface displaying recent transactions

### Technology Stack
- **Container Orchestration**: Kubernetes (GKE)
- **Database**: PostgreSQL 16
- **Backend**: Python 3.11, FastAPI
- **AI**: OpenAI Assistants API (gpt-4o)
- **Frontend**: Nginx, HTML/JS

## Prerequisites
- Kubernetes cluster (GKE) with kubectl configured
- Docker for building images
- OpenAI API key
- Python 3.11+ for local testing

## Quick Start

### 1. Local Testing with Docker Compose
```bash
# Set your OpenAI API key
export OPENAI_API_KEY=sk-your-key-here

# Start all services
cd richbooks
docker-compose up --build

# Test the frontend
open http://localhost:8080
```

### 2. Deploy to GKE

#### Create Namespace
```bash
kubectl create namespace richbooks
```

#### Create Secrets
```bash
# Postgres credentials
kubectl create secret generic postgres-secret \
  --from-literal=POSTGRES_USER=richbooks \
  --from-literal=POSTGRES_PASSWORD=richbooks123 \
  --from-literal=POSTGRES_DB=richbooks \
  -n richbooks

# OpenAI API key
kubectl create secret generic openai-secret \
  --from-literal=OPENAI_API_KEY=sk-your-actual-key-here \
  -n richbooks
```

#### Build and Push Docker Images
```bash
# Set your container registry (e.g., gcr.io/your-project)
export REGISTRY=gcr.io/your-project-id

# Build all images
docker build -t ${REGISTRY}/richbooks-postgres:latest ./postgres
docker build -t ${REGISTRY}/richbooks-mcp:latest ./mcp
docker build -t ${REGISTRY}/richbooks-cfo:latest ./agents/cfo
docker build -t ${REGISTRY}/richbooks-bookkeeper:latest ./agents/bookkeeper
docker build -t ${REGISTRY}/richbooks-frontend:latest ./frontend

# Push to registry
docker push ${REGISTRY}/richbooks-postgres:latest
docker push ${REGISTRY}/richbooks-mcp:latest
docker push ${REGISTRY}/richbooks-cfo:latest
docker push ${REGISTRY}/richbooks-bookkeeper:latest
docker push ${REGISTRY}/richbooks-frontend:latest
```

#### Deploy to Kubernetes
```bash
# Update image references in k8s/*.yaml files to match your registry

# Deploy all components
kubectl apply -f k8s/

# Wait for pods to be ready
kubectl wait --for=condition=ready pod -l app=postgres -n richbooks --timeout=300s
kubectl wait --for=condition=ready pod -l app=mcp -n richbooks --timeout=300s
kubectl wait --for=condition=ready pod -l app=cfo-agent -n richbooks --timeout=300s
kubectl wait --for=condition=ready pod -l app=bookkeeper-agent -n richbooks --timeout=300s
kubectl wait --for=condition=ready pod -l app=frontend -n richbooks --timeout=300s
```

#### Access the Application
```bash
# Port forward to access services
kubectl port-forward -n richbooks svc/frontend 8080:80 &
kubectl port-forward -n richbooks svc/cfo-agent 8001:8000 &
kubectl port-forward -n richbooks svc/bookkeeper-agent 8002:8000 &

# Open frontend
open http://localhost:8080

# Test CFO agent
curl -X POST http://localhost:8001/query \
  -H "Content-Type: application/json" \
  -d '{"prompt": "What is the total revenue this month?"}'

# Test bookkeeper agent
curl -X POST http://localhost:8002/query \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Add a transaction for $150 for supplies purchased today"}'
```

## CSV Data Import

Place your CSV files in the `sample-data/` directory before building. The Postgres init container will automatically import them on first startup.

Expected CSV format:
- `restaurant_id,amount,description,date`
- Date format: YYYY-MM-DD
- Amount: decimal number

## Testing

Run the test script to verify the deployment:
```bash
python test_deployment.py
```

## Updating OpenAI API Key

```bash
# Edit existing secret
kubectl edit secret openai-secret -n richbooks

# Or delete and recreate
kubectl delete secret openai-secret -n richbooks
kubectl create secret generic openai-secret \
  --from-literal=OPENAI_API_KEY=sk-new-key-here \
  -n richbooks

# Restart pods to pick up new secret
kubectl rollout restart deployment mcp -n richbooks
kubectl rollout restart deployment cfo-agent -n richbooks
kubectl rollout restart deployment bookkeeper-agent -n richbooks
```

## Monitoring and Troubleshooting

```bash
# Check pod status
kubectl get pods -n richbooks

# View logs
kubectl logs -n richbooks -l app=postgres --tail=100
kubectl logs -n richbooks -l app=mcp --tail=100
kubectl logs -n richbooks -l app=cfo-agent --tail=100
kubectl logs -n richbooks -l app=bookkeeper-agent --tail=100
kubectl logs -n richbooks -l app=frontend --tail=100

# Describe pod for issues
kubectl describe pod -n richbooks <pod-name>

# Connect to Postgres
kubectl exec -it -n richbooks postgres-0 -- psql -U richbooks -d richbooks
```

## Security Considerations

- All secrets are stored in Kubernetes secrets (base64 encoded)
- Database credentials are never hardcoded
- Network policies limit inter-pod communication
- SQL injection protection via parameterized queries in agents

## Resource Allocation

- **Postgres**: 2GB RAM, 5GB disk (PVC)
- **MCP**: 512MB RAM, 0.5 CPU
- **Agents**: 512MB RAM each, 0.5 CPU
- **Frontend**: 256MB RAM, 0.25 CPU

## License
MIT

