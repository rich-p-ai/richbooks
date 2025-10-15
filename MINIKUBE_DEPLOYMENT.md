# RichBooks - Minikube Local Deployment Guide

This guide walks you through deploying RichBooks to Minikube for local testing before pushing to GKE with ArgoCD.

---

## Prerequisites

### Install Required Tools

1. **Minikube**
   ```bash
   # macOS
   brew install minikube
   
   # Or download from https://minikube.sigs.k8s.io/docs/start/
   ```

2. **kubectl**
   ```bash
   # macOS
   brew install kubectl
   ```

3. **Docker** (for Minikube driver)
   - Already installed ✓

4. **Verify installations**
   ```bash
   minikube version
   kubectl version --client
   docker --version
   ```

---

## Step 1: Start Minikube

```bash
# Start Minikube with sufficient resources
minikube start --cpus=4 --memory=8192 --disk-size=20g

# Verify it's running
minikube status

# Enable metrics server (optional, for monitoring)
minikube addons enable metrics-server

# Check cluster info
kubectl cluster-info
```

**Expected output:**
```
✓ minikube v1.x.x on Darwin
✓ Using the docker driver based on existing profile
✓ Starting control plane node minikube in cluster minikube
✓ Creating docker container ...
✓ Configuring environment for Kubernetes v1.x.x on Docker
✓ Done! kubectl is now configured to use "minikube" cluster
```

---

## Step 2: Configure Docker to Use Minikube's Registry

This is crucial - it allows you to build images directly in Minikube without pushing to a remote registry.

```bash
# Point your shell to minikube's docker daemon
eval $(minikube docker-env)

# Verify you're using minikube's docker
docker ps | grep minikube
```

**Important:** Run `eval $(minikube docker-env)` in every new terminal session, or add it to your shell profile.

---

## Step 3: Build Docker Images Locally

Since we're using Minikube's Docker daemon, images will be available directly to Kubernetes.

```bash
cd richbooks

# Build all images (this uses minikube's docker)
docker build -t richbooks-postgres:latest ./postgres
docker build -t richbooks-mcp:latest ./mcp
docker build -t richbooks-cfo:latest ./agents/cfo
docker build -t richbooks-bookkeeper:latest ./agents/bookkeeper
docker build -t richbooks-frontend:latest ./frontend

# Verify images are built
docker images | grep richbooks
```

---

## Step 4: Update Kubernetes Manifests for Minikube

Create Minikube-specific manifests that use local images (no registry prefix).

```bash
# Create a minikube-specific k8s directory
mkdir -p k8s-minikube
cp k8s/*.yaml k8s-minikube/

# Update image references to local tags (no registry prefix)
sed -i '' 's|gcr.io/YOUR-PROJECT-ID/||g' k8s-minikube/*.yaml

# Also update imagePullPolicy to Never (use local images only)
sed -i '' 's|imagePullPolicy: Always|imagePullPolicy: Never|g' k8s-minikube/*.yaml
```

Or manually edit the files to use:
- `image: richbooks-postgres:latest`
- `image: richbooks-mcp:latest`
- `image: richbooks-cfo:latest`
- `image: richbooks-bookkeeper:latest`
- `image: richbooks-frontend:latest`

---

## Step 5: Create Secrets

```bash
# Create namespace
kubectl create namespace richbooks

# Create OpenAI secret (use your actual key)
kubectl create secret generic openai-secret \
  --from-literal=OPENAI_API_KEY=sk-your-openai-key-here \
  -n richbooks

# Create Postgres secret
kubectl create secret generic postgres-secret \
  --from-literal=POSTGRES_USER=richbooks \
  --from-literal=POSTGRES_PASSWORD=richbooks123 \
  --from-literal=POSTGRES_DB=richbooks \
  -n richbooks

# Verify secrets were created
kubectl get secrets -n richbooks
```

---

## Step 6: Deploy to Minikube

```bash
# Deploy all components
kubectl apply -f k8s-minikube/00-namespace.yaml
kubectl apply -f k8s-minikube/02-postgres-statefulset.yaml

# Wait for Postgres to be ready
kubectl wait --for=condition=ready pod -l app=postgres -n richbooks --timeout=300s

# Check Postgres is running
kubectl get pods -n richbooks

# Import CSV data
kubectl apply -f k8s-minikube/03-csv-import-job.yaml

# Wait for import to complete
kubectl wait --for=condition=complete job/csv-import -n richbooks --timeout=300s

# Check import logs
kubectl logs -n richbooks -l app=csv-import

# Deploy application services
kubectl apply -f k8s-minikube/04-mcp-deployment.yaml
kubectl apply -f k8s-minikube/05-cfo-deployment.yaml
kubectl apply -f k8s-minikube/06-bookkeeper-deployment.yaml
kubectl apply -f k8s-minikube/07-frontend-deployment.yaml

# Wait for all pods to be ready
kubectl wait --for=condition=ready pod --all -n richbooks --timeout=300s

# Check all pods are running
kubectl get pods -n richbooks
```

**Expected output:**
```
NAME                                READY   STATUS      RESTARTS   AGE
bookkeeper-agent-xxxxxxxxx-xxxxx    1/1     Running     0          1m
cfo-agent-xxxxxxxxx-xxxxx           1/1     Running     0          1m
csv-import-xxxxx                    0/1     Completed   0          2m
frontend-xxxxxxxxx-xxxxx            1/1     Running     0          1m
mcp-xxxxxxxxx-xxxxx                 1/1     Running     0          1m
postgres-0                          1/1     Running     0          3m
```

---

## Step 7: Access Services

### Option A: Using Minikube Service (Easiest)

```bash
# Get the frontend URL
minikube service frontend -n richbooks --url

# Get CFO agent URL
minikube service cfo-agent -n richbooks --url

# Get bookkeeper agent URL
minikube service bookkeeper-agent -n richbooks --url

# Open frontend in browser
minikube service frontend -n richbooks
```

### Option B: Using Port Forwarding

```bash
# Forward frontend
kubectl port-forward -n richbooks svc/frontend 8080:80 &

# Forward CFO agent
kubectl port-forward -n richbooks svc/cfo-agent 8001:8000 &

# Forward bookkeeper agent
kubectl port-forward -n richbooks svc/bookkeeper-agent 8002:8000 &

# Access in browser
open http://localhost:8080
```

### Option C: Using Minikube Tunnel (For LoadBalancer)

```bash
# In a separate terminal (requires sudo)
minikube tunnel

# Then access services at their NodePort or LoadBalancer IPs
kubectl get services -n richbooks
```

---

## Step 8: Test the Deployment

```bash
# Update the test script to use minikube service URLs
# Get the URLs first
FRONTEND_URL=$(minikube service frontend -n richbooks --url)
CFO_URL=$(minikube service cfo-agent -n richbooks --url)
BOOKKEEPER_URL=$(minikube service bookkeeper-agent -n richbooks --url)

echo "Frontend: $FRONTEND_URL"
echo "CFO: $CFO_URL"
echo "Bookkeeper: $BOOKKEEPER_URL"

# Or use localhost with port-forward
# Run the test script
python test_deployment.py
```

### Manual Testing

```bash
# Test CFO agent
curl -X POST $(minikube service cfo-agent -n richbooks --url)/query \
  -H "Content-Type: application/json" \
  -d '{"prompt": "What is the total revenue?"}'

# Test Bookkeeper agent
curl -X POST $(minikube service bookkeeper-agent -n richbooks --url)/query \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Show last 5 transactions"}'
```

---

## Step 9: Monitor and Debug

### View Logs
```bash
# All pods
kubectl logs -n richbooks -l app=postgres --tail=50
kubectl logs -n richbooks -l app=mcp --tail=50
kubectl logs -n richbooks -l app=cfo-agent --tail=50
kubectl logs -n richbooks -l app=bookkeeper-agent --tail=50
kubectl logs -n richbooks -l app=frontend --tail=50

# Follow logs in real-time
kubectl logs -n richbooks -l app=cfo-agent -f
```

### Access Minikube Dashboard
```bash
# Open Kubernetes dashboard
minikube dashboard

# This opens a web UI showing all resources
```

### Check Resource Usage
```bash
# Pod resource usage
kubectl top pods -n richbooks

# Node resource usage
kubectl top nodes
```

### Connect to Postgres
```bash
# Connect to database
kubectl exec -it -n richbooks postgres-0 -- psql -U richbooks -d richbooks

# Run SQL commands
SELECT COUNT(*) FROM ledger;
SELECT * FROM ledger LIMIT 10;
\q
```

---

## Common Issues and Solutions

### Issue 1: Pods in ImagePullBackOff
```bash
# Check if images exist in minikube
eval $(minikube docker-env)
docker images | grep richbooks

# If missing, rebuild images
docker build -t richbooks-cfo:latest ./agents/cfo

# Make sure imagePullPolicy is set to Never
kubectl edit deployment cfo-agent -n richbooks
# Change imagePullPolicy: Always to imagePullPolicy: Never
```

### Issue 2: Pods in CrashLoopBackOff
```bash
# Check logs
kubectl logs -n richbooks <pod-name>

# Check events
kubectl describe pod -n richbooks <pod-name>

# Common causes:
# - Missing secrets (OpenAI API key)
# - Database not ready
# - Resource limits too low
```

### Issue 3: Can't Access Services
```bash
# Check if services are running
kubectl get services -n richbooks

# Check if pods are ready
kubectl get pods -n richbooks

# Try minikube service command
minikube service list -n richbooks

# Or use port-forward
kubectl port-forward -n richbooks svc/frontend 8080:80
```

### Issue 4: Out of Resources
```bash
# Check current resource usage
minikube ssh
free -h
df -h
exit

# Restart minikube with more resources
minikube stop
minikube delete
minikube start --cpus=6 --memory=12288 --disk-size=30g
```

---

## Making Changes and Testing

### Iterative Development Workflow

1. **Make code changes** in your local files

2. **Rebuild the affected image**
   ```bash
   eval $(minikube docker-env)
   docker build -t richbooks-cfo:latest ./agents/cfo
   ```

3. **Restart the deployment**
   ```bash
   kubectl rollout restart deployment cfo-agent -n richbooks
   
   # Or delete the pod to force recreation
   kubectl delete pod -n richbooks -l app=cfo-agent
   ```

4. **Watch the rollout**
   ```bash
   kubectl rollout status deployment cfo-agent -n richbooks
   ```

5. **Test the changes**
   ```bash
   curl -X POST $(minikube service cfo-agent -n richbooks --url)/query \
     -H "Content-Type: application/json" \
     -d '{"prompt": "test query"}'
   ```

---

## Cleanup

### Delete All Resources
```bash
# Delete the namespace (removes all resources)
kubectl delete namespace richbooks

# Verify deletion
kubectl get all -n richbooks
```

### Stop Minikube
```bash
# Stop minikube (preserves state)
minikube stop

# Start again later
minikube start
```

### Delete Minikube Cluster
```bash
# Complete removal
minikube delete

# Start fresh
minikube start --cpus=4 --memory=8192 --disk-size=20g
```

---

## Quick Reference Commands

```bash
# Start minikube
minikube start --cpus=4 --memory=8192

# Use minikube docker
eval $(minikube docker-env)

# Build all images
for dir in postgres mcp agents/cfo agents/bookkeeper frontend; do
  docker build -t richbooks-$(basename $dir):latest ./$dir
done

# Deploy everything
kubectl apply -f k8s-minikube/

# Get service URLs
minikube service list -n richbooks

# Open frontend
minikube service frontend -n richbooks

# View logs
kubectl logs -n richbooks -l app=cfo-agent -f

# Access dashboard
minikube dashboard

# Cleanup
kubectl delete namespace richbooks
minikube stop
```

---

## Next Steps: Preparing for GKE with ArgoCD

Once you've validated everything works on Minikube:

1. ✓ **Minikube testing complete**
2. → **Commit your code to Git** (see ARGOCD_DEPLOYMENT.md)
3. → **Set up ArgoCD** on GKE cluster
4. → **Configure ArgoCD application** pointing to your repo
5. → **Push to main branch** - ArgoCD auto-deploys

See **ARGOCD_DEPLOYMENT.md** for the next steps.

---

## Troubleshooting Resources

- Minikube docs: https://minikube.sigs.k8s.io/docs/
- Kubernetes docs: https://kubernetes.io/docs/
- Check minikube logs: `minikube logs`
- SSH into minikube: `minikube ssh`
- Check Docker inside minikube: `minikube ssh "docker ps"`

---

**Happy local testing! 🚀**

