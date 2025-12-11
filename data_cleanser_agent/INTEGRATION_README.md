# DataCleanser Agent - Backend Integration Guide

## 🎯 Objective

Integrate the **DataCleanser AI Agent** into AgentGrid backend to provide automated data quality improvement services via API. This agent detects and fixes data quality issues in CSV, Excel, and JSON files.

---

## 📋 What This Agent Does

### Core Capabilities
- **Detects Issues**: Missing values, duplicates, formatting inconsistencies, type mismatches, outliers
- **Fixes Automatically**: Fills missing data, removes duplicates, standardizes formats, converts types
- **AI-Powered**: Optional OpenAI integration for intelligent recommendations
- **Production-Ready**: Stateless, error-handling, base64 I/O, proper validation

### Use Cases
1. **Data Pipeline Preprocessing** - Clean raw data before analysis
2. **ETL Workflows** - Standardize data from multiple sources
3. **Data Migration** - Fix legacy data during system migrations
4. **API Data Validation** - Ensure data quality at API endpoints
5. **Automated Reports** - Generate clean datasets for business intelligence

---

## 🚀 Quick Integration (5 Steps)

### Step 1: Copy Agent File

```bash
# Copy to your agents directory
cp data_cleanser_agentgrid.py backend/agentgrid-backend/app/agents/data_cleanser.py
```

**File location**: `backend/agentgrid-backend/app/agents/data_cleanser.py`

---

### Step 2: Install Dependencies

Add to `backend/agentgrid-backend/requirements.txt`:

```txt
# DataCleanser Agent Dependencies
pandas>=2.0.0
numpy>=1.24.0
openpyxl>=3.1.0
python-dateutil>=2.8.0
phonenumbers>=8.13.0
email-validator>=2.0.0
scikit-learn>=1.3.0
openai>=1.0.0  # Optional, for AI features
```

Then install:

```bash
cd backend/agentgrid-backend
pip install -r requirements.txt
```

---

### Step 3: Register Agent in Database

**IMPORTANT**: Update `YOUR-USER-ID-HERE` with actual creator user ID before running.

```sql
-- Execute this SQL in your database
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
    'a7f3c2d1-8e4b-4a9c-b5d6-3f2e1a9c8b7d',
    'DataCleanser Agent',
    'AI-powered data cleaning agent that automatically detects and fixes data quality issues in CSV, Excel, and JSON files. Handles missing values, duplicates, formatting inconsistencies, type mismatches, and outliers.',
    'data-processing',
    25.0,
    'active',
    '{"version": "2.0.0", "ai_enabled": true, "max_file_size_mb": 50}',
    'YOUR-USER-ID-HERE',  -- ⚠️ UPDATE THIS!
    CURRENT_TIMESTAMP,
    CURRENT_TIMESTAMP
);
```

**PostgreSQL**:
```bash
psql -U username -d agentgrid_db -c "INSERT INTO agents..."
```

**MySQL**:
```bash
mysql -u username -p agentgrid_db -e "INSERT INTO agents..."
```

---

### Step 4: Import Agent

Add to `backend/agentgrid-backend/app/agents/__init__.py`:

```python
from .data_cleanser import DataCleanserAgent
```

**Full file should look like**:
```python
from .base import BaseAgent, AgentInput, AgentOutput
from .registry import AGENT_REGISTRY, register_agent
from .data_cleanser import DataCleanserAgent  # Add this line
# ... other imports
```

---

### Step 5: Restart Backend

```bash
cd backend/agentgrid-backend
uvicorn app.main:app --reload
```

**Verify it's running**:
```bash
curl http://localhost:8000/api/v1/agents | grep "DataCleanser"
```

---

## 🔑 Optional: Enable AI Features

For AI-powered analysis (column standardization, smart type inference, anomaly explanation):

```bash
# Add to .env file
export OPENAI_API_KEY=sk-your-api-key-here
```

Or set in environment:
```bash
OPENAI_API_KEY=sk-your-key uvicorn app.main:app --reload
```

**Note**: Agent works without API key using rule-based cleaning only.

---

## 📡 API Usage

### Endpoint
```
POST /api/v1/agents/a7f3c2d1-8e4b-4a9c-b5d6-3f2e1a9c8b7d/execute
```

### Request Format

```json
{
  "file_data": "base64_encoded_file_content",
  "file_type": "csv",
  "numeric_strategy": "median",
  "categorical_strategy": "mode",
  "duplicate_strategy": "first",
  "standardize_dates": true,
  "standardize_text": true,
  "remove_outliers": false,
  "use_ai": true
}
```

### Input Parameters

| Parameter | Type | Required | Default | Options |
|-----------|------|----------|---------|---------|
| `file_data` | string | ✅ Yes | - | Base64 encoded file |
| `file_type` | string | ✅ Yes | - | `csv`, `xlsx`, `xls`, `json` |
| `numeric_strategy` | string | No | `median` | `mean`, `median`, `mode`, `forward_fill`, `zero` |
| `categorical_strategy` | string | No | `mode` | `mode`, `unknown`, `forward_fill` |
| `duplicate_strategy` | string | No | `first` | `first`, `last`, `most_complete` |
| `standardize_dates` | boolean | No | `true` | `true`, `false` |
| `standardize_text` | boolean | No | `true` | `true`, `false` |
| `remove_outliers` | boolean | No | `false` | `true`, `false` |
| `use_ai` | boolean | No | `true` | `true`, `false` |

### Response Format

```json
{
  "cleaned_data": "base64_encoded_cleaned_csv",
  "cleaning_report": [
    {
      "column": "region",
      "issue": "missing_values",
      "action": "Filled with mode",
      "before": 14,
      "after": 0
    }
  ],
  "issues_detected": {
    "missing_values": {},
    "duplicates": {},
    "formatting": {},
    "data_types": {},
    "outliers": {}
  },
  "summary": {
    "original_rows": 55,
    "cleaned_rows": 54,
    "rows_removed": 1,
    "total_columns": 8,
    "operations_performed": 10,
    "timestamp": "2024-12-11T05:12:36"
  }
}
```

---

## 🧪 Testing

### Quick Test with cURL

```bash
# 1. Encode a test CSV file
FILE_DATA=$(base64 -w 0 test_data.csv)

# 2. Call the API
curl -X POST http://localhost:8000/api/v1/agents/a7f3c2d1-8e4b-4a9c-b5d6-3f2e1a9c8b7d/execute \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -d "{
    \"file_data\": \"$FILE_DATA\",
    \"file_type\": \"csv\",
    \"numeric_strategy\": \"median\",
    \"standardize_dates\": true
  }"
```

### Python Test Script

```python
import requests
import base64

# Read and encode file
with open('data.csv', 'rb') as f:
    file_data = base64.b64encode(f.read()).decode()

# Execute agent
response = requests.post(
    'http://localhost:8000/api/v1/agents/a7f3c2d1-8e4b-4a9c-b5d6-3f2e1a9c8b7d/execute',
    json={
        'file_data': file_data,
        'file_type': 'csv',
        'numeric_strategy': 'median',
        'standardize_dates': True
    },
    headers={'Authorization': 'Bearer YOUR_TOKEN'}
)

# Get result
result = response.json()
cleaned_csv = base64.b64decode(result['cleaned_data']).decode()

print(f"Processed {result['summary']['original_rows']} rows")
print(f"Performed {result['summary']['operations_performed']} operations")
```

### Verify Agent Registration

```bash
# Check if agent is registered
curl http://localhost:8000/api/v1/agents/a7f3c2d1-8e4b-4a9c-b5d6-3f2e1a9c8b7d
```

Expected response:
```json
{
  "id": "a7f3c2d1-8e4b-4a9c-b5d6-3f2e1a9c8b7d",
  "name": "DataCleanser Agent",
  "status": "active",
  ...
}
```

---

## ✅ Validation Checklist

Before marking as complete, verify:

- [ ] Agent file copied to `app/agents/data_cleanser.py`
- [ ] All dependencies installed (`pip list | grep pandas`)
- [ ] Database record created (check agents table)
- [ ] Agent imported in `__init__.py`
- [ ] Backend restarted without errors
- [ ] Agent appears in GET `/api/v1/agents` response
- [ ] Test API call succeeds
- [ ] Cleaned data is returned correctly

---

## 🐛 Troubleshooting

### Issue: "Module not found: app.agents.base"
**Solution**: Ensure you're in the correct directory structure:
```
backend/agentgrid-backend/
├── app/
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── base.py
│   │   ├── registry.py
│   │   └── data_cleanser.py  ← Your file here
```

### Issue: "Agent not found in registry"
**Solution**: 
1. Check `__init__.py` has the import
2. Restart the backend
3. Verify no Python syntax errors: `python -m py_compile app/agents/data_cleanser.py`

### Issue: "Missing dependencies"
**Solution**:
```bash
pip install pandas numpy openpyxl python-dateutil phonenumbers email-validator scikit-learn
```

### Issue: "Invalid base64 encoded file_data"
**Solution**: Ensure proper base64 encoding:
```python
import base64
file_data = base64.b64encode(open('file.csv', 'rb').read()).decode()
```

### Issue: "OpenAI API key not found" (when use_ai=true)
**Solution**: Either set the environment variable or set `use_ai: false` in request

### Issue: Database insert fails
**Solution**: Check if agent ID already exists:
```sql
SELECT * FROM agents WHERE id = 'a7f3c2d1-8e4b-4a9c-b5d6-3f2e1a9c8b7d';
-- If exists, delete first or use a new UUID
```

---

## 📊 Performance Notes

- **Average execution time**: ~0.07 seconds for typical datasets
- **Memory usage**: ~10x file size for CSV, ~15x for Excel
- **Recommended file size limits**: 
  - Small: < 5 MB
  - Medium: 5-25 MB
  - Large: 25-50 MB
- **Concurrent requests**: Stateless design supports parallel execution

---

## 🔒 Security Considerations

- ✅ **Stateless**: No data persists between requests
- ✅ **No disk writes**: All processing in-memory
- ✅ **Input validation**: File type and format checked
- ✅ **Error handling**: Exceptions raised for invalid inputs
- ✅ **API key security**: Loaded from environment only
- ⚠️ **File size**: Consider adding size limits in production
- ⚠️ **Rate limiting**: Recommend rate limits for production use

---

## 📦 What Gets Cleaned

### ✅ Data Quality Issues Fixed

1. **Missing Values**
   - Empty cells, null, "N/A", "Unknown", etc.
   - Fills with mean/median/mode or forward-fill

2. **Duplicates**
   - Exact row matches
   - Keeps first, last, or most complete

3. **Date Formats**
   - Converts: `01/20/2024`, `2-15-24`, `2024-02-10`
   - To: `2024-01-20` (ISO format)

4. **Text Case**
   - "JOHN" → "John"
   - "jane" → "Jane"
   - "  alice  " → "Alice"

5. **Phone Numbers**
   - `555-123-4567` → `+15551234567` (E.164)
   - `(555) 234-5678` → `+15552345678`

6. **Email Validation**
   - Removes invalid emails
   - Normalizes valid ones

7. **Data Types**
   - "$950" → 950
   - "1,250.50" → 1250.50

8. **Outliers**
   - IQR-based detection
   - Replace with median (optional)

---

## 🎯 Integration Complete

Once all steps are complete, the agent is available at:

```
POST /api/v1/agents/a7f3c2d1-8e4b-4a9c-b5d6-3f2e1a9c8b7d/execute
```

Your frontend/clients can now:
- Upload files via API
- Receive cleaned data
- View detailed cleaning reports
- Access issue detection summaries

---

## 📞 Support

For issues during integration:
1. Check logs: `tail -f backend/agentgrid-backend/logs/app.log`
2. Verify agent loaded: `grep "DataCleanser" logs/app.log`
3. Test in isolation: Run the Python test script first
4. Review error messages: Agent raises descriptive ValueErrors

---

## 📄 Agent Details

- **Agent ID**: `a7f3c2d1-8e4b-4a9c-b5d6-3f2e1a9c8b7d`
- **Category**: `data-processing`
- **Version**: `2.0.0`
- **Status**: `active`
- **Cost**: 25 credits per run (configurable)

---

**✅ Integration Complete - Agent Ready for Production!**
