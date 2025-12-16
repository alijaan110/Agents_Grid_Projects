# ColumnExplainer Agent

**Production-Grade Data Documentation with LangGraph & OpenAI**

> Automatically analyze datasets and generate comprehensive, human-readable documentation for every column using AI-powered insights.

---

## 📋 Table of Contents

- [Problem Statement](#-problem-statement)
- [Solution Overview](#-solution-overview)
- [Architecture](#-architecture)
- [Setup Instructions](#-setup-instructions)
- [Usage Guide](#-usage-guide)
- [Output Format](#-output-format)
- [Examples](#-examples)
- [Troubleshooting](#-troubleshooting)
- [Limitations](#-limitations)
- [Future Enhancements](#-future-enhancements)

---

## 🎯 Problem Statement

### The Challenge

Data teams face a critical documentation gap:

- **Undocumented Datasets**: Data analysts receive datasets with cryptic column names like `cust_id`, `amt_tot`, `flag_xyz` with no context
- **Knowledge Loss**: When team members leave, institutional knowledge about data meaning disappears
- **Time Waste**: Analysts spend hours reverse-engineering what columns mean instead of analyzing data
- **Errors**: Misunderstanding column meanings leads to incorrect analysis and poor business decisions
- **Scalability**: Manual documentation doesn't scale with growing data volumes

### Who Faces This?

- **Data Analysts**: Struggling to understand new datasets
- **Data Engineers**: Need to document ETL pipeline outputs
- **Business Users**: Receiving data exports without context
- **Data Scientists**: Building models on poorly understood features
- **Consultants**: Onboarding to client data environments

### Cost of Not Solving

- 20-40% of analyst time wasted on data exploration
- Incorrect assumptions leading to flawed insights
- Compliance risks from mishandled sensitive data
- Delayed project timelines due to clarification loops

---

## 💡 Solution Overview

ColumnExplainer Agent is an **intelligent, automated documentation system** that combines statistical analysis with AI-powered natural language understanding to create comprehensive column documentation.

### Key Features

✅ **Multi-Format Support**: CSV, Excel (.xlsx, .xls), and JSON files  
✅ **Deep Statistical Analysis**: Automatic profiling of numeric, categorical, datetime, and text columns  
✅ **AI-Powered Explanations**: Uses OpenAI GPT-4o-mini to generate business-friendly descriptions  
✅ **Pattern Detection**: Identifies IDs, emails, phone numbers, URLs, codes automatically  
✅ **Relationship Discovery**: Detects foreign keys, hierarchies, and derived columns  
✅ **Quality Scoring**: Assigns 0-100 quality scores based on completeness and consistency  
✅ **Production-Ready**: Works in Google Colab and local environments with robust error handling  

### How It Works

1. **Load**: Reads your dataset with automatic format detection and encoding handling
2. **Profile**: Analyzes each column's statistical properties, patterns, and data quality
3. **Explain**: Generates AI-powered descriptions of what each column means for business users
4. **Relate**: Detects relationships between columns (foreign keys, hierarchies, groupings)
5. **Document**: Combines everything into a comprehensive JSON documentation file
6. **Export**: Saves human-readable documentation with quality scores and recommendations

### Value Proposition

- **Save Time**: Automate 80% of manual documentation work
- **Improve Quality**: Consistent, comprehensive documentation every time
- **Enable Self-Service**: Business users can understand data without technical help
- **Reduce Errors**: Clear descriptions prevent misinterpretation
- **Scale Easily**: Document 100 columns as easily as 10

---

## 🏗️ Architecture

### High-Level Architecture

```
┌─────────────────┐
│   Data Input    │ CSV, Excel, JSON
└────────┬────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────┐
│              LangGraph Workflow Engine                  │
│                                                         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐ │
│  │ Data Loader  │→ │Column Profiler│→ │LLM Explainer │ │
│  │   (Node 1)   │  │   (Node 2)    │  │  (Node 3)    │ │
│  └──────────────┘  └──────────────┘  └──────────────┘ │
│         │                  │                  │         │
│         ▼                  ▼                  ▼         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐ │
│  │Relationship  │→ │Documentation │→ │   Output     │ │
│  │  Detector    │  │   Builder    │  │  Exporter    │ │
│  │  (Node 4)    │  │   (Node 5)   │  │  (Node 6)    │ │
│  └──────────────┘  └──────────────┘  └──────────────┘ │
│                                                         │
└─────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────┐
│ JSON Output     │ Comprehensive Documentation
└─────────────────┘
```

### LangGraph Workflow

```
START
  ↓
┌─────────────────────────────────────────────────────────┐
│ Node 1: data_loader_node                                │
│ • Validate file exists and is readable                  │
│ • Check file size and format                            │
│ • Load data with encoding detection                     │
│ • Validate DataFrame structure                          │
└──────────────────────┬──────────────────────────────────┘
                       ↓
┌─────────────────────────────────────────────────────────┐
│ Node 2: column_profiler_node                            │
│ • Detect column type (numeric/categorical/datetime/etc) │
│ • Calculate statistics for each type                    │
│ • Detect patterns (IDs, emails, phones, URLs)           │
│ • Extract sample values                                 │
│ • Calculate quality scores                              │
└──────────────────────┬──────────────────────────────────┘
                       ↓
┌─────────────────────────────────────────────────────────┐
│ Node 3: llm_explainer_node                              │
│ • Format column statistics for LLM                      │
│ • Generate AI-powered explanations (OpenAI API)         │
│ • Create business-friendly descriptions                 │
│ • Identify typical use cases                            │
│ • Classify column types (dimension/metric/etc)          │
│ • Retry with exponential backoff on failures            │
└──────────────────────┬──────────────────────────────────┘
                       ↓
┌─────────────────────────────────────────────────────────┐
│ Node 4: relationship_detector_node                      │
│ • Find foreign key relationships                        │
│ • Detect hierarchies (parent-child relationships)       │
│ • Group related columns by naming patterns              │
│ • Identify derived/calculated columns                   │
└──────────────────────┬──────────────────────────────────┘
                       ↓
┌─────────────────────────────────────────────────────────┐
│ Node 5: documentation_builder_node                      │
│ • Combine all analysis results                          │
│ • Build comprehensive JSON structure                    │
│ • Calculate summary statistics                          │
│ • Generate quality reports                              │
└──────────────────────┬──────────────────────────────────┘
                       ↓
┌─────────────────────────────────────────────────────────┐
│ Node 6: output_exporter_node                            │
│ • Create output filename                                │
│ • Save JSON with pretty formatting                      │
│ • Validate output structure                             │
└──────────────────────┬──────────────────────────────────┘
                       ↓
                      END
```

### Component Details

**State Management**: TypedDict-based state schema that flows through all nodes  
**Error Handling**: Try-catch blocks at every node with fallback strategies  
**Logging**: INFO-level logging for progress tracking  
**API Integration**: OpenAI GPT-4o-mini with JSON mode for structured outputs  
**Statistical Analysis**: Pandas + NumPy + SciPy for robust analysis  

---

## 🚀 Setup Instructions

### Prerequisites

- **Python 3.9+** (Python 3.10 or 3.11 recommended)
- **OpenAI API Key** ([Get one here](https://platform.openai.com/api-keys))
- **Internet connection** (for OpenAI API calls)

---

### Option 1: Google Colab Setup

**Perfect for quick testing and demos**

#### Step 1: Open Google Colab

1. Go to [Google Colab](https://colab.research.google.com/)
2. Create a new notebook
3. Upload `column_explainer_agent.py` or paste the code into a cell

#### Step 2: Install Dependencies

```python
# Run this in the first cell
#!pip install -q pandas numpy scipy openpyxl langgraph langchain langchain-core langchain-openai openai python-dotenv
!pip install -r requirements.txt
#required packages
# ColumnExplainer Agent - Requirements
# Python 3.9+

# Core Data Processing
pandas==2.1.4
numpy==1.26.3
scipy==1.11.4
openpyxl==3.1.2  # For Excel file support

# LangGraph and LangChain
langgraph==0.2.45
langchain==0.3.7
langchain-core==0.3.21
langchain-openai==0.2.8

# OpenAI
#openai==1.54.4
openai==1.55.3
# Environment Management
python-dotenv==1.0.0

# Type Hints Support (for Python <3.11)
typing-extensions>=4.11
```

#### Step 3: Add OpenAI API Key

1. Click the **🔑 key icon** in the left sidebar (Secrets)
2. Click **"+ Add new secret"**
3. Enter:
   - **Name**: `OPENAI_API_KEY`
   - **Value**: `sk-your-actual-api-key-here`
4. Toggle **"Notebook access"** to ON

#### Step 4: Upload Your Data File

1. Click the **📁 folder icon** in the left sidebar
2. Click the **upload button**
3. Select your CSV/Excel/JSON file
4. Note the file path (e.g., `sample_ecommerce_data.csv`)

#### Step 5: Run the Agent

```python
# In a new cell
!python column_explainer_agent.py
# When prompted, enter: sample_ecommerce_data.csv
```

---

### Option 2: Local Setup

**Best for production use and repeated analysis**

#### Step 1: Clone or Download Files

```bash
# Download all files to a directory
mkdir column-explainer
cd column-explainer

# Place these files in the directory:
# - column_explainer_agent.py
# - requirements.txt
# - sample_ecommerce_data.csv (optional)
```

#### Step 2: Create Virtual Environment (Recommended)

```bash
# Create virtual environment
python3 -m venv venv

# Activate it
# On macOS/Linux:
source venv/bin/activate
# On Windows:
venv\Scripts\activate
```

#### Step 3: Install Dependencies

```bash
pip install -r requirements.txt
```

#### Step 4: Configure API Key

Create a `.env` file in the same directory:

```bash
# .env file
OPENAI_API_KEY=sk-your-actual-api-key-here
```

**Security Note**: Never commit `.env` files to version control!

#### Step 5: Run the Agent

```bash
python column_explainer_agent.py
```

When prompted, enter your data file path:
```
File path: ./sample_ecommerce_data.csv
```

---

## 📖 Usage Guide

### Basic Usage

1. **Prepare Your Data File**
   - Supported formats: `.csv`, `.xlsx`, `.xls`, `.json`
   - Maximum file size: 100MB
   - Ensure data has column headers

2. **Run the Agent**
   ```bash
   python column_explainer_agent.py
   ```

3. **Enter File Path**
   ```
   File path: ./your_data_file.csv
   ```

4. **Wait for Analysis**
   - The agent will display progress for each step
   - Processing time depends on file size and number of columns
   - Typical: 2-5 seconds per column for AI explanations

5. **Review Output**
   - Output file: `{filename}_column_documentation.json`
   - Open with any text editor or JSON viewer
   - Review the comprehensive documentation

### Input Requirements

**CSV Files**:
- UTF-8, Latin-1, CP1252, or ISO-8859-1 encoding
- Comma-separated values
- First row should contain column headers

**Excel Files**:
- `.xlsx` or `.xls` format
- First sheet will be analyzed
- First row should contain column headers

**JSON Files**:
- Array of objects (records format)
- Each object represents one row
- Keys become column names

### Expected Processing Time

| Dataset Size | Columns | Processing Time |
|--------------|---------|-----------------|
| Small        | 5-10    | 30-60 seconds   |
| Medium       | 10-20   | 1-2 minutes     |
| Large        | 20-50   | 3-5 minutes     |
| Very Large   | 50+     | 5-10 minutes    |

*Times include OpenAI API calls (3-5 seconds per column)*

---

## 📊 Output Format

### JSON Structure

The agent generates a comprehensive JSON file with this structure:

```json
{
  "metadata": {
    "filename": "sample_ecommerce_data.csv",
    "analyzed_date": "2024-01-15T10:30:00",
    "total_columns": 14,
    "total_rows": 200,
    "file_format": "csv"
  },
  "columns": [
    {
      "column_name": "order_id",
      "friendly_name": "Order Identifier",
      "data_type": "numeric",
      "description": "Unique identifier for each order...",
      "business_meaning": "Used to track and reference specific orders...",
      "statistics": {
        "count": 200,
        "missing_count": 0,
        "missing_percentage": 0.0,
        "unique_count": 200,
        "min": 10001,
        "max": 10200,
        "mean": 10100.5,
        "median": 10100.5,
        "std": 57.88
      },
      "data_quality": {
        "missing_percentage": 0.0,
        "unique_count": 200,
        "quality_score": 100.0
      },
      "sample_values": [10001, 10002, 10003, 10004, 10005],
      "typical_use_cases": [
        "Joining order data with other tables",
        "Tracking order history",
        "Creating order-level reports"
      ],
      "column_classification": "identifier",
      "related_columns": ["customer_id", "order_date"]
    }
  ],
  "relationships": [
    {
      "type": "foreign_key",
      "from_column": "customer_id",
      "to_column": "order_id",
      "confidence": 0.75
    },
    {
      "type": "derived_column",
      "column": "total_amount",
      "formula": "unit_price * quantity",
      "confidence": 0.95
    }
  ],
  "summary": {
    "total_columns_analyzed": 14,
    "high_quality_columns": 10,
    "columns_with_issues": 2,
    "detected_relationships": 3
  }
}
```

### Field Descriptions

**Metadata Section**:
- `filename`: Original input filename
- `analyzed_date`: ISO timestamp of analysis
- `total_columns`: Number of columns analyzed
- `total_rows`: Number of rows in dataset
- `file_format`: Input file type (csv/xlsx/json)

**Column Documentation**:
- `column_name`: Original column name from dataset
- `friendly_name`: Human-readable column name
- `data_type`: Detected type (numeric/categorical/datetime/text/boolean)
- `description`: What this column represents (2-3 sentences)
- `business_meaning`: Why this matters for business decisions
- `statistics`: Detailed statistical analysis (varies by type)
- `data_quality`: Quality metrics and score (0-100)
- `sample_values`: Representative values from the column
- `typical_use_cases`: How analysts would use this column
- `column_classification`: Category (dimension/metric/identifier/attribute/timestamp)
- `related_columns`: Columns with detected relationships

**Quality Score Interpretation**:
- **90-100**: Excellent - Complete, consistent data
- **70-89**: Good - Minor quality issues
- **50-69**: Fair - Noticeable issues, usable with caution
- **0-49**: Poor - Significant quality problems

**Relationship Types**:
- `foreign_key`: Column values reference another column
- `hierarchy`: Parent-child relationship (e.g., Country → City)
- `column_group`: Related fields (e.g., address_line1, address_line2)
- `derived_column`: Calculated from other columns

---

## 💡 Examples

### Example 1: E-Commerce Dataset

**Input**: `sample_ecommerce_data.csv` (200 rows, 14 columns)

**Execution**:
```bash
python column_explainer_agent.py
File path: ./sample_ecommerce_data.csv
```

**Output**: `sample_ecommerce_data_column_documentation.json`

**Key Insights Generated**:
- Identified `order_id` as unique identifier
- Detected `total_amount` = `unit_price` × `quantity`
- Flagged 15% missing values in `notes` column
- Classified `order_date` as timestamp dimension
- Found foreign key relationship: `customer_id` → `order_id`

### Example 2: Custom Analysis

```python
# In Python script or notebook
from column_explainer_agent import load_data, create_workflow, AgentState

# Load your data
df = load_data("my_custom_data.xlsx")

# Create initial state
state = AgentState(
    dataframe=df,
    filename="my_custom_data.xlsx",
    file_format="xlsx",
    api_key="your-api-key",
    column_profiles={},
    llm_explanations={},
    relationships=[],
    total_columns=0,
    processed_columns=0,
    current_column="",
    final_documentation={},
    output_filepath="",
    errors=[],
    warnings=[]
)

# Run workflow
workflow = create_workflow()
final_state = workflow.invoke(state)

# Access results
print(final_state['final_documentation']['summary'])
```

---

## 🔧 Troubleshooting

### Common Issues and Solutions

#### 1. API Key Not Found

**Error**: `OPENAI_API_KEY not found in environment variables`

**Solutions**:

**Google Colab**:
- Verify you added the secret with exact name: `OPENAI_API_KEY`
- Check "Notebook access" is enabled
- Restart the runtime: Runtime → Restart runtime

**Local**:
- Verify `.env` file exists in same directory
- Check exact spelling: `OPENAI_API_KEY=sk-...`
- No spaces around `=`
- Try loading manually:
  ```python
  import os
  os.environ['OPENAI_API_KEY'] = 'sk-your-key'
  ```

#### 2. File Not Found

**Error**: `File not found: sample_data.csv`

**Solutions**:
- Use absolute path: `/full/path/to/file.csv`
- Check current directory: `pwd` (Linux/Mac) or `cd` (Windows)
- In Colab: Upload file first, use exact filename
- Check file extension matches: `.csv` not `.CSV`

#### 3. Encoding Errors

**Error**: `UnicodeDecodeError` or `Could not decode CSV file`

**Solutions**:
- Agent tries multiple encodings automatically
- If still failing, manually convert file:
  ```python
  import pandas as pd
  df = pd.read_csv('file.csv', encoding='latin-1')
  df.to_csv('file_utf8.csv', encoding='utf-8', index=False)
  ```
- Try opening in Excel and "Save As" → CSV UTF-8

#### 4. Memory Errors

**Error**: `MemoryError` or system becomes slow

**Solutions**:
- File too large (>100MB limit)
- Sample your data:
  ```python
  import pandas as pd
  df = pd.read_csv('large_file.csv', nrows=10000)
  df.to_csv('sample_file.csv', index=False)
  ```
- Increase system RAM or use cloud environment
- Close other applications

#### 5. OpenAI API Errors

**Error**: `Rate limit exceeded` or `API error`

**Solutions**:
- **Rate Limit**: Wait 60 seconds, retry
- **Invalid API Key**: Check key is active at platform.openai.com
- **Insufficient Credits**: Add billing at platform.openai.com
- **Timeout**: Increase timeout in CONFIG:
  ```python
  CONFIG['timeout'] = 60  # Increase to 60 seconds
  ```

#### 6. Import Errors

**Error**: `ModuleNotFoundError: No module named 'langgraph'`

**Solutions**:
```bash
# Reinstall all dependencies
pip install --upgrade -r requirements.txt

# Or install individually
pip install langgraph==0.2.45
pip install langchain==0.3.7
pip install langchain-openai==0.2.8
```

#### 7. Excel Files Not Loading

**Error**: `Missing optional dependency 'openpyxl'`

**Solution**:
```bash
pip install openpyxl==3.1.2
```

#### 8. JSON Output Issues

**Error**: JSON file is empty or malformed

**Solutions**:
- Check for errors in console output
- Verify workflow completed all 6 steps
- Look for error messages in logs
- Try with smaller test file first

---

## ⚠️ Limitations

### Current Limitations

1. **File Size**: Maximum 100MB per file (configurable in CONFIG)
2. **File Formats**: CSV, Excel, JSON only (no databases, Parquet, Avro)
3. **API Dependency**: Requires OpenAI API access and internet connection
4. **Language**: English-language descriptions only
5. **Processing Time**: 3-5 seconds per column for AI explanations
6. **Rate Limits**: Subject to OpenAI API rate limits (default: 3 RPM for free tier)
7. **Complex Types**: Limited support for nested JSON, arrays, or custom objects
8. **Binary Data**: Cannot analyze images, documents, or binary columns

### Not Recommended For

- **Real-time systems**: Processing takes several minutes
- **Streaming data**: Designed for static files
- **Databases**: Use database introspection tools instead
- **Very large files**: >1GB files should be sampled first
- **Sensitive data**: Review OpenAI's data usage policy

### Data Privacy

⚠️ **Important**: Column metadata (names, statistics, sample values) are sent to OpenAI API for explanation generation. Do not use with:
- Personally Identifiable Information (PII)
- Protected Health Information (PHI)
- Financial account numbers
- Passwords or credentials
- Classified information

For sensitive data, modify the code to skip LLM explanations or use a local LLM.

---

## 🚀 Future Enhancements

### Planned Features

**Version 2.0 (Q1 2024)**:
- [ ] Support for PostgreSQL, MySQL, SQLite databases
- [ ] Multi-language support (Spanish, French, German)
- [ ] Custom prompt templates for industry-specific descriptions
- [ ] HTML report generation with visualizations
- [ ] Column lineage tracking across transformations

**Version 3.0 (Q2 2024)**:
- [ ] Integration with data catalog tools (Alation, Collibra)
- [ ] Automated data quality recommendations
- [ ] Change detection (compare versions of datasets)
- [ ] API endpoint for programmatic access
- [ ] Dashboard UI for interactive exploration

**Long-term Vision**:
- [ ] Support for local LLMs (Llama, Mistral) for privacy
- [ ] Active learning from user feedback
- [ ] Anomaly detection in data distributions
- [ ] Automated data governance tagging
- [ ] Integration with dbt, Airflow, Databricks

### Contributing

Contributions are welcome! To contribute:

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/amazing-feature`
3. Make your changes with tests
4. Commit: `git commit -m 'Add amazing feature'`
5. Push: `git push origin feature/amazing-feature`
6. Open a Pull Request

Please include:
- Clear description of the change
- Test coverage for new features
- Updated documentation
- Example usage

### Feedback and Support

- **Issues**: Report bugs at [GitHub Issues](#)
- **Questions**: Post in [Discussions](#)
- **Email**: support@example.com
- **Documentation**: Full docs at [docs.example.com](#)

---

## 📄 License

This project is licensed under the MIT License - see LICENSE file for details.

---

## 🙏 Acknowledgments

- **LangGraph**: For the excellent graph-based orchestration framework
- **OpenAI**: For the GPT-4o-mini model
- **Pandas Team**: For the indispensable data manipulation library
- **Data Nest**: For development and maintenance

---

## 📚 Additional Resources

- [LangGraph Documentation](https://langchain-ai.github.io/langgraph/)
- [OpenAI API Reference](https://platform.openai.com/docs/api-reference)
- [Pandas User Guide](https://pandas.pydata.org/docs/user_guide/index.html)
- [Data Documentation Best Practices](https://www.example.com/data-docs)

---

**Built with ❤️ by Data Nest**

*Making data documentation automatic, comprehensive, and accessible to everyone.*
