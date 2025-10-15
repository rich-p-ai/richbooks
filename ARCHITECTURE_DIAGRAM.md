# RichBooks Architecture Diagram

## 🏗️ System Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              USER / BROWSER                                  │
└──────────────────────────────────┬──────────────────────────────────────────┘
                                   │
                                   │ HTTP Requests
                                   │
┌──────────────────────────────────▼──────────────────────────────────────────┐
│                           FRONTEND (Nginx)                                   │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  Static HTML/CSS/JavaScript                                         │   │
│  │  • Dashboard UI                                                      │   │
│  │  • Recent Transactions Table                                        │   │
│  │  • AI Agent Query Interface                                         │   │
│  │  Port: 80 (NodePort: 30000)                                         │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
└────────────┬─────────────────────────────────────┬───────────────────────────┘
             │                                     │
             │ POST /query                         │ POST /query
             │                                     │
    ┌────────▼─────────┐                 ┌────────▼──────────┐
    │                  │                 │                   │
    │   CFO AGENT      │                 │  BOOKKEEPER       │
    │   (FastAPI)      │                 │  AGENT (FastAPI)  │
    │                  │                 │                   │
    │  Port: 8000      │                 │  Port: 8000       │
    │  NodePort: 30001 │                 │  NodePort: 30002  │
    │                  │                 │                   │
    │  ┌────────────┐  │                 │  ┌─────────────┐  │
    │  │ OpenAI     │  │                 │  │ OpenAI      │  │
    │  │ Assistants │  │                 │  │ Assistants  │  │
    │  │ API        │  │                 │  │ API         │  │
    │  │ (gpt-4o)   │  │                 │  │ (gpt-4o)    │  │
    │  └────────────┘  │                 │  └─────────────┘  │
    │                  │                 │                   │
    │  Functions:      │                 │  Functions:       │
    │  • SQL Query     │                 │  • SELECT Query   │
    │  • Aggregations  │                 │  • INSERT Trans.  │
    │                  │                 │                   │
    └────────┬─────────┘                 └────────┬──────────┘
             │                                    │
             │ Execute SQL                        │ Execute SQL
             │                                    │
             └────────────────┬───────────────────┘
                              │
                              │
                    ┌─────────▼──────────┐
                    │                    │
                    │   MCP SERVICE      │
                    │   (FastAPI)        │
                    │                    │
                    │   Port: 8000       │
                    │   ClusterIP        │
                    │                    │
                    │  ┌──────────────┐  │
                    │  │ Natural Lang │  │
                    │  │ to SQL       │  │
                    │  │ Translation  │  │
                    │  │ (OpenAI)     │  │
                    │  └──────────────┘  │
                    │                    │
                    └─────────┬──────────┘
                              │
                              │ SQL Queries
                              │
            ┌─────────────────▼──────────────────┐
            │                                    │
            │    POSTGRESQL 16 (StatefulSet)    │
            │                                    │
            │    Port: 5432 (Headless Service)  │
            │                                    │
            │  ┌──────────────────────────────┐ │
            │  │  LEDGER TABLE                │ │
            │  │  ─────────────────           │ │
            │  │  • id (serial)               │ │
            │  │  • restaurant_id (int)       │ │
            │  │  • amount (decimal)          │ │
            │  │  • description (text)        │ │
            │  │  • date (date)               │ │
            │  │  • updated_at (timestamp)    │ │
            │  └──────────────────────────────┘ │
            │                                    │
            │  Storage: 5GB PVC                 │
            │  Resources: 2GB RAM, 1 CPU        │
            │                                    │
            └────────────────────────────────────┘
```

## 🔄 Data Flow Diagram

```
┌──────────────────────────────────────────────────────────────────────────┐
│                          USER INTERACTIONS                                │
└──────────────────────────────────────────────────────────────────────────┘

[1] View Recent Transactions
────────────────────────────────────────
User → Frontend → Bookkeeper Agent → PostgreSQL
                        ↓
            "Show last 10 transactions"
                        ↓
            OpenAI Assistant generates SQL
                        ↓
            SELECT * FROM ledger ORDER BY updated_at DESC LIMIT 10
                        ↓
            Results → Frontend displays in table


[2] Financial Query (CFO Agent)
────────────────────────────────────────
User → Frontend → CFO Agent → PostgreSQL
                      ↓
          "What is monthly revenue?"
                      ↓
          OpenAI Assistant (gpt-4o)
                      ↓
          Function Call: execute_sql_query()
                      ↓
          SELECT SUM(amount) FROM ledger 
          WHERE amount > 0 AND date >= '2024-07-01'
                      ↓
          Results → Assistant formats response
                      ↓
          "The monthly revenue is $45,230.50"
                      ↓
          Response → Frontend displays


[3] Data Entry (Bookkeeper Agent)
────────────────────────────────────────
User → Frontend → Bookkeeper Agent → PostgreSQL
                        ↓
            "Add $150 for supplies today"
                        ↓
            OpenAI Assistant (gpt-4o)
                        ↓
            Function Call: insert_transaction()
                        ↓
            INSERT INTO ledger (restaurant_id, amount, description, date)
            VALUES (1, -150.00, 'Supplies', '2024-10-09')
                        ↓
            Success → "Transaction added successfully"
                        ↓
            Response → Frontend displays + refreshes table


[4] Natural Language SQL (MCP Service)
────────────────────────────────────────
Any Agent → MCP Service → PostgreSQL
                ↓
    "Total sales by restaurant"
                ↓
    OpenAI translates to SQL
                ↓
    SELECT restaurant_id, SUM(amount) 
    FROM ledger WHERE amount > 0 
    GROUP BY restaurant_id
                ↓
    Execute → Return results
```

## 🧩 Component Details

```
┌─────────────────────────────────────────────────────────────────────┐
│                      COMPONENT BREAKDOWN                             │
└─────────────────────────────────────────────────────────────────────┘

1. FRONTEND POD
   ┌──────────────────────────┐
   │ Technology: Nginx         │
   │ Resources: 256MB RAM      │
   │ Files:                    │
   │  • index.html             │
   │  • styles.css             │
   │  • nginx.conf             │
   │ Features:                 │
   │  • Dashboard              │
   │  • Transaction Table      │
   │  • AI Agent Forms         │
   │  • Auto-refresh (30s)     │
   └──────────────────────────┘

2. CFO AGENT POD
   ┌──────────────────────────┐
   │ Technology: Python 3.11   │
   │ Framework: FastAPI        │
   │ AI Model: gpt-4o          │
   │ Resources: 512MB RAM      │
   │                           │
   │ Capabilities:             │
   │  • Financial Analysis     │
   │  • Revenue Calculations   │
   │  • Expense Tracking       │
   │  • Trend Analysis         │
   │  • Multi-restaurant Comp  │
   │                           │
   │ OpenAI Functions:         │
   │  └─ execute_sql_query()   │
   └──────────────────────────┘

3. BOOKKEEPER AGENT POD
   ┌──────────────────────────┐
   │ Technology: Python 3.11   │
   │ Framework: FastAPI        │
   │ AI Model: gpt-4o          │
   │ Resources: 512MB RAM      │
   │                           │
   │ Capabilities:             │
   │  • Transaction Entry      │
   │  • Data Viewing           │
   │  • Search & Filter        │
   │  • Data Validation        │
   │                           │
   │ OpenAI Functions:         │
   │  ├─ execute_select_query()│
   │  └─ insert_transaction()  │
   └──────────────────────────┘

4. MCP SERVICE POD
   ┌──────────────────────────┐
   │ Technology: Python 3.11   │
   │ Framework: FastAPI        │
   │ AI Model: gpt-4o          │
   │ Resources: 512MB RAM      │
   │                           │
   │ Purpose:                  │
   │  • NL to SQL Translation  │
   │  • Query Validation       │
   │  • Safety Checks          │
   │                           │
   │ Safety Features:          │
   │  • SELECT only            │
   │  • No DROP/DELETE         │
   │  • Parameterized queries  │
   └──────────────────────────┘

5. POSTGRESQL POD
   ┌──────────────────────────┐
   │ Version: PostgreSQL 16    │
   │ Type: StatefulSet         │
   │ Resources: 2GB RAM        │
   │ Storage: 5GB PVC          │
   │                           │
   │ Schema:                   │
   │  • ledger table           │
   │  • Indexes on:            │
   │    - restaurant_id        │
   │    - date                 │
   │    - updated_at           │
   │                           │
   │ Features:                 │
   │  • Auto timestamp update  │
   │  • Persistent storage     │
   │  • Health checks          │
   └──────────────────────────┘
```

## 🌐 Network Architecture

```
┌────────────────────────────────────────────────────────────────┐
│                    KUBERNETES NAMESPACE: richbooks              │
└────────────────────────────────────────────────────────────────┘

External Access (NodePort)
────────────────────────────────────────
Internet → NodePort 30000 → Frontend (Port 80)
Internet → NodePort 30001 → CFO Agent (Port 8000)
Internet → NodePort 30002 → Bookkeeper Agent (Port 8000)

Internal Services (ClusterIP)
────────────────────────────────────────
MCP Service (ClusterIP)
  └─ mcp.richbooks.svc.cluster.local:8000

PostgreSQL (Headless Service)
  └─ postgres-service.richbooks.svc.cluster.local:5432

Communication Flow
────────────────────────────────────────
Frontend ──┐
           ├─→ CFO Agent ──┐
           │                ├─→ MCP Service ──→ PostgreSQL
           └─→ Bookkeeper ─┘

All Agents → PostgreSQL (Direct SQL Execution)
```

## 🔐 Security Architecture

```
┌────────────────────────────────────────────────────────────────┐
│                         SECRETS MANAGEMENT                      │
└────────────────────────────────────────────────────────────────┘

Kubernetes Secrets
────────────────────────────────────────
┌─────────────────────┐
│ openai-secret       │
│  └─ OPENAI_API_KEY  │ ──→ Mounted to all AI pods
└─────────────────────┘

┌─────────────────────┐
│ postgres-secret     │
│  ├─ POSTGRES_USER   │
│  ├─ POSTGRES_PASSWORD│ ──→ Mounted to Postgres & Agents
│  └─ POSTGRES_DB     │
└─────────────────────┘

SQL Injection Protection
────────────────────────────────────────
• Parameterized queries only
• Whitelist: SELECT statements
• Blacklist: DROP, DELETE, UPDATE, INSERT (in MCP/CFO)
• Input validation in agents
• Function-based execution (OpenAI Assistants)

Network Policies
────────────────────────────────────────
• PostgreSQL: Internal only (ClusterIP: None)
• MCP: Internal only (ClusterIP)
• Agents: External via NodePort (controlled)
• Frontend: External via NodePort
```

## 📦 Deployment Architecture

```
┌────────────────────────────────────────────────────────────────┐
│                    DEPLOYMENT WORKFLOW                          │
└────────────────────────────────────────────────────────────────┘

Local Development (Minikube)
────────────────────────────────────────
1. Build images in Minikube Docker
   └─ eval $(minikube docker-env)
   
2. Deploy to Minikube cluster
   └─ kubectl apply -f k8s-minikube/
   
3. Access via minikube service
   └─ minikube service frontend -n richbooks

Production (GKE with ArgoCD)
────────────────────────────────────────
1. Push images to GCR
   └─ docker push gcr.io/smart-sales-464807/richbooks-*:latest
   
2. Git commit to main branch
   └─ git push origin main
   
3. ArgoCD auto-syncs
   └─ Monitors k8s-production/ directory
   
4. Rolling update to GKE
   └─ Zero-downtime deployment

Container Registry
────────────────────────────────────────
gcr.io/smart-sales-464807/
  ├─ richbooks-postgres:latest
  ├─ richbooks-mcp:latest
  ├─ richbooks-cfo:latest
  ├─ richbooks-bookkeeper:latest
  └─ richbooks-frontend:latest
```

## 🔄 CI/CD Pipeline (Future)

```
┌────────────────────────────────────────────────────────────────┐
│                      GITOPS WORKFLOW                            │
└────────────────────────────────────────────────────────────────┘

Developer Workflow
────────────────────────────────────────
Code Change → Git Push → GitHub Actions
                            ↓
                    ┌───────────────┐
                    │ Build Images  │
                    │ Run Tests     │
                    │ Push to GCR   │
                    └───────┬───────┘
                            ↓
                    ┌───────────────┐
                    │ Update K8s    │
                    │ Manifests     │
                    └───────┬───────┘
                            ↓
                    ┌───────────────┐
                    │ ArgoCD Detects│
                    │ Git Change    │
                    └───────┬───────┘
                            ↓
                    ┌───────────────┐
                    │ Auto Deploy   │
                    │ to GKE        │
                    └───────────────┘

ArgoCD Application
────────────────────────────────────────
Name: richbooks
Source: github.com/you/richbooks (k8s-production/)
Destination: GKE cluster (richbooks namespace)
Sync Policy: Automatic
Self-Heal: Enabled
Prune: Enabled
```

## 📊 Resource Allocation

```
┌────────────────────────────────────────────────────────────────┐
│                    RESOURCE SUMMARY                             │
└────────────────────────────────────────────────────────────────┘

Component          CPU Request  CPU Limit  RAM Request  RAM Limit
──────────────────────────────────────────────────────────────────
PostgreSQL         500m         1000m      1Gi          2Gi
MCP Service        250m         500m       256Mi        512Mi
CFO Agent          250m         500m       256Mi        512Mi
Bookkeeper Agent   250m         500m       256Mi        512Mi
Frontend           100m         250m       128Mi        256Mi
──────────────────────────────────────────────────────────────────
TOTAL              1.35 CPU     2.75 CPU   1.9Gi        3.5Gi

Storage
──────────────────────────────────────────────────────────────────
PostgreSQL PVC     5Gi (Persistent)

Total Cluster Requirements
──────────────────────────────────────────────────────────────────
Minimum: 2 CPUs, 4GB RAM
Recommended: 4 CPUs, 8GB RAM (for headroom)
```

## 🎯 Key Features Summary

```
┌────────────────────────────────────────────────────────────────┐
│                      FEATURE MATRIX                             │
└────────────────────────────────────────────────────────────────┘

✅ Natural Language Queries (via OpenAI gpt-4o)
✅ Financial Insights & Analysis (CFO Agent)
✅ Transaction Data Entry (Bookkeeper Agent)
✅ Real-time Dashboard UI
✅ Persistent Database Storage
✅ Kubernetes-native Architecture
✅ Scalable Microservices Design
✅ SQL Injection Protection
✅ Health Checks & Monitoring
✅ Auto-refresh Transaction Table
✅ Function Calling (OpenAI Assistants API)
✅ Multi-restaurant Support
✅ GitOps Ready (ArgoCD)
✅ Cloud-native (GKE/Minikube)
```

---

**Document Version:** 1.0  
**Last Updated:** October 2024  
**Status:** Production Ready

