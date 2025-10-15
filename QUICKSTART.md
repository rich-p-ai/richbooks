# RichBooks - Quick Start Guide

## Local Testing (Docker Compose)

### Prerequisites
- Docker and Docker Compose installed
- OpenAI API key
- Python 3.11+ (for test script)

### Steps

1. **Set up environment variables**
   ```bash
   cd richbooks
   cp env.example .env
   # Edit .env and add your OpenAI API key
   ```

2. **Start all services**
   ```bash
   docker-compose up --build
   ```

3. **Wait for services to start** (about 1-2 minutes)
   - Postgres will initialize
   - CSV data will be imported automatically
   - All agents will start up

4. **Access the application**
   - Frontend: http://localhost:8080
   - CFO Agent: http://localhost:8001
   - Bookkeeper Agent: http://localhost:8002
   - MCP Service: http://localhost:8000

5. **Run tests**
   ```bash
   # In a new terminal
   pip install requests
   python test_deployment.py
   ```

### Troubleshooting

**If services fail to start:**
```bash
# Check logs
docker-compose logs postgres
docker-compose logs cfo-agent
docker-compose logs bookkeeper-agent

# Restart all services
docker-compose down
docker-compose up --build
```

**If CSV import fails:**
```bash
# Manually run import
docker-compose run --rm csv-import
```

---

## GKE Deployment

### Prerequisites
- Google Cloud account with GKE cluster
- `kubectl` configured to access your cluster
- `gcloud` CLI installed
- Docker installed
- OpenAI API key

### Quick Deploy

1. **Set your container registry**
   ```bash
   export REGISTRY=gcr.io/YOUR-PROJECT-ID
   ```

2. **Run deployment script**
   ```bash
   cd richbooks
   chmod +x deploy.sh
   ./deploy.sh
   ```

3. **Follow the prompts**
   - Enter your OpenAI API key when prompted
   - Confirm if you want to build/push images

### Manual Deployment Steps

If you prefer manual control:

1. **Create namespace and secrets**
   ```bash
   kubectl create namespace richbooks
   
   kubectl create secret generic postgres-secret \
     --from-literal=POSTGRES_USER=richbooks \
     --from-literal=POSTGRES_PASSWORD=your-secure-password \
     --from-literal=POSTGRES_DB=richbooks \
     -n richbooks
   
   kubectl create secret generic openai-secret \
     --from-literal=OPENAI_API_KEY=sk-your-key-here \
     -n richbooks
   ```

2. **Build and push images**
   ```bash
   # Authenticate with GCR
   gcloud auth configure-docker gcr.io
   
   # Set your registry
   export REGISTRY=gcr.io/YOUR-PROJECT-ID
   
   # Build images
   docker build -t ${REGISTRY}/richbooks-postgres:latest ./postgres
   docker build -t ${REGISTRY}/richbooks-mcp:latest ./mcp
   docker build -t ${REGISTRY}/richbooks-cfo:latest ./agents/cfo
   docker build -t ${REGISTRY}/richbooks-bookkeeper:latest ./agents/bookkeeper
   docker build -t ${REGISTRY}/richbooks-frontend:latest ./frontend
   
   # Push images
   docker push ${REGISTRY}/richbooks-postgres:latest
   docker push ${REGISTRY}/richbooks-mcp:latest
   docker push ${REGISTRY}/richbooks-cfo:latest
   docker push ${REGISTRY}/richbooks-bookkeeper:latest
   docker push ${REGISTRY}/richbooks-frontend:latest
   ```

3. **Update YAML files**
   ```bash
   # Replace YOUR-PROJECT-ID with your actual project ID in all k8s/*.yaml files
   sed -i "s|gcr.io/YOUR-PROJECT-ID|${REGISTRY}|g" k8s/*.yaml
   ```

4. **Deploy to Kubernetes**
   ```bash
   # Deploy in order
   kubectl apply -f k8s/00-namespace.yaml
   kubectl apply -f k8s/02-postgres-statefulset.yaml
   
   # Wait for Postgres
   kubectl wait --for=condition=ready pod -l app=postgres -n richbooks --timeout=300s
   
   # Import CSV data
   kubectl apply -f k8s/03-csv-import-job.yaml
   kubectl wait --for=condition=complete job/csv-import -n richbooks --timeout=300s
   
   # Deploy application services
   kubectl apply -f k8s/04-mcp-deployment.yaml
   kubectl apply -f k8s/05-cfo-deployment.yaml
   kubectl apply -f k8s/06-bookkeeper-deployment.yaml
   kubectl apply -f k8s/07-frontend-deployment.yaml
   
   # Wait for all pods
   kubectl wait --for=condition=ready pod --all -n richbooks --timeout=300s
   ```

5. **Access the application**
   ```bash
   # Port forward to access locally
   kubectl port-forward -n richbooks svc/frontend 8080:80 &
   kubectl port-forward -n richbooks svc/cfo-agent 8001:8000 &
   kubectl port-forward -n richbooks svc/bookkeeper-agent 8002:8000 &
   
   # Open frontend
   open http://localhost:8080
   ```

### Verify Deployment

```bash
# Check all pods are running
kubectl get pods -n richbooks

# Check services
kubectl get services -n richbooks

# View logs
kubectl logs -n richbooks -l app=postgres --tail=50
kubectl logs -n richbooks -l app=cfo-agent --tail=50
kubectl logs -n richbooks -l app=bookkeeper-agent --tail=50
```

---

## Common Tasks

### View Database Contents
```bash
# Connect to Postgres pod
kubectl exec -it -n richbooks postgres-0 -- psql -U richbooks -d richbooks

# Run queries
SELECT COUNT(*) FROM ledger;
SELECT * FROM ledger ORDER BY updated_at DESC LIMIT 10;
\q
```

### Update OpenAI API Key
```bash
# Method 1: Edit secret
kubectl edit secret openai-secret -n richbooks

# Method 2: Delete and recreate
kubectl delete secret openai-secret -n richbooks
kubectl create secret generic openai-secret \
  --from-literal=OPENAI_API_KEY=sk-new-key \
  -n richbooks

# Restart pods to pick up new key
kubectl rollout restart deployment mcp -n richbooks
kubectl rollout restart deployment cfo-agent -n richbooks
kubectl rollout restart deployment bookkeeper-agent -n richbooks
```

### Re-import CSV Data
```bash
# Delete existing job
kubectl delete job csv-import -n richbooks

# Run again
kubectl apply -f k8s/03-csv-import-job.yaml

# Watch progress
kubectl logs -n richbooks -l app=csv-import -f
```

### Scale Services
```bash
# Scale up CFO agents
kubectl scale deployment cfo-agent -n richbooks --replicas=3

# Scale down
kubectl scale deployment cfo-agent -n richbooks --replicas=1
```

---

## Testing

### Manual API Tests

**Test CFO Agent:**
```bash
curl -X POST http://localhost:8001/query \
  -H "Content-Type: application/json" \
  -d '{"prompt": "What is the total revenue this month?"}'
```

**Test Bookkeeper Agent:**
```bash
curl -X POST http://localhost:8002/query \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Show me the last 10 transactions"}'

curl -X POST http://localhost:8002/query \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Add a transaction for $150 for supplies purchased today"}'
```

### Automated Tests
```bash
# Install dependencies
pip install requests

# Run test suite
python test_deployment.py
```

---

## Troubleshooting

### Pods Not Starting
```bash
# Check pod status
kubectl get pods -n richbooks

# Describe pod to see events
kubectl describe pod <pod-name> -n richbooks

# Check logs
kubectl logs <pod-name> -n richbooks
```

### Database Connection Issues
```bash
# Verify Postgres is running
kubectl get pods -n richbooks -l app=postgres

# Check Postgres logs
kubectl logs -n richbooks postgres-0

# Test connection from another pod
kubectl run -it --rm debug --image=postgres:16-alpine -n richbooks -- \
  psql -h postgres-service -U richbooks -d richbooks
```

### OpenAI API Errors
```bash
# Verify secret exists
kubectl get secret openai-secret -n richbooks

# Check if key is set correctly
kubectl get secret openai-secret -n richbooks -o jsonpath='{.data.OPENAI_API_KEY}' | base64 -d

# Check agent logs for API errors
kubectl logs -n richbooks -l app=cfo-agent --tail=100
```

### Image Pull Errors
```bash
# Verify images exist in registry
gcloud container images list --repository=gcr.io/YOUR-PROJECT-ID

# Check if cluster has access to registry
kubectl describe pod <pod-name> -n richbooks

# For GCR, ensure cluster has pull permissions
gcloud projects add-iam-policy-binding YOUR-PROJECT-ID \
  --member=serviceAccount:YOUR-CLUSTER-SA@YOUR-PROJECT-ID.iam.gserviceaccount.com \
  --role=roles/storage.objectViewer
```

---

## Clean Up

### Local (Docker Compose)
```bash
docker-compose down -v  # Removes volumes too
```

### GKE
```bash
# Delete entire namespace (all resources)
kubectl delete namespace richbooks

# Or delete resources individually
kubectl delete -f k8s/
```

---

## Next Steps

1. **Add More Data**: Place additional CSV files in `sample-data/` directory
2. **Customize Agents**: Modify agent instructions in the Python files
3. **Enhance Frontend**: Update HTML/CSS in `frontend/` directory
4. **Add Monitoring**: Integrate Prometheus/Grafana for observability
5. **Set Up Ingress**: Configure ingress controller for external access
6. **Enable HTTPS**: Add TLS certificates for secure access
7. **Implement Authentication**: Add user authentication to frontend
8. **Add Backups**: Set up automated database backups

---

## Support

For issues or questions:
1. Check the logs: `kubectl logs -n richbooks <pod-name>`
2. Review this guide's troubleshooting section
3. Verify all prerequisites are met
4. Ensure OpenAI API key is valid and has credits

---

**Happy bookkeeping! 📚**

