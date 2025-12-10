# Quick Integration Guide

## 🚀 5-Minute Setup for AgentGrid

### Step 1: Generate UUID (1 min)
```bash
python -c "import uuid; print(uuid.uuid4())"
# Copy the output UUID
```

### Step 2: Update Agent Code (1 min)
Open `sales_reporting_agent.py` and replace:
```python
SALES_AGENT_ID = str(uuid.uuid4())  # Replace with your UUID
```
With:
```python
SALES_AGENT_ID = "your-uuid-from-step-1"
```

### Step 3: Database Registration (1 min)
Run this SQL (replace placeholders):
```sql
INSERT INTO agents (id, name, description, category, price_per_run, status, config, creator_id, created_at, updated_at)
VALUES (
    'your-uuid-from-step-1', 
    'Sales Reporting Agent', 
    'Advanced sales analytics agent that generates professional reports with AI-powered insights and visualizations for weekly, monthly, and yearly performance.', 
    'analytics', 
    15.0, 
    'active', 
    '{}', 
    'your-user-id-here',
    CURRENT_TIMESTAMP, 
    CURRENT_TIMESTAMP
);
```

### Step 4: Copy to Backend (1 min)
```bash
cp sales_reporting_agent.py backend/agentgrid-backend/app/agents/
```

### Step 5: Import & Restart (1 min)
Edit `backend/agentgrid-backend/app/agents/__init__.py`:
```python
from .sales_reporting_agent import SalesReportingAgent
```

Restart backend:
```bash
cd backend/agentgrid-backend
# Your restart command here (e.g., pm2 restart, systemctl restart, etc.)
```

## ✅ Verification

### Check Agent is Loaded
```bash
curl http://localhost:8000/api/v1/agents
# Should see "Sales Reporting Agent" in the list
```

### Test Execution
```bash
curl -X POST "http://localhost:8000/api/v1/agents/your-uuid/execute" \
  -H "Content-Type: application/json" \
  -d @test_payload.json
```

## 🧪 Testing in Google Colab

### Option 1: Full Test Suite
1. Open Google Colab
2. Upload `test_sales_agent_colab.py`
3. Run all cells
4. Add OpenAI API key to secrets (🔑 icon)
5. Follow on-screen instructions

### Option 2: Quick Test
```python
# In a new Colab notebook, paste this:
!pip install openai pandas matplotlib openpyxl -q

# Then paste the entire agent code from sales_reporting_agent.py

# Generate test data
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

dates = pd.date_range(start='2024-01-01', periods=365, freq='D')
sales = [1000 * (1 + i/365) * (0.7 if d.dayofweek >= 5 else 1.0) * np.random.normal(1, 0.15) 
         for i, d in enumerate(dates)]
df = pd.DataFrame({'date': dates, 'sales': sales})
df.to_csv('test.csv', index=False)

# Run agent
from google.colab import userdata
agent = SalesReportingAgent()
result = agent.run({
    "file_data": "test.csv",
    "date_column": "date",
    "sales_column": "sales",
    "openai_api_key": userdata.get("OPENAI_API_KEY")
})

# View results
print(result["weekly_summary"]["description"])
```

## 📊 Expected Results

After successful integration, you should see:

1. **Agent Listed**: In AgentGrid frontend agents list
2. **Inputs Form**: Auto-generated with 4 fields
3. **Execution**: Returns JSON with summaries + charts
4. **Charts**: 3 base64-encoded PNG images
5. **Summaries**: AI-generated executive narratives

## 🐛 Common Issues

### "Agent not found in registry"
- Verify import in `__init__.py`
- Check backend restart was successful
- Ensure UUID matches database entry

### "OpenAI API error"
- Verify API key is valid
- Check OpenAI account has credits
- Ensure network allows OpenAI API calls

### "File format not supported"
- Check file extension is .csv, .xlsx, .xls, or .json
- Verify file is not corrupted
- Ensure file has date and sales columns

### "No data after cleaning"
- Check for missing values in date/sales columns
- Verify date format is parseable
- Ensure sales values are numeric

## 📞 Need Help?

1. Check the full README.md
2. Review test_sales_agent_colab.py for examples
3. Open an issue in the repository
4. Contact: [Your contact info]

---

**Ready to go! 🎉**
