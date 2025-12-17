# EDA Agent - AgentGrid Integration Guide

Complete step-by-step guide to integrate the EDA Agent into your AgentGrid platform.

---

## 📋 Table of Contents

1. [Prerequisites](#prerequisites)
2. [Quick Start](#quick-start)
3. [Detailed Integration Steps](#detailed-integration-steps)
4. [Configuration](#configuration)
5. [Testing](#testing)
6. [Troubleshooting](#troubleshooting)
7. [Production Deployment](#production-deployment)
8. [Maintenance](#maintenance)

---

## Prerequisites

### System Requirements
- Python 3.8 or higher
- PostgreSQL 12+ database
- AgentGrid backend (FastAPI)
- 2GB+ RAM available
- Disk space: 100MB for dependencies

### Access Requirements
- Write access to AgentGrid backend codebase
- Database admin credentials
- OpenAI API key for testing

### Files Needed
- `eda_agentgrid.py` (main agent file)
- `requirements_agentgrid.txt` (dependencies)

---

## Quick Start

### 5-Minute Integration

```bash
# 1. Generate UUID
python -c "import uuid; print(uuid.uuid4())"
# Output: a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a

# 2. Update agent file
# Edit eda_agentgrid.py line 23:
# EDA_AGENT_ID = "a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a"

# 3. Copy files
cp eda_agentgrid.py /path/to/AgentGrid/backend/agentgrid-backend/app/agents/
cp requirements_agentgrid.txt /path/to/AgentGrid/backend/agentgrid-backend/

# 4. Install dependencies
cd /path/to/AgentGrid/backend/agentgrid-backend/
pip install -r requirements_agentgrid.txt

# 5. Register in code
# Add to app/agents/__init__.py:
# from .eda_agentgrid import EDAAgent

# 6. Register in database
psql -U your_user -d agentgrid_db -f register_eda_agent.sql

# 7. Restart backend
systemctl restart agentgrid-backend
```

---

## Detailed Integration Steps

### Step 1: Generate UUID

Every agent needs a unique identifier.

```bash
python -c "import uuid; print(uuid.uuid4())"
```

**Example Output:**
```
a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a
```

**Save this UUID** - you'll need it for Steps 2 and 6.

---

### Step 2: Update Agent File with UUID

Open `eda_agentgrid.py` and find line 23:

```python
# BEFORE (line 23):
EDA_AGENT_ID = "eda-agent-uuid-placeholder"

# AFTER (replace with your UUID):
EDA_AGENT_ID = "a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a"
```

---

### Step 3: Copy Files to Backend

```bash
# Navigate to your AgentGrid backend
cd /path/to/AgentGrid/backend/agentgrid-backend/

# Create agents directory if it doesn't exist
mkdir -p app/agents

# Copy agent file
cp /path/to/eda_agentgrid.py app/agents/

# Copy requirements file to backend root
cp /path/to/requirements_agentgrid.txt .
```

**Verify file locations:**
```bash
ls -l app/agents/eda_agentgrid.py
ls -l requirements_agentgrid.txt
```

---

### Step 4: Install Dependencies

#### Method A: Clean Install (Recommended)

```bash
# Activate virtual environment
source venv/bin/activate  # Linux/macOS
# OR
venv\Scripts\activate  # Windows

# Uninstall conflicting packages
pip uninstall -y openai httpx langchain langchain-openai langchain-core

# Clear cache
pip cache purge

# Install from requirements
pip install -r requirements_agentgrid.txt
```

#### Method B: Merge with Existing Requirements

```bash
# Add EDA dependencies to main requirements.txt
cat requirements_agentgrid.txt >> requirements.txt

# Install/upgrade all
pip install -r requirements.txt --upgrade
```

#### Verify Installation

```bash
python -c "
import httpx; print(f'httpx: {httpx.__version__}')
import openai; print(f'openai: {openai.__version__}')
import langchain; print(f'langchain: {langchain.__version__}')
from langchain_openai import ChatOpenAI; print('langchain-openai: OK')
import pandas as pd; print(f'pandas: {pd.__version__}')
import matplotlib; print(f'matplotlib: {matplotlib.__version__}')
print('✅ All verified!')
"
```

**Expected Output:**
```
httpx: 0.27.2
openai: 1.55.3
langchain: 0.2.14
langchain-openai: OK
pandas: 2.3.3
matplotlib: 3.10.8
✅ All verified!
```

---

### Step 5: Register Agent in Code

Edit `app/agents/__init__.py`:

```python
# Add this import at the end of imports
from .eda_agentgrid import EDAAgent

# The @register_agent decorator will automatically register it
```

**Verify registration:**

```python
# In Python console or test script:
from app.agents.registry import AGENT_REGISTRY

# Check if registered
print("a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a" in AGENT_REGISTRY)  # Should print: True

# Get agent
agent = AGENT_REGISTRY.get("a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a")
if agent:
    print(f"Agent registered: {agent().name}")
```

---

### Step 6: Register Agent in Database

#### Option A: SQL Script (Recommended)

Create `register_eda_agent.sql`:

```sql
-- Register EDA Agent in AgentGrid Database
-- Replace YOUR-UUID-HERE with your actual UUID from Step 1
-- Replace YOUR-USER-ID with your creator user ID

INSERT INTO agents (
    id, 
    name, 
    description, 
    category, 
    price_per_run, 
    status, 
    config, 
    creator_id, 
    created_at, 
    updated_at
)
VALUES (
    'a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a',  -- Your UUID from Step 1
    'EDA Agent',
    'Production-grade Exploratory Data Analysis agent. Analyzes datasets (CSV, Excel, JSON) and generates comprehensive reports including statistics, visualizations, data quality metrics, and AI-powered insights.',
    'analytics',  -- Category: analytics, productivity, research, etc.
    0.0,  -- Price per run (0.0 for free)
    'active',  -- Status: active, inactive, archived
    '{
        "max_file_size_mb": 100,
        "supported_formats": ["csv", "xlsx", "json"],
        "requires_openai_key": true,
        "max_rows_recommended": 1000000,
        "features": [
            "data_quality_analysis",
            "statistical_summary",
            "correlation_analysis",
            "visualization_generation",
            "ai_insights"
        ]
    }'::jsonb,
    'YOUR-USER-ID-HERE',  -- Replace with actual creator user ID
    CURRENT_TIMESTAMP,
    CURRENT_TIMESTAMP
);

-- Verify insertion
SELECT id, name, status, category FROM agents WHERE id = 'a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a';
```

**Execute SQL:**

```bash
# Using psql
psql -U your_username -d agentgrid_db -f register_eda_agent.sql

# OR using psql with password prompt
psql -U your_username -d agentgrid_db -W < register_eda_agent.sql

# OR direct command
psql -U your_username -d agentgrid_db -c "INSERT INTO agents ..."
```

#### Option B: Python Seed Script

Create `app/scripts/seed_eda_agent.py`:

```python
"""
Seed script to register EDA Agent in database
Run: python -m app.scripts.seed_eda_agent
"""

from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models.agent import Agent
from datetime import datetime

# CONFIGURATION
EDA_AGENT_ID = "a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a"  # Your UUID
CREATOR_USER_ID = "YOUR-USER-ID-HERE"  # Replace with actual user ID


def seed_eda_agent():
    """Register EDA Agent in database"""
    db: Session = SessionLocal()
    
    try:
        # Check if agent already exists
        existing = db.query(Agent).filter(Agent.id == EDA_AGENT_ID).first()
        if existing:
            print(f"⚠️  Agent already exists: {EDA_AGENT_ID}")
            print(f"   Name: {existing.name}")
            print(f"   Status: {existing.status}")
            return
        
        # Create new agent
        agent = Agent(
            id=EDA_AGENT_ID,
            name="EDA Agent",
            description=(
                "Production-grade Exploratory Data Analysis agent. "
                "Analyzes datasets (CSV, Excel, JSON) and generates comprehensive reports "
                "including statistics, visualizations, data quality metrics, and AI-powered insights."
            ),
            category="analytics",
            price_per_run=0.0,
            status="active",
            config={
                "max_file_size_mb": 100,
                "supported_formats": ["csv", "xlsx", "json"],
                "requires_openai_key": True,
                "max_rows_recommended": 1000000,
                "features": [
                    "data_quality_analysis",
                    "statistical_summary",
                    "correlation_analysis",
                    "visualization_generation",
                    "ai_insights"
                ]
            },
            creator_id=CREATOR_USER_ID,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        db.add(agent)
        db.commit()
        db.refresh(agent)
        
        print(f"✅ EDA Agent registered successfully!")
        print(f"   ID: {agent.id}")
        print(f"   Name: {agent.name}")
        print(f"   Category: {agent.category}")
        print(f"   Status: {agent.status}")
        
    except Exception as e:
        print(f"❌ Error registering EDA Agent: {e}")
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_eda_agent()
```

**Execute seed script:**

```bash
python -m app.scripts.seed_eda_agent
```

---

### Step 7: Restart Backend Server

```bash
# Method A: Systemd (Linux production)
sudo systemctl restart agentgrid-backend

# Method B: Docker Compose
docker-compose restart backend

# Method C: Uvicorn directly (development)
# Kill the running process and restart:
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Method D: PM2 (if using PM2)
pm2 restart agentgrid-backend
```

**Verify backend is running:**

```bash
# Check if backend is responding
curl http://localhost:8000/api/v1/health

# Check if EDA agent appears in agents list
curl http://localhost:8000/api/v1/agents | jq '.[] | select(.name == "EDA Agent")'
```

---

## Configuration

### Environment Variables

Add to `.env` or environment:

```bash
# Optional: Default OpenAI model for EDA
EDA_DEFAULT_MODEL=gpt-4o-mini

# Optional: Max file size (MB)
EDA_MAX_FILE_SIZE=100

# Optional: Output directory for results
EDA_OUTPUT_DIR=/var/agentgrid/eda_outputs
```

### Agent Config in Database

The `config` JSON column supports:

```json
{
  "max_file_size_mb": 100,
  "supported_formats": ["csv", "xlsx", "json"],
  "requires_openai_key": true,
  "max_rows_recommended": 1000000,
  "timeout_seconds": 300,
  "enable_sampling": true,
  "sample_threshold": 50000
}
```

---

## Testing

### Test 1: Agent Registry Check

```python
from app.agents.registry import AGENT_REGISTRY

# List all agents
print(f"Registered agents: {len(AGENT_REGISTRY)}")
for agent_id in AGENT_REGISTRY:
    print(f"  - {agent_id}")

# Get EDA agent
eda_agent = AGENT_REGISTRY.get("a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a")
print(f"EDA Agent: {eda_agent().name}")
```

### Test 2: Database Check

```sql
-- Check agent record
SELECT id, name, status, category, price_per_run 
FROM agents 
WHERE id = 'a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a';

-- Check agent config
SELECT config FROM agents WHERE id = 'a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a';
```

### Test 3: API Endpoint Test

```bash
# Get agent info
curl -X GET \
  http://localhost:8000/api/v1/agents/a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a \
  -H "Authorization: Bearer YOUR_TOKEN"

# Execute agent (with test data)
curl -X POST \
  http://localhost:8000/api/v1/agents/a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a/execute \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -d '{
    "file_path": "/tmp/test_data.csv",
    "openai_api_key": "sk-your-key-here",
    "output_dir": "/tmp/eda_output"
  }'
```

### Test 4: Python Integration Test

Create `tests/test_eda_agent.py`:

```python
import pytest
import tempfile
import pandas as pd
import numpy as np
from pathlib import Path
from app.agents.registry import AGENT_REGISTRY


def generate_test_data():
    """Generate sample test dataset"""
    np.random.seed(42)
    n_rows = 100
    
    data = {
        'age': np.random.normal(35, 12, n_rows).clip(18, 80).astype(int),
        'income': np.random.lognormal(10.5, 0.5, n_rows).astype(int),
        'amount': np.random.gamma(2, 50, n_rows).round(2),
        'category': np.random.choice(['A', 'B', 'C'], n_rows),
    }
    
    df = pd.DataFrame(data)
    
    # Add some missing values
    missing_mask = np.random.random(n_rows) < 0.05
    df.loc[missing_mask, 'amount'] = np.nan
    
    return df


def test_eda_agent_registered():
    """Test that EDA agent is registered"""
    agent_id = "a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a"
    assert agent_id in AGENT_REGISTRY, "EDA Agent not registered"


def test_eda_agent_execution():
    """Test EDA agent execution"""
    # Get agent
    agent_id = "a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a"
    agent_class = AGENT_REGISTRY[agent_id]
    agent = agent_class()
    
    # Generate test data
    df = generate_test_data()
    
    # Save to temp file
    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
        df.to_csv(f.name, index=False)
        test_file = f.name
    
    # Create temp output directory
    output_dir = tempfile.mkdtemp()
    
    try:
        # Execute agent
        result = agent.run({
            "file_path": test_file,
            "openai_api_key": "sk-test-key",  # Use test key
            "output_dir": output_dir
        })
        
        # Verify results
        assert "summary" in result
        assert "report_path" in result
        assert "charts_directory" in result
        
        summary = result["summary"]
        assert summary["total_rows"] == 100
        assert summary["total_columns"] == 4
        
        # Verify files created
        assert Path(result["report_path"]).exists()
        assert Path(result["charts_directory"]).exists()
        
        print("✅ EDA Agent test passed!")
        
    finally:
        # Cleanup
        Path(test_file).unlink()


if __name__ == "__main__":
    test_eda_agent_registered()
    test_eda_agent_execution()
```

**Run tests:**

```bash
pytest tests/test_eda_agent.py -v
```

---

## Troubleshooting

### Issue 1: Agent Not Found in Registry

**Symptoms:**
```python
KeyError: 'a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a'
```

**Solutions:**

1. Check if file is imported:
```bash
grep -r "from .eda_agentgrid import" app/agents/__init__.py
```

2. Verify file exists:
```bash
ls -l app/agents/eda_agentgrid.py
```

3. Check for import errors:
```python
from app.agents import eda_agentgrid
print("Import successful!")
```

4. Restart backend after adding import

### Issue 2: httpx Version Conflict

**Symptoms:**
```
TypeError: ChatOpenAI.__init__() got an unexpected keyword argument 'proxies'
```

**Solutions:**

1. Check httpx version:
```bash
pip show httpx
```

2. If version is >= 0.28, reinstall correct version:
```bash
pip uninstall -y httpx
pip install httpx==0.27.2
```

3. Restart backend

### Issue 3: Database Record Missing

**Symptoms:**
- Agent not visible in frontend
- 404 when accessing agent endpoint

**Solutions:**

1. Verify database record:
```sql
SELECT * FROM agents WHERE id = 'a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a';
```

2. If missing, re-run seed script or SQL insertion

3. Check database logs for errors

### Issue 4: OpenAI API Errors

**Symptoms:**
```
AuthenticationError: Invalid API key
RateLimitError: Rate limit exceeded
```

**Solutions:**

1. Verify API key is valid:
```bash
curl https://api.openai.com/v1/models \
  -H "Authorization: Bearer sk-your-key" \
  | jq '.data[0].id'
```

2. Check OpenAI account has credits

3. Implement rate limiting in production

### Issue 5: File Permission Errors

**Symptoms:**
```
PermissionError: [Errno 13] Permission denied: '/var/agentgrid/eda_outputs'
```

**Solutions:**

1. Create output directory with correct permissions:
```bash
sudo mkdir -p /var/agentgrid/eda_outputs
sudo chown agentgrid:agentgrid /var/agentgrid/eda_outputs
sudo chmod 755 /var/agentgrid/eda_outputs
```

2. Or use temp directory:
```python
output_dir = tempfile.mkdtemp(prefix="eda_output_")
```

---

## Production Deployment

### Pre-Deployment Checklist

- [ ] All dependencies installed and tested
- [ ] UUID generated and configured
- [ ] Agent registered in database
- [ ] Import added to `__init__.py`
- [ ] Tests passing
- [ ] API endpoints tested
- [ ] Frontend integration verified
- [ ] Error handling tested
- [ ] Logging configured
- [ ] Monitoring setup
- [ ] Backup plan in place

### Deployment Steps

1. **Stage Environment**
```bash
# Deploy to staging first
git checkout develop
git pull origin develop
# Copy files and test
```

2. **Run Tests**
```bash
pytest tests/ -v --cov=app/agents
```

3. **Database Migration** (if schema changes)
```bash
alembic revision --autogenerate -m "Add EDA agent"
alembic upgrade head
```

4. **Deploy to Production**
```bash
git checkout main
git merge develop
git push origin main

# Pull on production server
ssh production-server
cd /var/www/agentgrid/backend
git pull origin main
source venv/bin/activate
pip install -r requirements_agentgrid.txt
sudo systemctl restart agentgrid-backend
```

5. **Verify Deployment**
```bash
# Check logs
tail -f /var/log/agentgrid/backend.log

# Test endpoint
curl https://your-domain.com/api/v1/agents | jq '.[] | select(.name == "EDA Agent")'
```

### Monitoring

**Add to monitoring dashboard:**

```python
# Metrics to track
- agent_execution_count
- agent_execution_duration
- agent_execution_errors
- file_sizes_processed
- memory_usage
```

**Setup alerts:**

- Execution failures > 5% in 5 minutes
- Average execution time > 2 minutes
- Memory usage > 80%
- Error rate spike

---

## Maintenance

### Regular Tasks

**Daily:**
- Monitor execution logs
- Check error rates
- Verify disk space for outputs

**Weekly:**
- Review performance metrics
- Check for dependency updates
- Test with sample data

**Monthly:**
- Security audit of dependencies
- Performance optimization review
- User feedback analysis

### Updating the Agent

1. **Make changes** to `eda_agentgrid.py`
2. **Update version** in metadata:
```python
"agent_version": "1.0.1-agentgrid"
```
3. **Test changes** locally
4. **Deploy** following deployment steps
5. **Update documentation**

### Backup Strategy

```bash
# Backup agent code
cp app/agents/eda_agentgrid.py backups/eda_agentgrid_$(date +%Y%m%d).py

# Backup database record
pg_dump -U user -d agentgrid_db \
  -t agents \
  --where="id='a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a'" \
  > backups/eda_agent_$(date +%Y%m%d).sql
```

---

## Support & Resources

### Getting Help

1. **Check logs first:**
```bash
tail -100 /var/log/agentgrid/backend.log | grep -i eda
```

2. **Review error messages** carefully

3. **Consult this guide's** troubleshooting section

4. **Check AgentGrid documentation**

### Useful Commands

```bash
# View agent in registry
python -m app.scripts.list_agents

# Test agent execution
python -m app.scripts.test_agent a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a

# View execution history
psql -d agentgrid_db -c "
  SELECT * FROM agent_executions 
  WHERE agent_id = 'a7f8d3e2-1b4c-4a5d-9e2f-7c8b9d0e1f2a' 
  ORDER BY created_at DESC 
  LIMIT 10;
"
```

---

## Success Indicators

You'll know integration is successful when:

✅ Agent appears in database
✅ Agent appears in agent registry  
✅ Agent visible in frontend  
✅ Test execution completes successfully  
✅ Charts are generated  
✅ Report is created  
✅ No errors in logs  
✅ Frontend can trigger execution  
✅ Results are accessible  

---

**Integration Complete!** 🎉

Your EDA Agent is now fully integrated into AgentGrid and ready for production use.
