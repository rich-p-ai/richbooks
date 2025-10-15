# RichBooks - Complete Deployment Commands Reference

This file contains all the commands you'll need to deploy and manage RichBooks.

---

## Quick Commands Cheat Sheet

### Local Development (Docker Compose)

```bash
# Start everything
cd richbooks
export OPENAI_API_KEY=sk-your-key-here
docker-compose up --build

# Stop everything
docker-compose down

# View logs
docker-compose logs -f cfo-agent
docker-compose logs -f bookkeeper-agent
docker-compose logs -f postgres

# Restart a single service
docker-compose restart cfo-agent

# Access database
docker-compose exec postgres psql -U richbooks -d richbooks
```

### GKE Deployment

```bash
# One-command deployment
cd richbooks
export REGISTRY=gcr.io/YOUR-PROJECT-ID
./deploy.sh

# Or step-by-step:

# 1. Create namespace
kubectl create namespace richbooks

# 2. Create secrets
kubectl create secret generic postgres-secret \
  --from-literal=POSTGRES_USER=richbooks \
  --from-literal=POSTGRES_PASSWORD=your-password \
  --from-literal=POSTGRES_DB=richbooks \
  -n richbooks

kubectl create secret generic openai-secret \
  --from-literal=OPENAI_API_KEY=sk-your-key \
  -n richbooks

# 3. Build and push images
export REGISTRY=gcr.io/YOUR-PROJECT-ID
gcloud auth configure-docker gcr.io

docker build -t ${REGISTRY}/richbooks-postgres:latest ./postgres
docker build -t ${REGISTRY}/richbooks-mcp:latest ./mcp
docker build -t ${REGISTRY}/richbooks-cfo:latest ./agents/cfo
docker build -t ${REGISTRY}/richbooks-bookkeeper:latest ./agents/bookkeeper
docker build -t ${REGISTRY}/richbooks-frontend:latest ./frontend

docker push ${REGISTRY}/richbooks-postgres:latest
docker push ${REGISTRY}/richbooks-mcp:latest
docker push ${REGISTRY}/richbooks-cfo:latest
docker push ${REGISTRY}/richbooks-bookkeeper:latest
docker push ${REGISTRY}/richbooks-frontend:latest

# 4. Update YAML files with your registry
sed -i "s|gcr.io/YOUR-PROJECT-ID|${REGISTRY}|g" k8s/*.yaml

# 5. Deploy to Kubernetes
kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/02-postgres-statefulset.yaml
kubectl wait --for=condition=ready pod -l app=postgres -n richbooks --timeout=300s

kubectl apply -f k8s/03-csv-import-job.yaml
kubectl wait --for=condition=complete job/csv-import -n richbooks --timeout=300s

kubectl apply -f k8s/04-mcp-deployment.yaml
kubectl apply -f k8s/05-cfo-deployment.yaml
kubectl apply -f k8s/06-bookkeeper-deployment.yaml
kubectl apply -f k8s/07-frontend-deployment.yaml

kubectl wait --for=condition=ready pod --all -n richbooks --timeout=300s

# 6. Access the application
kubectl port-forward -n richbooks svc/frontend 8080:80 &
kubectl port-forward -n richbooks svc/cfo-agent 8001:8000 &
kubectl port-forward -n richbooks svc/bookkeeper-agent 8002:8000 &

# Open in browser
open http://localhost:8080
```

---

## Monitoring & Debugging

### Check Status
```bash
# All pods
kubectl get pods -n richbooks

# All services
kubectl get services -n richbooks

# All resources
kubectl get all -n richbooks

# Watch pods in real-time
kubectl get pods -n richbooks -w

# Describe a specific pod
kubectl describe pod <pod-name> -n richbooks
```

### View Logs
```bash
# Postgres
kubectl logs -n richbooks postgres-0 --tail=100 -f

# MCP Service
kubectl logs -n richbooks -l app=mcp --tail=100 -f

# CFO Agent
kubectl logs -n richbooks -l app=cfo-agent --tail=100 -f

# Bookkeeper Agent
kubectl logs -n richbooks -l app=bookkeeper-agent --tail=100 -f

# Frontend
kubectl logs -n richbooks -l app=frontend --tail=100 -f

# CSV Import Job
kubectl logs -n richbooks -l app=csv-import --tail=100

# All logs from namespace
kubectl logs -n richbooks --all-containers=true --tail=50
```

### Database Operations
```bash
# Connect to database
kubectl exec -it -n richbooks postgres-0 -- psql -U richbooks -d richbooks

# SQL commands to run inside psql:
SELECT COUNT(*) FROM ledger;
SELECT * FROM ledger ORDER BY updated_at DESC LIMIT 10;
SELECT restaurant_id, SUM(amount) as total FROM ledger GROUP BY restaurant_id;
\d ledger
\q

# Backup database
kubectl exec -n richbooks postgres-0 -- pg_dump -U richbooks richbooks > backup.sql

# Restore database
cat backup.sql | kubectl exec -i -n richbooks postgres-0 -- psql -U richbooks richbooks
```

---

## Testing

### Run Test Suite
```bash
# Install dependencies
pip install requests

# Run tests
python test_deployment.py
```

### Manual API Tests

**Test CFO Agent:**
```bash
# What is total revenue?
curl -X POST http://localhost:8001/query \
  -H "Content-Type: application/json" \
  -d '{"prompt": "What is the total revenue this month?"}'

# Compare restaurants
curl -X POST http://localhost:8001/query \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Compare revenue across all restaurants"}'

# Calculate expenses
curl -X POST http://localhost:8001/query \
  -H "Content-Type: application/json" \
  -d '{"prompt": "What are the total expenses for restaurant 1?"}'
```

**Test Bookkeeper Agent:**
```bash
# View transactions
curl -X POST http://localhost:8002/query \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Show me the last 10 transactions"}'

# Add transaction
curl -X POST http://localhost:8002/query \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Add a transaction for restaurant 1: $99.99 for office supplies on 2024-07-15"}'

# Search transactions
curl -X POST http://localhost:8002/query \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Show all transactions for restaurant 2 in July 2024"}'
```

**Test MCP Service:**
```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Show total transactions by restaurant"}'
```

---

## Secret Management

### View Secrets
```bash
# List secrets
kubectl get secrets -n richbooks

# View secret (base64 encoded)
kubectl get secret openai-secret -n richbooks -o yaml

# Decode secret
kubectl get secret openai-secret -n richbooks -o jsonpath='{.data.OPENAI_API_KEY}' | base64 -d
```

### Update OpenAI API Key
```bash
# Method 1: Edit in-place
kubectl edit secret openai-secret -n richbooks
# (Opens editor - modify the base64 encoded value)

# Method 2: Delete and recreate
kubectl delete secret openai-secret -n richbooks
kubectl create secret generic openai-secret \
  --from-literal=OPENAI_API_KEY=sk-new-key-here \
  -n richbooks

# Restart pods to use new key
kubectl rollout restart deployment mcp -n richbooks
kubectl rollout restart deployment cfo-agent -n richbooks
kubectl rollout restart deployment bookkeeper-agent -n richbooks
```

### Update Postgres Password
```bash
kubectl delete secret postgres-secret -n richbooks
kubectl create secret generic postgres-secret \
  --from-literal=POSTGRES_USER=richbooks \
  --from-literal=POSTGRES_PASSWORD=new-secure-password \
  --from-literal=POSTGRES_DB=richbooks \
  -n richbooks

# Restart Postgres (warning: this will cause downtime)
kubectl delete pod postgres-0 -n richbooks
```

---

## Scaling & Performance

### Scale Deployments
```bash
# Scale up CFO agents
kubectl scale deployment cfo-agent -n richbooks --replicas=3

# Scale up Bookkeeper agents
kubectl scale deployment bookkeeper-agent -n richbooks --replicas=2

# Scale down
kubectl scale deployment cfo-agent -n richbooks --replicas=1

# Auto-scale based on CPU
kubectl autoscale deployment cfo-agent -n richbooks --cpu-percent=70 --min=1 --max=5
```

### Resource Monitoring
```bash
# Pod resource usage
kubectl top pods -n richbooks

# Node resource usage
kubectl top nodes

# Describe resource requests/limits
kubectl describe deployment cfo-agent -n richbooks
```

---

## Updates & Maintenance

### Update Application Code
```bash
# 1. Make code changes
# 2. Rebuild image
docker build -t ${REGISTRY}/richbooks-cfo:latest ./agents/cfo

# 3. Push new image
docker push ${REGISTRY}/richbooks-cfo:latest

# 4. Restart deployment to pull new image
kubectl rollout restart deployment cfo-agent -n richbooks

# 5. Watch rollout
kubectl rollout status deployment cfo-agent -n richbooks
```

### Rolling Update
```bash
# Update image version
kubectl set image deployment/cfo-agent cfo-agent=${REGISTRY}/richbooks-cfo:v2 -n richbooks

# Check rollout status
kubectl rollout status deployment/cfo-agent -n richbooks

# Rollback if needed
kubectl rollout undo deployment/cfo-agent -n richbooks
```

### Re-import CSV Data
```bash
# Delete old job
kubectl delete job csv-import -n richbooks

# Apply again
kubectl apply -f k8s/03-csv-import-job.yaml

# Watch logs
kubectl logs -n richbooks -l app=csv-import -f
```

---

## Cleanup

### Delete Everything
```bash
# Delete entire namespace (removes all resources)
kubectl delete namespace richbooks

# Or delete individual resources
kubectl delete -f k8s/07-frontend-deployment.yaml
kubectl delete -f k8s/06-bookkeeper-deployment.yaml
kubectl delete -f k8s/05-cfo-deployment.yaml
kubectl delete -f k8s/04-mcp-deployment.yaml
kubectl delete -f k8s/03-csv-import-job.yaml
kubectl delete -f k8s/02-postgres-statefulset.yaml
kubectl delete -f k8s/00-namespace.yaml
```

### Delete Docker Compose
```bash
# Stop and remove containers, networks
docker-compose down

# Also remove volumes (DATABASE WILL BE DELETED)
docker-compose down -v

# Remove images
docker-compose down --rmi all
```

---

## Troubleshooting Commands

### Pod Issues
```bash
# If pod is CrashLooping
kubectl logs -n richbooks <pod-name> --previous

# Get events
kubectl get events -n richbooks --sort-by='.lastTimestamp'

# Shell into a running pod
kubectl exec -it -n richbooks <pod-name> -- /bin/sh

# Run a debug pod
kubectl run -it --rm debug --image=alpine -n richbooks -- sh
```

### Network Issues
```bash
# Test connectivity to Postgres
kubectl run -it --rm debug --image=postgres:16-alpine -n richbooks -- \
  psql -h postgres-service -U richbooks -d richbooks

# Test connectivity to CFO agent
kubectl run -it --rm debug --image=curlimages/curl -n richbooks -- \
  curl http://cfo-agent:8000/health

# Check DNS resolution
kubectl run -it --rm debug --image=busybox -n richbooks -- \
  nslookup postgres-service
```

### Image Issues
```bash
# List images in GCR
gcloud container images list --repository=${REGISTRY}

# Delete old images
gcloud container images delete ${REGISTRY}/richbooks-cfo:old-tag

# Re-pull image
kubectl delete pod <pod-name> -n richbooks
```

---

## Performance Tuning

### Increase Resources
```bash
# Edit deployment
kubectl edit deployment cfo-agent -n richbooks

# Or patch directly
kubectl patch deployment cfo-agent -n richbooks -p '
{
  "spec": {
    "template": {
      "spec": {
        "containers": [{
          "name": "cfo-agent",
          "resources": {
            "requests": {"memory": "512Mi", "cpu": "500m"},
            "limits": {"memory": "1Gi", "cpu": "1000m"}
          }
        }]
      }
    }
  }
}'
```

### Optimize Postgres
```bash
# Connect to Postgres
kubectl exec -it -n richbooks postgres-0 -- psql -U richbooks -d richbooks

# Run VACUUM
VACUUM ANALYZE ledger;

# Check table size
SELECT pg_size_pretty(pg_total_relation_size('ledger'));

# Check slow queries
SELECT * FROM pg_stat_statements ORDER BY total_time DESC LIMIT 10;
```

---

## Useful One-Liners

```bash
# Get all pod IPs
kubectl get pods -n richbooks -o wide

# Watch pod status continuously
watch kubectl get pods -n richbooks

# Get all container images in use
kubectl get pods -n richbooks -o jsonpath='{.items[*].spec.containers[*].image}' | tr ' ' '\n' | sort -u

# Count total transactions
kubectl exec -n richbooks postgres-0 -- psql -U richbooks -d richbooks -c "SELECT COUNT(*) FROM ledger;"

# Restart all deployments
kubectl rollout restart deployment -n richbooks

# Get resource requests/limits for all pods
kubectl get pods -n richbooks -o custom-columns=NAME:.metadata.name,CPU_REQ:.spec.containers[0].resources.requests.cpu,MEM_REQ:.spec.containers[0].resources.requests.memory

# Port forward all services at once
kubectl port-forward -n richbooks svc/frontend 8080:80 & \
kubectl port-forward -n richbooks svc/cfo-agent 8001:8000 & \
kubectl port-forward -n richbooks svc/bookkeeper-agent 8002:8000 &
```

---

## Production Checklist

Before going to production:

- [ ] Change default Postgres password in secrets
- [ ] Use a secure, production-grade OpenAI API key
- [ ] Enable resource limits and requests for all pods
- [ ] Set up persistent volume backups
- [ ] Configure monitoring (Prometheus/Grafana)
- [ ] Set up log aggregation (ELK/Loki)
- [ ] Enable network policies
- [ ] Configure ingress with TLS
- [ ] Set up automated backups for Postgres
- [ ] Enable pod disruption budgets
- [ ] Configure horizontal pod autoscaling
- [ ] Set up health check dashboards
- [ ] Document runbooks for common issues
- [ ] Test disaster recovery procedures
- [ ] Enable audit logging
- [ ] Set up alerting for critical issues

---

**For more details, see README.md and QUICKSTART.md**

