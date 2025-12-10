# Sales Reporting Agent - AgentGrid Integration

## Overview
Professional sales analytics agent that generates comprehensive reports with AI-powered insights and visualizations for weekly, monthly, and yearly performance.

## Features
- ✅ **AgentGrid Compatible**: Follows the Manual Agent Development Guide format
- 📊 **Multi-Period Analysis**: Weekly, Monthly, and Yearly summaries
- 🤖 **AI-Powered Insights**: GPT-4o-mini generates executive-level narratives
- 📈 **Visualizations**: Automatic chart generation (base64-encoded)
- 🔄 **Flexible Input**: Supports CSV, Excel, and JSON files
- 🏗️ **Production-Ready**: Stateless, error-handled, and well-documented

## Files Included

### 1. `sales_reporting_agent.py`
The main agent implementation following the required format:
- Inherits from `BaseAgent`
- Implements proper input/output schemas
- Includes `run()` method with complete logic
- Ready for AgentGrid integration

### 2. `test_sales_agent_colab.py`
Comprehensive testing script for Google Colab:
- Automatic test data generation
- Two test scenarios (generated + custom upload)
- Visual result display
- Complete error handling

## Quick Start (Google Colab)

### Step 1: Setup
```python
# Copy the entire test_sales_agent_colab.py file into a Colab notebook
# Or upload it and run:
!python test_sales_agent_colab.py
```

### Step 2: Add API Key
Add your OpenAI API key to Colab secrets:
1. Click the 🔑 icon in left sidebar
2. Add secret: `OPENAI_API_KEY`
3. Paste your key

### Step 3: Run Tests
The script will:
1. Install required packages
2. Generate test sales data
3. Run the agent
4. Display results with visualizations
5. Offer to test with your own file

## Integration with AgentGrid

### Step 1: Get the Agent ID
```bash
# The agent already has a UUID generated
# You can see it in the output when running the main agent file
python sales_reporting_agent.py
```

### Step 2: Copy Agent to Backend
```bash
# Copy the agent file to your AgentGrid backend
cp sales_reporting_agent.py backend/agentgrid-backend/app/agents/
```

### Step 3: Register in Database
```sql
-- Execute this SQL in your database
-- Replace YOUR-USER-ID with actual creator ID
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
    'YOUR-AGENT-UUID-HERE',  -- From Step 1
    'Sales Reporting Agent', 
    'Advanced sales analytics agent that generates professional reports with AI-powered insights and visualizations for weekly, monthly, and yearly performance.', 
    'analytics', 
    15.0, 
    'active', 
    '{}', 
    'YOUR-USER-ID', 
    CURRENT_TIMESTAMP, 
    CURRENT_TIMESTAMP
);
```

### Step 4: Import in Backend
Edit `backend/agentgrid-backend/app/agents/__init__.py`:
```python
from .sales_reporting_agent import SalesReportingAgent
```

### Step 5: Restart Backend
```bash
# Restart your backend server
# The agent will be automatically registered and available
```

## Agent Schema

### Inputs
| Name | Type | Description | Required |
|------|------|-------------|----------|
| file_data | file | Sales dataset (CSV/Excel/JSON) | ✓ |
| date_column | string | Name of date column | ✓ |
| sales_column | string | Name of sales column | ✓ |
| openai_api_key | string | OpenAI API key | ✓ |

### Outputs
| Name | Type | Description |
|------|------|-------------|
| weekly_summary | object | Weekly analysis with AI description + data |
| monthly_summary | object | Monthly analysis with AI description + data |
| yearly_summary | object | Yearly analysis with AI description + data |
| graphs | array | Base64-encoded chart images |
| meta | object | Generation metadata |
| report_json | string | Complete report as JSON |

## Example Usage

### Using the Agent Directly
```python
from sales_reporting_agent import SalesReportingAgent

agent = SalesReportingAgent()

result = agent.run({
    "file_data": "sales_data.csv",
    "date_column": "date",
    "sales_column": "revenue",
    "openai_api_key": "sk-..."
})

print(result["weekly_summary"]["description"])
print(result["monthly_summary"]["description"])
print(result["yearly_summary"]["description"])

# Save charts
for i, graph_base64 in enumerate(result["graphs"]):
    with open(f"chart_{i}.png", "wb") as f:
        f.write(base64.b64decode(graph_base64))
```

### Via AgentGrid API
```bash
curl -X POST "http://localhost:8000/api/v1/agents/{AGENT_ID}/execute" \
  -H "Content-Type: application/json" \
  -d '{
    "file_data": "path/to/sales.csv",
    "date_column": "date",
    "sales_column": "sales",
    "openai_api_key": "sk-..."
  }'
```

## Data Format Requirements

Your sales data file should have at minimum:
- **Date column**: Any format parseable by pandas (e.g., "2024-01-15", "01/15/2024")
- **Sales column**: Numeric values (revenue, sales amount, etc.)

### Example CSV
```csv
date,sales
2024-01-01,1250.50
2024-01-02,1350.75
2024-01-03,980.25
...
```

### Example Excel
| date | sales |
|------|-------|
| 2024-01-01 | 1250.50 |
| 2024-01-02 | 1350.75 |
| 2024-01-03 | 980.25 |

## Architecture

### Agent Flow
```
1. Input Validation
   ↓
2. Data Loading (CSV/Excel/JSON)
   ↓
3. Data Preparation & Cleaning
   ↓
4. Aggregation (Weekly/Monthly/Yearly)
   ↓
5. AI Summary Generation (GPT-4o-mini)
   ↓
6. Chart Generation (3 charts)
   ↓
7. Result Compilation & Return
```

### Key Components

#### 1. PromptTemplates Class
Generates structured prompts for different time periods with specific KPIs and analysis requirements.

#### 2. SalesReportingAgent Class
Main agent implementation:
- `run()`: Entry point, orchestrates entire workflow
- `_load_data()`: Handles multiple file formats
- `_prepare_data()`: Cleans and validates data
- `_aggregate_*()`: Creates weekly/monthly/yearly summaries
- `_generate_summary()`: Calls OpenAI API for insights
- `_generate_charts()`: Creates visualizations

#### 3. SYSTEM_PROMPT
Strong system prompt ensuring:
- Professional financial language
- Executive-level insights
- No repetition or disclaimers
- Focus on business intelligence

## Testing

### Automated Tests (Colab)
```python
# Run the complete test suite
!python test_sales_agent_colab.py
```

Tests include:
1. ✓ Generated test data (365 days)
2. ✓ Custom file upload
3. ✓ Input validation
4. ✓ Output verification
5. ✓ Chart generation
6. ✓ JSON export

### Manual Testing
```python
# Generate test data
from test_sales_agent_colab import generate_test_sales_data

df = generate_test_sales_data(num_days=180)
df.to_csv("test.csv", index=False)

# Run agent
agent = SalesReportingAgent()
result = agent.run({
    "file_data": "test.csv",
    "date_column": "date",
    "sales_column": "sales",
    "openai_api_key": "sk-..."
})
```

## Dependencies

```txt
pandas>=2.0.0
matplotlib>=3.5.0
openai>=1.0.0
openpyxl>=3.0.0  # For Excel support
```

Install in Colab:
```bash
!pip install openai pandas matplotlib openpyxl
```

## Error Handling

The agent includes comprehensive error handling:

### Input Validation
```python
if not all([file_data, date_column, sales_column, api_key]):
    raise ValueError("Missing required inputs")
```

### File Format Validation
```python
if ext not in ["csv", "xlsx", "xls", "json"]:
    raise ValueError(f"Unsupported file format: {ext}")
```

### Data Validation
```python
df = df.dropna(subset=[date_col, sales_col])
if df.empty:
    raise ValueError("No valid data after cleaning")
```

## Best Practices

### 1. Statelessness
The agent is completely stateless - all state is passed via inputs.

### 2. Security
- No arbitrary code execution
- API keys handled securely
- Input validation on all parameters

### 3. Performance
- Efficient pandas operations
- Vectorized calculations
- Minimal memory footprint

### 4. Maintainability
- Clear function separation
- Comprehensive docstrings
- Type hints throughout

## Customization

### Modify AI Prompts
Edit `PromptTemplates` class:
```python
@staticmethod
def weekly(total, avg, maxv, minv, trans, count, dr):
    return f"""
    Your custom prompt here...
    """
```

### Add New Aggregations
```python
def _aggregate_quarterly(self, df, date_col, sales_col):
    df_copy = df.copy()
    df_copy["year"] = df_copy[date_col].dt.year
    df_copy["quarter"] = df_copy[date_col].dt.quarter
    # ... aggregation logic
```

### Change AI Model
```python
response = client.chat.completions.create(
    model="gpt-4",  # Change model here
    messages=[...]
)
```

## Troubleshooting

### Issue: "Module not found"
```bash
# Install missing packages
!pip install openai pandas matplotlib openpyxl
```

### Issue: "API key not found"
```python
# Verify API key is set
from google.colab import userdata
print(userdata.get("OPENAI_API_KEY")[:10])
```

### Issue: "Date parsing failed"
Ensure your date column has valid dates:
```python
df['date'] = pd.to_datetime(df['date'], format='%Y-%m-%d')
```

### Issue: "Empty dataset after cleaning"
Check for missing values:
```python
print(df[['date', 'sales']].isnull().sum())
```

## Production Deployment

### Environment Variables
```bash
export OPENAI_API_KEY="sk-..."
export AGENTGRID_DB_URL="postgresql://..."
```

### Resource Requirements
- **Memory**: ~512MB for typical datasets (<100k rows)
- **CPU**: Minimal (mostly I/O bound)
- **Storage**: Temporary files cleaned automatically

### Scaling Considerations
- Agent is stateless → safe for concurrent execution
- Consider caching OpenAI responses for repeated analysis
- Use database for large datasets instead of file uploads

## Support & Contribution

### Questions?
Create an issue in the repository

### Want to Contribute?
1. Fork the repository
2. Create a feature branch
3. Add tests for new features
4. Submit a pull request

## License
MIT License - feel free to use in your projects!

## Changelog

### Version 1.0.0 (Initial Release)
- ✓ AgentGrid-compatible implementation
- ✓ Weekly/Monthly/Yearly analysis
- ✓ AI-powered insights with GPT-4o-mini
- ✓ Base64-encoded chart generation
- ✓ Comprehensive testing suite
- ✓ Production-ready error handling

---

**Built with ❤️ for AgentGrid by Data Nest**
