# RichBooks - Architecture Documentation

## System Overview

RichBooks is a cloud-native restaurant ledger management system built on Kubernetes, leveraging AI agents powered by OpenAI's Assistants API for natural language interaction with financial data.

```
┌─────────────────────────────────────────────────────────────────┐
│                         Frontend (Nginx)                        │
│              Static HTML/JS - Port 80 (NodePort 30000)         │
└────────────┬───────────────────────────────┬───────────────────┘
             │                                │
             │                                │
             ▼                                ▼
┌────────────────────────┐      ┌────────────────────────────┐
│    CFO Agent (FastAPI) │      │ Bookkeeper Agent (FastAPI) │
│  OpenAI Assistants API │      │   OpenAI Assistants API    │
│  Port 8000             │      │   Port 8000                │
│  (NodePort 30001)      │      │   (NodePort 30002)         │
└────────┬───────────────┘      └────────┬───────────────────┘
         │                               │
         │          ┌───────────────────┬┘
         │          │                   │
         ▼          ▼                   ▼
┌────────────────────────────────────────────────────────────┐
│               MCP Service (FastAPI)                        │
│         Natural Language to SQL Translation                │
│               Port 8000 (ClusterIP)                        │
└────────────────────────┬──────────────────────────────────┘
                         │
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│           PostgreSQL 16 (StatefulSet)                       │
│    Ledger Database with 5GB Persistent Storage             │
│              Port 5432 (Headless Service)                   │
└─────────────────────────────────────────────────────────────┘
```

---

## Components

### 1. PostgreSQL Database

**Type:** StatefulSet  
**Purpose:** Persistent storage for restaurant ledger transactions  
**Resources:**
- Memory: 1Gi request, 2Gi limit
- CPU: 500m request, 1000m limit
- Storage: 5GB PersistentVolumeClaim

**Schema:**
```sql
CREATE TABLE ledger (
    id SERIAL PRIMARY KEY,
    restaurant_id INTEGER NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,  -- Positive=revenue, Negative=expenses
    description TEXT NOT NULL,
    date DATE NOT NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**Features:**
- Automatic timestamp updates via trigger
- Indexed for performance (restaurant_id, date, updated_at)
- Health checks via pg_isready
- Initialization via ConfigMap scripts

**Service:**
- Name: `postgres-service`
- Type: Headless (ClusterIP: None)
- Port: 5432
- DNS: `postgres-service.richbooks.svc.cluster.local`

---

### 2. MCP Service (Model Context Protocol)

**Type:** Deployment  
**Purpose:** Natural language to SQL query translation  
**Technology:** Python 3.11, FastAPI, OpenAI API  
**Resources:**
- Memory: 256Mi request, 512Mi limit
- CPU: 250m request, 500m limit

**Endpoints:**
- `GET /health` - Health check
- `POST /query` - Natural language query translation
  - Input: `{"prompt": "natural language query"}`
  - Output: `{"sql": "SELECT ...", "results": [...], "row_count": N}`

**Functionality:**
- Receives natural language queries
- Uses GPT-4o to generate SQL
- Executes queries against Postgres
- Returns structured results
- Safety checks: Only SELECT queries allowed

**Service:**
- Name: `mcp`
- Type: ClusterIP
- Port: 8000
- Internal only

---

### 3. CFO Agent

**Type:** Deployment  
**Purpose:** Financial insights and analysis  
**Technology:** Python 3.11, FastAPI, OpenAI Assistants API  
**AI Model:** gpt-4o  
**Resources:**
- Memory: 256Mi request, 512Mi limit
- CPU: 250m request, 500m limit

**Capabilities:**
- Financial queries (revenue, expenses, profit)
- Trend analysis
- Restaurant comparisons
- Aggregate calculations
- Multi-step reasoning with function calling

**Function Tools:**
- `execute_sql_query(sql)` - Execute SELECT queries for analysis

**Endpoints:**
- `GET /health` - Health check
- `POST /query` - Ask financial questions
  - Input: `{"prompt": "What is total revenue?"}`
  - Output: `{"answer": "...", "sql_queries": [...]}`

**Service:**
- Name: `cfo-agent`
- Type: NodePort
- Port: 8000
- NodePort: 30001

**Example Queries:**
- "What is the monthly revenue?"
- "Compare expenses across restaurants"
- "Calculate net profit for restaurant 1"
- "Show revenue trends over time"

---

### 4. Bookkeeper Agent

**Type:** Deployment  
**Purpose:** Transaction data entry and viewing  
**Technology:** Python 3.11, FastAPI, OpenAI Assistants API  
**AI Model:** gpt-4o  
**Resources:**
- Memory: 256Mi request, 512Mi limit
- CPU: 250m request, 500m limit

**Capabilities:**
- Add new transactions (revenue/expenses)
- View transaction history
- Search and filter transactions
- Data validation
- Natural language data entry

**Function Tools:**
- `execute_select_query(sql)` - View transactions
- `insert_transaction(restaurant_id, amount, description, date)` - Add transactions

**Endpoints:**
- `GET /health` - Health check
- `POST /query` - Data entry or viewing
  - Input: `{"prompt": "Add $100 for supplies"}`
  - Output: `{"answer": "...", "operations": [...]}`

**Service:**
- Name: `bookkeeper-agent`
- Type: NodePort
- Port: 8000
- NodePort: 30002

**Example Queries:**
- "Show last 10 transactions"
- "Add $150 for supplies today"
- "Find all transactions for restaurant 2 in July"

---

### 5. Frontend

**Type:** Deployment  
**Purpose:** Web-based user interface  
**Technology:** Nginx, HTML5, CSS3, Vanilla JavaScript  
**Resources:**
- Memory: 128Mi request, 256Mi limit
- CPU: 100m request, 250m limit

**Features:**
- Dashboard with statistics
- Recent transactions table (auto-refresh)
- AI agent interaction panels
- Responsive design
- No build step required

**Pages:**
- `/` - Main dashboard
- `/health` - Health check endpoint

**Service:**
- Name: `frontend`
- Type: NodePort
- Port: 80
- NodePort: 30000

**Design:**
- Modern gradient UI
- Real-time updates every 30 seconds
- Color-coded transactions (green=revenue, red=expenses)
- Interactive agent query forms

---

## Data Flow

### Query Flow (CFO/Bookkeeper → Database)

1. **User sends natural language query** to agent
2. **Agent receives query** via POST /query endpoint
3. **OpenAI Assistant** processes the request
4. **Function calling** determines if SQL is needed
5. **Agent executes** function tool:
   - CFO: `execute_sql_query()` for SELECT
   - Bookkeeper: `execute_select_query()` or `insert_transaction()`
6. **Query executes** against Postgres
7. **Results returned** to Assistant
8. **Assistant formats** human-readable response
9. **Response sent** back to user

### Data Import Flow

1. **CSV files** placed in ConfigMap or mounted volume
2. **CSV Import Job** starts after Postgres is ready
3. **Python script** reads CSV files
4. **Pandas** parses and validates data
5. **Batch INSERT** via psycopg2 (1000 rows per batch)
6. **Transactions committed** to database
7. **Job completes** and pod terminates

---

## Security

### Secrets Management
- **Postgres credentials** stored in `postgres-secret`
- **OpenAI API key** stored in `openai-secret`
- Secrets mounted as environment variables
- Base64 encoded in Kubernetes
- Never logged or exposed

### SQL Injection Protection
- Parameterized queries only
- Whitelist: Only SELECT allowed in MCP/CFO
- Blacklist: DROP, DELETE, UPDATE, etc. rejected
- Input validation before execution

### Network Policies
- Postgres: Internal only (headless service)
- MCP: Internal only (ClusterIP)
- CFO/Bookkeeper: External via NodePort
- Frontend: External via NodePort

### Resource Limits
- CPU and memory limits on all pods
- Prevents resource exhaustion
- Quality of Service: Burstable

---

## Scalability

### Horizontal Scaling
```bash
# Scale agents independently
kubectl scale deployment cfo-agent -n richbooks --replicas=3
kubectl scale deployment bookkeeper-agent -n richbooks --replicas=2
```

**Scalable Components:**
- CFO Agent (stateless)
- Bookkeeper Agent (stateless)
- MCP Service (stateless)
- Frontend (stateless)

**Non-Scalable:**
- Postgres StatefulSet (single replica for POC)

### Autoscaling
```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: cfo-agent-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: cfo-agent
  minReplicas: 1
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
```

---

## High Availability

### Current State (POC)
- Single replica for all components
- No redundancy
- Suitable for development/testing

### Production Recommendations
1. **Postgres:** 
   - Use Cloud SQL or managed database
   - Or deploy Postgres Operator with replication
   - Set up automated backups

2. **Agents:**
   - Deploy multiple replicas (3+)
   - Add pod disruption budgets
   - Configure anti-affinity rules

3. **Storage:**
   - Use Regional persistent disks
   - Enable snapshots
   - Set up backup schedules

4. **Networking:**
   - Add Ingress controller with TLS
   - Configure health checks
   - Enable CORS properly

---

## Monitoring & Observability

### Health Checks

**Liveness Probes:**
- All services have HTTP health endpoints
- Kubernetes restarts unhealthy pods
- 30s initial delay, 10s period

**Readiness Probes:**
- Ensures service is ready before traffic
- 10s initial delay, 5s period

### Logging

**Structured Logging:**
- FastAPI logs to stdout
- Postgres logs to stdout
- Aggregated via `kubectl logs`

**Production:**
- Deploy Fluentd/Fluent Bit
- Send to Elasticsearch or Loki
- Visualize with Kibana or Grafana

### Metrics

**Recommended Setup:**
- Prometheus for metrics collection
- Grafana for visualization
- ServiceMonitors for agents
- Postgres Exporter for database

**Key Metrics:**
- Request latency (p50, p95, p99)
- Error rates
- Database query performance
- OpenAI API latency
- Pod CPU/Memory usage

---

## OpenAI Integration

### Assistants API

**Why Assistants API?**
- Built-in function calling
- Conversation state management
- Multi-step reasoning
- Tool use with automatic orchestration

**Architecture:**
```
User Query → FastAPI Endpoint → OpenAI Assistant Thread
                                       ↓
                                 Function Call?
                                       ↓
                                 Execute SQL
                                       ↓
                                 Return Results
                                       ↓
                                 Format Response
                                       ↓
                                 Return to User
```

**Cost Optimization:**
- Single assistant per agent type
- Assistant ID cached in memory
- Threads created per request
- Token usage minimized

### Function Calling

**CFO Agent Functions:**
```python
{
  "name": "execute_sql_query",
  "parameters": {
    "sql": "SELECT query string"
  }
}
```

**Bookkeeper Agent Functions:**
```python
{
  "name": "execute_select_query",
  "parameters": {"sql": "SELECT ..."}
},
{
  "name": "insert_transaction",
  "parameters": {
    "restaurant_id": int,
    "amount": float,
    "description": str,
    "date": "YYYY-MM-DD"
  }
}
```

---

## Development Workflow

### Local Development
1. Develop code changes locally
2. Test with docker-compose
3. Run test suite
4. Build and push images
5. Deploy to GKE staging
6. Verify in production-like environment
7. Deploy to production

### CI/CD (Recommended)
```yaml
# Example GitHub Actions workflow
on: push
jobs:
  build:
    - Build Docker images
    - Run tests
    - Push to registry
  deploy:
    - Update Kubernetes manifests
    - Apply to cluster
    - Run smoke tests
```

---

## Disaster Recovery

### Backup Strategy

**Database:**
```bash
# Automated backup (CronJob)
kubectl create cronjob postgres-backup \
  --image=postgres:16-alpine \
  --schedule="0 2 * * *" \
  -- pg_dump -h postgres-service -U richbooks > backup.sql
```

**Application:**
- All configs in Git
- Images in container registry
- Secrets documented (not stored in Git)

### Recovery Procedure

1. **Data Loss:**
   - Restore from latest backup
   - Re-run CSV import if needed
   - Verify data integrity

2. **Complete Failure:**
   - Re-deploy from Git
   - Restore database from backup
   - Verify all services healthy

---

## Performance Considerations

### Database
- Indexed columns: restaurant_id, date, updated_at
- Query optimization via EXPLAIN
- Connection pooling in agents
- Vacuum/Analyze maintenance

### OpenAI API
- Rate limiting considerations
- Timeout handling (30s default)
- Retry logic for transient failures
- Token usage monitoring

### Frontend
- Static files (fast delivery)
- Auto-refresh (30s intervals)
- Async API calls (non-blocking)
- Client-side caching

---

## Cost Estimation

**GKE Resources (Monthly):**
- Postgres: ~$50 (small persistent disk)
- Agents: ~$30 (3 small pods)
- Networking: ~$10
- **Total GKE: ~$90/month**

**OpenAI API (Variable):**
- GPT-4o: ~$0.005 per query
- 1000 queries/month: ~$5
- 10,000 queries/month: ~$50

**Total Estimated Cost: $95-140/month**

---

## Future Enhancements

1. **Authentication & Authorization**
   - OAuth2/OIDC integration
   - Role-based access control
   - Per-restaurant user isolation

2. **Advanced Analytics**
   - Time-series forecasting
   - Anomaly detection
   - Predictive insights

3. **Multi-tenancy**
   - Restaurant-level isolation
   - Shared infrastructure
   - Tenant-specific customization

4. **Reporting**
   - PDF report generation
   - Email notifications
   - Scheduled reports

5. **Integrations**
   - Accounting software (QuickBooks, Xero)
   - Payment processors (Stripe, Square)
   - POS systems

6. **Mobile App**
   - Native iOS/Android apps
   - Push notifications
   - Offline support

---

## Technology Choices

### Why Kubernetes?
- Platform-agnostic
- Declarative configuration
- Built-in orchestration
- Industry standard

### Why FastAPI?
- Fast and modern Python framework
- Automatic OpenAPI docs
- Async support
- Type hints

### Why PostgreSQL?
- ACID compliance
- Reliable and mature
- Rich query capabilities
- Open source

### Why OpenAI Assistants API?
- Built-in function calling
- State management
- Advanced reasoning
- Easy integration

### Why Python?
- Rapid development
- Rich ecosystem (pandas, psycopg2)
- OpenAI SDK
- Easy to maintain

---

**Document Version:** 1.0  
**Last Updated:** 2024  
**Status:** Production Ready

