# RichBooks - ArgoCD GitOps Deployment to GKE

This guide covers deploying RichBooks to GKE using ArgoCD for GitOps-based continuous deployment.

---

## Overview

```
┌─────────────────┐
│  Git Repository │  ← Push changes here
│   (main branch) │
└────────┬────────┘
         │
         │ ArgoCD monitors
         │
         ▼
┌─────────────────┐
│     ArgoCD      │  ← Detects changes
│   (on GKE)      │
└────────┬────────┘
         │
         │ Syncs automatically
         │
         ▼
┌─────────────────┐
│   GKE Cluster   │  ← RichBooks running
│  (richbooks ns) │
└─────────────────┘
```

---

## Prerequisites

1. **GKE Cluster** - Running and accessible
2. **kubectl** - Configured for your GKE cluster
3. **Git Repository** - GitHub, GitLab, or similar
4. **Container Registry** - GCR, Docker Hub, or other
5. **Minikube Testing** - Completed successfully

---

## Part 1: Prepare Your Git Repository

### Step 1: Initialize Git Repository

```bash
cd richbooks

# Initialize git if not already done
git init

# Add gitignore
cat > .gitignore << 'EOF'
# Python
__pycache__/
*.pyc
*.pyo
.Python
venv/
env/

# Environment
.env
.env.local

# IDE
.vscode/
.idea/
.DS_Store

# Kubernetes generated files
k8s-minikube/
*.yaml.bak
EOF

# Add all files
git add .

# Commit
git commit -m "Initial commit: RichBooks POC with Kubernetes manifests"
```

### Step 2: Create Separate Manifests for Production

Create production-ready manifests (without local references):

```bash
# Create production k8s directory
mkdir -p k8s-production
cp k8s/*.yaml k8s-production/

# Update for production (using your actual registry)
export REGISTRY=gcr.io/YOUR-PROJECT-ID

sed -i '' "s|gcr.io/YOUR-PROJECT-ID|${REGISTRY}|g" k8s-production/*.yaml
sed -i '' 's|imagePullPolicy: Never|imagePullPolicy: Always|g' k8s-production/*.yaml

# Commit changes
git add k8s-production/
git commit -m "Add production Kubernetes manifests"
```

### Step 3: Push to Remote Repository

```bash
# Add remote (GitHub example)
git remote add origin https://github.com/YOUR-USERNAME/richbooks.git

# Create main branch and push
git branch -M main
git push -u origin main
```

---

## Part 2: Build and Push Docker Images to GCR

### Step 1: Authenticate with GCR

```bash
# Configure Docker to use gcloud credentials
gcloud auth configure-docker gcr.io

# Verify GCP project
gcloud config get-value project

# Set project if needed
gcloud config set project YOUR-PROJECT-ID
```

### Step 2: Build and Tag Images

```bash
cd richbooks
export REGISTRY=gcr.io/YOUR-PROJECT-ID

# Build all images with production tags
docker build -t ${REGISTRY}/richbooks-postgres:latest \
             -t ${REGISTRY}/richbooks-postgres:v1.0 \
             ./postgres

docker build -t ${REGISTRY}/richbooks-mcp:latest \
             -t ${REGISTRY}/richbooks-mcp:v1.0 \
             ./mcp

docker build -t ${REGISTRY}/richbooks-cfo:latest \
             -t ${REGISTRY}/richbooks-cfo:v1.0 \
             ./agents/cfo

docker build -t ${REGISTRY}/richbooks-bookkeeper:latest \
             -t ${REGISTRY}/richbooks-bookkeeper:v1.0 \
             ./agents/bookkeeper

docker build -t ${REGISTRY}/richbooks-frontend:latest \
             -t ${REGISTRY}/richbooks-frontend:v1.0 \
             ./frontend
```

### Step 3: Push Images to GCR

```bash
# Push all images
docker push ${REGISTRY}/richbooks-postgres:latest
docker push ${REGISTRY}/richbooks-postgres:v1.0

docker push ${REGISTRY}/richbooks-mcp:latest
docker push ${REGISTRY}/richbooks-mcp:v1.0

docker push ${REGISTRY}/richbooks-cfo:latest
docker push ${REGISTRY}/richbooks-cfo:v1.0

docker push ${REGISTRY}/richbooks-bookkeeper:latest
docker push ${REGISTRY}/richbooks-bookkeeper:v1.0

docker push ${REGISTRY}/richbooks-frontend:latest
docker push ${REGISTRY}/richbooks-frontend:v1.0

# Verify images are in GCR
gcloud container images list --repository=${REGISTRY}
```

---

## Part 3: Install ArgoCD on GKE

### Step 1: Create ArgoCD Namespace

```bash
# Switch to GKE cluster context
kubectl config use-context YOUR-GKE-CLUSTER

# Create namespace
kubectl create namespace argocd

# Install ArgoCD
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml

# Wait for ArgoCD pods to be ready
kubectl wait --for=condition=ready pod --all -n argocd --timeout=300s

# Check ArgoCD pods
kubectl get pods -n argocd
```

### Step 2: Access ArgoCD UI

```bash
# Get initial admin password
ARGOCD_PASSWORD=$(kubectl -n argocd get secret argocd-initial-admin-secret \
  -o jsonpath="{.data.password}" | base64 -d)

echo "ArgoCD Admin Password: $ARGOCD_PASSWORD"

# Port forward to access UI
kubectl port-forward svc/argocd-server -n argocd 8443:443

# Open in browser
open https://localhost:8443

# Login:
# Username: admin
# Password: (from above command)
```

### Step 3: Install ArgoCD CLI (Optional)

```bash
# macOS
brew install argocd

# Or download from https://github.com/argoproj/argo-cd/releases

# Login via CLI
argocd login localhost:8443 --username admin --password $ARGOCD_PASSWORD --insecure

# Change password
argocd account update-password
```

---

## Part 4: Configure ArgoCD Application

### Step 1: Create ArgoCD Application Manifest

```bash
cat > argocd-application.yaml << 'EOF'
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: richbooks
  namespace: argocd
spec:
  project: default
  
  # Source: Your Git repository
  source:
    repoURL: https://github.com/YOUR-USERNAME/richbooks.git
    targetRevision: main
    path: k8s-production  # Path to Kubernetes manifests
  
  # Destination: GKE cluster
  destination:
    server: https://kubernetes.default.svc
    namespace: richbooks
  
  # Sync policy
  syncPolicy:
    automated:
      prune: true      # Delete resources not in Git
      selfHeal: true   # Auto-sync if cluster state drifts
      allowEmpty: false
    syncOptions:
    - CreateNamespace=true  # Auto-create namespace
    - PrunePropagationPolicy=foreground
    - PruneLast=true
    
    retry:
      limit: 5
      backoff:
        duration: 5s
        factor: 2
        maxDuration: 3m
  
  # Health checks
  revisionHistoryLimit: 10
EOF
```

### Step 2: Update with Your Repository

```bash
# Replace with your actual GitHub/GitLab URL
sed -i '' 's|YOUR-USERNAME|your-actual-username|g' argocd-application.yaml

# Review the file
cat argocd-application.yaml
```

### Step 3: Create Secrets in GKE (Before ArgoCD Deploys)

ArgoCD will deploy the manifests, but secrets need to be created first (they're not in Git for security).

```bash
# Switch to GKE cluster
kubectl config use-context YOUR-GKE-CLUSTER

# Create namespace
kubectl create namespace richbooks

# Create OpenAI secret
kubectl create secret generic openai-secret \
  --from-literal=OPENAI_API_KEY=sk-your-actual-key-here \
  -n richbooks

# Create Postgres secret
kubectl create secret generic postgres-secret \
  --from-literal=POSTGRES_USER=richbooks \
  --from-literal=POSTGRES_PASSWORD=secure-production-password \
  --from-literal=POSTGRES_DB=richbooks \
  -n richbooks

# Verify secrets
kubectl get secrets -n richbooks
```

**Security Best Practice:** Use **Sealed Secrets** or **External Secrets Operator** for production.

### Step 4: Deploy ArgoCD Application

```bash
# Apply the ArgoCD application
kubectl apply -f argocd-application.yaml

# Check application status
kubectl get applications -n argocd

# Watch the sync
kubectl get applications -n argocd -w
```

---

## Part 5: Monitor Deployment via ArgoCD

### Using ArgoCD UI

1. **Open ArgoCD UI**: https://localhost:8443
2. **Login** with admin credentials
3. **Find "richbooks" application**
4. **Click on it** to see the deployment tree
5. **Watch resources** being created

### Using ArgoCD CLI

```bash
# List applications
argocd app list

# Get application details
argocd app get richbooks

# Watch sync status
argocd app wait richbooks --health

# View sync history
argocd app history richbooks

# View logs
argocd app logs richbooks
```

### Using kubectl

```bash
# Check application status
kubectl get application richbooks -n argocd -o yaml

# Check deployed resources
kubectl get all -n richbooks

# Check pod status
kubectl get pods -n richbooks -w
```

---

## Part 6: Verify Deployment

### Step 1: Check All Pods are Running

```bash
kubectl get pods -n richbooks

# Wait for all to be ready
kubectl wait --for=condition=ready pod --all -n richbooks --timeout=600s
```

### Step 2: Access Services

```bash
# Get external IP (if using LoadBalancer)
kubectl get services -n richbooks

# Or use port forwarding
kubectl port-forward -n richbooks svc/frontend 8080:80 &
kubectl port-forward -n richbooks svc/cfo-agent 8001:8000 &
kubectl port-forward -n richbooks svc/bookkeeper-agent 8002:8000 &

# Test the application
open http://localhost:8080
```

### Step 3: Run Tests

```bash
# Update test script if needed
python test_deployment.py
```

---

## Part 7: GitOps Workflow - Making Changes

### Workflow Overview

1. Make code changes locally
2. Build and push new Docker images
3. Update Kubernetes manifests (if needed)
4. Commit and push to Git
5. ArgoCD auto-syncs to cluster

### Example: Update CFO Agent

```bash
# 1. Make code changes
vim agents/cfo/cfo_agent.py

# 2. Build new image with version tag
export REGISTRY=gcr.io/YOUR-PROJECT-ID
docker build -t ${REGISTRY}/richbooks-cfo:v1.1 ./agents/cfo
docker push ${REGISTRY}/richbooks-cfo:v1.1

# Also tag as latest
docker tag ${REGISTRY}/richbooks-cfo:v1.1 ${REGISTRY}/richbooks-cfo:latest
docker push ${REGISTRY}/richbooks-cfo:latest

# 3. Update Kubernetes manifest
sed -i '' 's|richbooks-cfo:v1.0|richbooks-cfo:v1.1|g' k8s-production/05-cfo-deployment.yaml

# 4. Commit and push
git add agents/cfo/cfo_agent.py k8s-production/05-cfo-deployment.yaml
git commit -m "Update CFO agent to v1.1 with improved prompts"
git push origin main

# 5. ArgoCD will detect change and auto-sync
# Watch in UI or CLI:
argocd app wait richbooks --sync
```

### Force Sync (Manual)

```bash
# If auto-sync is disabled or you want to force it
argocd app sync richbooks

# Hard refresh (re-read Git)
argocd app sync richbooks --force

# Sync specific resource
argocd app sync richbooks --resource apps:Deployment:cfo-agent
```

---

## Part 8: ArgoCD Best Practices

### 1. Use Git Branches for Environments

```bash
# Create environment branches
git checkout -b staging
git push origin staging

git checkout -b production
git push origin production

# Create ArgoCD apps for each environment
# staging app points to staging branch
# production app points to production branch
```

### 2. Enable Notifications

```yaml
# In ArgoCD application spec
apiVersion: argoproj.io/v1alpha1
kind: Application
spec:
  # ... other config
  notifications:
    - kind: Deployment
      provider: slack
      trigger: on-sync-succeeded
```

### 3. Add Health Checks

```yaml
# Custom health checks for your apps
apiVersion: v1
kind: ConfigMap
metadata:
  name: argocd-cm
  namespace: argocd
data:
  resource.customizations: |
    apps/Deployment:
      health.lua: |
        hs = {}
        if obj.status.readyReplicas == obj.status.replicas then
          hs.status = "Healthy"
        else
          hs.status = "Progressing"
        end
        return hs
```

### 4. Use Sync Waves for Ordered Deployment

```yaml
# In your manifests, add annotations
metadata:
  annotations:
    argocd.argoproj.io/sync-wave: "1"  # Deploy first
---
metadata:
  annotations:
    argocd.argoproj.io/sync-wave: "2"  # Deploy second
```

Example for RichBooks:
- Wave 0: Namespace, Secrets
- Wave 1: PostgreSQL StatefulSet
- Wave 2: CSV Import Job
- Wave 3: Application services
- Wave 4: Frontend

---

## Part 9: Rollback Strategy

### Rollback via ArgoCD

```bash
# View history
argocd app history richbooks

# Rollback to previous version
argocd app rollback richbooks <revision-number>

# Rollback to specific Git commit
argocd app rollback richbooks <git-sha>
```

### Rollback via Git

```bash
# Revert last commit
git revert HEAD
git push origin main

# ArgoCD will auto-sync to reverted state

# Or reset to specific commit
git reset --hard <commit-sha>
git push origin main --force
```

### Rollback via Kubernetes

```bash
# If ArgoCD is unavailable, use kubectl
kubectl rollout undo deployment cfo-agent -n richbooks

# Check rollout status
kubectl rollout status deployment cfo-agent -n richbooks
```

---

## Part 10: Monitoring and Observability

### ArgoCD Metrics

```bash
# Port forward to Prometheus
kubectl port-forward -n argocd svc/argocd-metrics 8082:8082

# Access metrics
curl http://localhost:8082/metrics
```

### Application Health

```bash
# Check health via CLI
argocd app get richbooks --show-operation

# Check sync status
argocd app sync-status richbooks

# View application tree
argocd app get richbooks --show-resources
```

### Setup Grafana Dashboard

```bash
# Install Grafana
kubectl create namespace monitoring
helm repo add grafana https://grafana.github.io/helm-charts
helm install grafana grafana/grafana -n monitoring

# Get Grafana admin password
kubectl get secret -n monitoring grafana -o jsonpath="{.data.admin-password}" | base64 -d

# Port forward
kubectl port-forward -n monitoring svc/grafana 3000:80

# Import ArgoCD dashboard ID: 14584
```

---

## Part 11: Security Best Practices

### 1. Use Sealed Secrets

```bash
# Install sealed-secrets controller
kubectl apply -f https://github.com/bitnami-labs/sealed-secrets/releases/download/v0.24.0/controller.yaml

# Install kubeseal CLI
brew install kubeseal

# Create sealed secret
kubectl create secret generic openai-secret \
  --from-literal=OPENAI_API_KEY=sk-your-key \
  --dry-run=client -o yaml | \
  kubeseal -o yaml > k8s-production/sealed-openai-secret.yaml

# Commit sealed secret (safe to store in Git)
git add k8s-production/sealed-openai-secret.yaml
git commit -m "Add sealed OpenAI secret"
git push origin main
```

### 2. Private Git Repository

```bash
# Add private repo credentials to ArgoCD
argocd repo add https://github.com/YOUR-USERNAME/richbooks.git \
  --username YOUR-USERNAME \
  --password YOUR-GITHUB-TOKEN

# Or use SSH
argocd repo add git@github.com:YOUR-USERNAME/richbooks.git \
  --ssh-private-key-path ~/.ssh/id_rsa
```

### 3. RBAC for ArgoCD

```yaml
# Restrict who can deploy
apiVersion: v1
kind: ConfigMap
metadata:
  name: argocd-rbac-cm
  namespace: argocd
data:
  policy.csv: |
    p, role:developer, applications, get, */*, allow
    p, role:developer, applications, sync, */*, allow
    g, developer@company.com, role:developer
```

---

## Part 12: CI/CD Pipeline Integration

### GitHub Actions Example

Create `.github/workflows/deploy.yml`:

```yaml
name: Build and Deploy

on:
  push:
    branches: [ main ]

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
    - uses: actions/checkout@v3
    
    - name: Set up Docker Buildx
      uses: docker/setup-buildx-action@v2
    
    - name: Login to GCR
      uses: docker/login-action@v2
      with:
        registry: gcr.io
        username: _json_key
        password: ${{ secrets.GCP_SA_KEY }}
    
    - name: Build and push images
      run: |
        export REGISTRY=gcr.io/${{ secrets.GCP_PROJECT_ID }}
        export VERSION=${{ github.sha }}
        
        docker build -t ${REGISTRY}/richbooks-cfo:${VERSION} ./agents/cfo
        docker push ${REGISTRY}/richbooks-cfo:${VERSION}
    
    - name: Update Kubernetes manifests
      run: |
        sed -i "s|richbooks-cfo:.*|richbooks-cfo:${{ github.sha }}|g" \
          k8s-production/05-cfo-deployment.yaml
    
    - name: Commit manifest changes
      run: |
        git config user.name "GitHub Actions"
        git config user.email "actions@github.com"
        git add k8s-production/
        git commit -m "Update image to ${{ github.sha }}"
        git push
```

---

## Troubleshooting

### ArgoCD Not Syncing

```bash
# Check application status
argocd app get richbooks

# Force refresh
argocd app get richbooks --refresh

# Check ArgoCD logs
kubectl logs -n argocd -l app.kubernetes.io/name=argocd-application-controller
```

### Sync Failures

```bash
# View last sync result
argocd app get richbooks --show-operation

# View sync logs
kubectl logs -n argocd -l app.kubernetes.io/name=argocd-application-controller | grep richbooks

# Delete and recreate application
kubectl delete application richbooks -n argocd
kubectl apply -f argocd-application.yaml
```

### Permission Issues

```bash
# Check ArgoCD service account permissions
kubectl get sa argocd-application-controller -n argocd -o yaml

# Grant cluster-admin (for testing only!)
kubectl create clusterrolebinding argocd-admin \
  --clusterrole=cluster-admin \
  --serviceaccount=argocd:argocd-application-controller
```

---

## Summary

You now have a complete GitOps workflow:

1. ✅ **Local testing** on Minikube
2. ✅ **Code in Git** repository
3. ✅ **Images in GCR** registry
4. ✅ **ArgoCD installed** on GKE
5. ✅ **Auto-deployment** on Git push
6. ✅ **Monitoring** via ArgoCD UI

**GitOps Benefits:**
- 🔄 Automated deployments
- 📝 Git as single source of truth
- 🔙 Easy rollbacks
- 🔒 Audit trail in Git history
- 🚀 Consistent deployments

---

**Happy GitOps! 🎯**

