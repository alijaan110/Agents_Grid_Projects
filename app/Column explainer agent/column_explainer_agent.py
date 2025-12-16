"""
COLUMN EXPLAINER AGENT
======================
Production-grade LangGraph agent that analyzes datasets and generates 
human-readable documentation for each column.

SETUP INSTRUCTIONS:

GOOGLE COLAB:
1. Click the key icon (🔑) in the left sidebar
2. Add secret: name='OPENAI_API_KEY', value='sk-your-key-here'
3. Enable "Notebook access" toggle
4. Upload your CSV/Excel/JSON file
5. Run the notebook

LOCAL:
1. Create .env file in the same directory
2. Add: OPENAI_API_KEY=sk-your-key-here
3. Install requirements: pip install -r requirements.txt
4. Run: python column_explainer_agent.py

Author: Data Nest
Version: 1.0.0
"""

# ============================================================
# SECTION 1: IMPORTS AND ENVIRONMENT SETUP
# ============================================================

import os
import sys
import json
import logging
import re
import time
from datetime import datetime
from typing import TypedDict, List, Dict, Any, Optional
from pathlib import Path

# Data processing
import pandas as pd
import numpy as np
from scipy import stats

# LangGraph and LangChain
from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

# Environment detection and API key loading
try:
    from google.colab import userdata
    IS_COLAB = True
    print("✓ Running in Google Colab environment")
except ImportError:
    IS_COLAB = False
    print("✓ Running in local environment")
    from dotenv import load_dotenv
    load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# ============================================================
# SECTION 2: CONFIGURATION
# ============================================================

CONFIG = {
    # OpenAI settings
    "openai_model": "gpt-4o-mini",
    "openai_temperature": 0.3,
    "max_tokens": 1000,
    "timeout": 30,
    "max_retries": 3,
    
    # Analysis settings
    "max_sample_values": 10,
    "outlier_method": "iqr",  # iqr or zscore
    "outlier_threshold": 1.5,
    "min_quality_score": 60,
    "max_unique_for_categorical": 50,
    
    # Pattern detection
    "min_pattern_confidence": 0.7,
    "check_email_pattern": True,
    "check_phone_pattern": True,
    "check_url_pattern": True,
    
    # Output settings
    "json_indent": 2,
    "include_sample_values_in_output": True,
    "max_output_sample_values": 5,
    
    # File handling
    "max_file_size_mb": 100,
    "supported_formats": ['.csv', '.xlsx', '.xls', '.json'],
}

# LLM Prompts
SYSTEM_PROMPT = """You are an expert data analyst and technical writer specializing in data documentation. Your task is to analyze column metadata and generate clear, business-friendly explanations.

Your explanations should:
- Be accurate and based on the provided statistics
- Use plain language that non-technical stakeholders can understand
- Focus on business value and practical applications
- Be concise but comprehensive (2-3 sentences for descriptions)
- Avoid jargon unless necessary, then explain it
- Consider the context of related columns when available

You will receive statistical analysis of a column and must provide structured insights about its purpose, meaning, and business value."""

USER_PROMPT_TEMPLATE = """Analyze this column and provide a structured explanation:

COLUMN NAME: {column_name}

DATA TYPE: {data_type}

STATISTICS:
{statistics_summary}

SAMPLE VALUES:
{sample_values}

DETECTED PATTERNS:
{detected_patterns}

CONTEXT (other columns in dataset):
{other_columns}

Provide a JSON response with the following structure:
{{
    "friendly_name": "A clear, business-friendly name for this column",
    "description": "What this column represents in 2-3 sentences",
    "business_meaning": "Why this data matters for business decisions and how it's typically used",
    "data_quality_notes": "Any concerns, observations, or recommendations about data quality",
    "typical_use_cases": [
        "Use case 1: Specific example",
        "Use case 2: Specific example",
        "Use case 3: Specific example"
    ],
    "column_classification": "One of: dimension/metric/identifier/attribute/timestamp"
}}

Be specific and insightful. Base your explanation on the actual data characteristics provided."""

# ============================================================
# SECTION 3: HELPER FUNCTIONS - DATA LOADING
# ============================================================

def load_data(filepath: str) -> pd.DataFrame:
    """
    Load data from CSV, Excel, or JSON format with robust error handling
    
    Args:
        filepath: Path to the data file
        
    Returns:
        pandas DataFrame with loaded data
        
    Raises:
        FileNotFoundError: If file doesn't exist
        ValueError: If file format is unsupported or file is invalid
    """
    filepath = Path(filepath)
    
    # Check file exists
    if not filepath.exists():
        raise FileNotFoundError(f"File not found: {filepath}")
    
    # Check file size
    file_size_mb = filepath.stat().st_size / (1024 * 1024)
    if file_size_mb > CONFIG['max_file_size_mb']:
        raise ValueError(f"File too large: {file_size_mb:.1f}MB (max: {CONFIG['max_file_size_mb']}MB)")
    
    # Check file format
    file_ext = filepath.suffix.lower()
    if file_ext not in CONFIG['supported_formats']:
        raise ValueError(f"Unsupported format: {file_ext}. Supported: {CONFIG['supported_formats']}")
    
    logger.info(f"Loading file: {filepath.name} ({file_size_mb:.2f}MB)")
    
    try:
        if file_ext == '.csv':
            # Try different encodings for CSV
            encodings = ['utf-8', 'latin-1', 'cp1252', 'iso-8859-1']
            df = None
            for encoding in encodings:
                try:
                    df = pd.read_csv(filepath, encoding=encoding)
                    logger.info(f"Successfully loaded CSV with {encoding} encoding")
                    break
                except UnicodeDecodeError:
                    continue
            
            if df is None:
                raise ValueError("Could not decode CSV file with any supported encoding")
                
        elif file_ext in ['.xlsx', '.xls']:
            df = pd.read_excel(filepath)
            logger.info("Successfully loaded Excel file")
            
        elif file_ext == '.json':
            df = pd.read_json(filepath)
            logger.info("Successfully loaded JSON file")
        
        # Validate loaded data
        if df is None or df.empty:
            raise ValueError("Loaded DataFrame is empty")
        
        if len(df.columns) == 0:
            raise ValueError("No columns found in file")
        
        logger.info(f"Loaded {len(df)} rows and {len(df.columns)} columns")
        return df
        
    except pd.errors.EmptyDataError:
        raise ValueError("File is empty")
    except pd.errors.ParserError as e:
        raise ValueError(f"Error parsing file: {str(e)}")
    except Exception as e:
        raise Exception(f"Unexpected error loading file: {str(e)}")

# ============================================================
# SECTION 4: HELPER FUNCTIONS - COLUMN ANALYSIS
# ============================================================

def detect_column_type(series: pd.Series) -> str:
    """
    Determine the semantic type of a column
    
    Returns: 'numeric', 'categorical', 'datetime', 'text', 'boolean', 'mixed'
    """
    # Remove nulls for analysis
    non_null_series = series.dropna()
    
    if len(non_null_series) == 0:
        return 'empty'
    
    # Check if datetime
    if pd.api.types.is_datetime64_any_dtype(series):
        return 'datetime'
    
    # Try to convert to datetime
    if non_null_series.dtype == 'object':
        try:
            pd.to_datetime(non_null_series.head(100), errors='raise')
            return 'datetime'
        except:
            pass
    
    # Check if numeric
    if pd.api.types.is_numeric_dtype(series):
        return 'numeric'
    
    # Check if boolean-like
    unique_vals = non_null_series.unique()
    if len(unique_vals) == 2:
        bool_patterns = [
            {'true', 'false'}, {'t', 'f'}, 
            {'yes', 'no'}, {'y', 'n'},
            {1, 0}, {'1', '0'},
            {1.0, 0.0}
        ]
        unique_set = set(str(v).lower() for v in unique_vals)
        if any(unique_set == pattern or unique_set == {str(v) for v in pattern} for pattern in bool_patterns):
            return 'boolean'
    
    # Check if categorical (limited unique values)
    unique_count = len(unique_vals)
    total_count = len(non_null_series)
    
    if unique_count <= CONFIG['max_unique_for_categorical'] or unique_count / total_count < 0.05:
        return 'categorical'
    
    # Check if text (longer strings)
    if non_null_series.dtype == 'object':
        avg_length = non_null_series.astype(str).str.len().mean()
        if avg_length > 50:
            return 'text'
    
    # Default to categorical for objects
    if non_null_series.dtype == 'object':
        return 'categorical'
    
    return 'mixed'

def get_numeric_statistics(series: pd.Series) -> Dict[str, Any]:
    """Calculate comprehensive statistics for numeric columns"""
    non_null = series.dropna()
    
    if len(non_null) == 0:
        return {}
    
    stats_dict = {
        'count': int(len(series)),
        'missing_count': int(series.isna().sum()),
        'missing_percentage': float(series.isna().sum() / len(series) * 100),
        'unique_count': int(series.nunique()),
        'min': float(non_null.min()),
        'max': float(non_null.max()),
        'mean': float(non_null.mean()),
        'median': float(non_null.median()),
        'std': float(non_null.std()) if len(non_null) > 1 else 0.0,
        'q25': float(non_null.quantile(0.25)),
        'q75': float(non_null.quantile(0.75)),
    }
    
    # Calculate outliers using IQR method
    q1, q3 = stats_dict['q25'], stats_dict['q75']
    iqr = q3 - q1
    lower_bound = q1 - CONFIG['outlier_threshold'] * iqr
    upper_bound = q3 + CONFIG['outlier_threshold'] * iqr
    outliers = non_null[(non_null < lower_bound) | (non_null > upper_bound)]
    stats_dict['outlier_count'] = int(len(outliers))
    stats_dict['outlier_percentage'] = float(len(outliers) / len(non_null) * 100)
    
    return stats_dict

def get_categorical_statistics(series: pd.Series) -> Dict[str, Any]:
    """Calculate statistics for categorical columns"""
    stats_dict = {
        'count': int(len(series)),
        'missing_count': int(series.isna().sum()),
        'missing_percentage': float(series.isna().sum() / len(series) * 100),
        'unique_count': int(series.nunique()),
    }
    
    # Value counts
    value_counts = series.value_counts().head(10)
    stats_dict['top_values'] = [
        {'value': str(val), 'count': int(count), 'percentage': float(count / len(series) * 100)}
        for val, count in value_counts.items()
    ]
    
    # Check if distribution is balanced
    if len(value_counts) > 0:
        max_freq = value_counts.iloc[0]
        min_freq = value_counts.iloc[-1]
        stats_dict['distribution_balance'] = 'balanced' if max_freq / min_freq < 5 else 'skewed'
    
    return stats_dict

def get_datetime_statistics(series: pd.Series) -> Dict[str, Any]:
    """Calculate statistics for datetime columns"""
    # Try to convert to datetime if not already
    try:
        dt_series = pd.to_datetime(series, errors='coerce')
    except:
        return {}
    
    non_null = dt_series.dropna()
    
    if len(non_null) == 0:
        return {}
    
    stats_dict = {
        'count': int(len(series)),
        'missing_count': int(series.isna().sum()),
        'missing_percentage': float(series.isna().sum() / len(series) * 100),
        'min_date': str(non_null.min()),
        'max_date': str(non_null.max()),
        'date_range_days': int((non_null.max() - non_null.min()).days),
    }
    
    # Detect frequency
    if len(non_null) > 1:
        sorted_dates = non_null.sort_values()
        diffs = sorted_dates.diff().dropna()
        median_diff = diffs.median()
        
        if median_diff <= pd.Timedelta(days=1):
            stats_dict['frequency'] = 'daily'
        elif median_diff <= pd.Timedelta(days=7):
            stats_dict['frequency'] = 'weekly'
        elif median_diff <= pd.Timedelta(days=31):
            stats_dict['frequency'] = 'monthly'
        else:
            stats_dict['frequency'] = 'irregular'
    
    return stats_dict

def get_text_statistics(series: pd.Series) -> Dict[str, Any]:
    """Calculate statistics for text columns"""
    non_null = series.dropna().astype(str)
    
    if len(non_null) == 0:
        return {}
    
    lengths = non_null.str.len()
    
    stats_dict = {
        'count': int(len(series)),
        'missing_count': int(series.isna().sum()),
        'missing_percentage': float(series.isna().sum() / len(series) * 100),
        'avg_length': float(lengths.mean()),
        'min_length': int(lengths.min()),
        'max_length': int(lengths.max()),
    }
    
    # Word count statistics
    word_counts = non_null.str.split().str.len()
    stats_dict['avg_word_count'] = float(word_counts.mean())
    
    return stats_dict

# ============================================================
# SECTION 5: HELPER FUNCTIONS - PATTERN DETECTION
# ============================================================

def detect_patterns(series: pd.Series, column_name: str) -> Dict[str, Any]:
    """
    Detect various patterns in the data
    
    Returns dict with pattern types and confidence scores
    """
    patterns = {}
    non_null = series.dropna()
    
    if len(non_null) == 0:
        return patterns
    
    # Convert to string for pattern matching
    str_series = non_null.astype(str)
    
    # Check if ID pattern (all unique or mostly unique)
    if series.nunique() / len(series) > 0.95:
        patterns['is_identifier'] = True
        patterns['identifier_confidence'] = float(series.nunique() / len(series))
    
    # Check for email pattern
    if CONFIG['check_email_pattern']:
        email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        email_matches = str_series.str.match(email_pattern).sum()
        if email_matches / len(str_series) > CONFIG['min_pattern_confidence']:
            patterns['contains_emails'] = True
            patterns['email_confidence'] = float(email_matches / len(str_series))
    
    # Check for phone pattern
    if CONFIG['check_phone_pattern']:
        phone_pattern = r'[\d\-\(\)\+\s]{10,}'
        phone_matches = str_series.str.contains(phone_pattern, regex=True, na=False).sum()
        if phone_matches / len(str_series) > CONFIG['min_pattern_confidence']:
            patterns['contains_phones'] = True
            patterns['phone_confidence'] = float(phone_matches / len(str_series))
    
    # Check for URL pattern
    if CONFIG['check_url_pattern']:
        url_pattern = r'https?://[^\s]+'
        url_matches = str_series.str.contains(url_pattern, regex=True, na=False).sum()
        if url_matches / len(str_series) > CONFIG['min_pattern_confidence']:
            patterns['contains_urls'] = True
            patterns['url_confidence'] = float(url_matches / len(str_series))
    
    # Check if it's a code (alphanumeric with specific patterns)
    code_pattern = r'^[A-Z]{2,5}[-_]?[0-9A-Z]+$'
    code_matches = str_series.str.match(code_pattern).sum()
    if code_matches / len(str_series) > CONFIG['min_pattern_confidence']:
        patterns['is_code'] = True
        patterns['code_confidence'] = float(code_matches / len(str_series))
    
    # Check column name for common patterns
    name_lower = column_name.lower()
    if any(x in name_lower for x in ['id', '_id', 'key', '_key']):
        patterns['name_suggests_id'] = True
    if any(x in name_lower for x in ['email', 'mail']):
        patterns['name_suggests_email'] = True
    if any(x in name_lower for x in ['phone', 'tel', 'mobile']):
        patterns['name_suggests_phone'] = True
    if any(x in name_lower for x in ['date', 'time', 'timestamp']):
        patterns['name_suggests_datetime'] = True
    
    return patterns

def get_sample_values(series: pd.Series, n: int = 10) -> List[Any]:
    """
    Get representative sample values from a series
    
    Handles nulls, duplicates, and large text appropriately
    """
    non_null = series.dropna()
    
    if len(non_null) == 0:
        return []
    
    # Get diverse samples (mix of common and rare values)
    samples = []
    
    # Add most common value
    if len(non_null) > 0:
        most_common = non_null.value_counts().index[0]
        samples.append(most_common)
    
    # Add random samples
    sample_size = min(n - 1, len(non_null))
    if sample_size > 0:
        random_samples = non_null.sample(n=sample_size, random_state=42).tolist()
        samples.extend(random_samples)
    
    # Convert to appropriate format
    result = []
    for val in samples[:n]:
        if isinstance(val, (np.integer, np.floating)):
            result.append(float(val))
        elif isinstance(val, pd.Timestamp):
            result.append(str(val))
        elif isinstance(val, str) and len(val) > 100:
            result.append(val[:100] + '...')
        else:
            result.append(str(val))
    
    return result

def calculate_quality_score(column_profile: Dict[str, Any]) -> float:
    """
    Calculate a quality score (0-100) for a column based on various factors
    """
    score = 100.0
    
    stats = column_profile.get('statistics', {})
    
    # Deduct for missing values
    missing_pct = stats.get('missing_percentage', 0)
    score -= min(missing_pct * 0.5, 30)  # Max 30 point deduction
    
    # Deduct for outliers (if numeric)
    if 'outlier_percentage' in stats:
        outlier_pct = stats['outlier_percentage']
        score -= min(outlier_pct * 0.3, 15)  # Max 15 point deduction
    
    # Bonus for uniqueness in identifiers
    patterns = column_profile.get('patterns', {})
    if patterns.get('is_identifier') and stats.get('unique_count', 0) == stats.get('count', 1):
        score += 10
    
    # Deduct if completely empty
    if stats.get('count', 0) == stats.get('missing_count', 0):
        score = 0
    
    return max(0.0, min(100.0, score))

# ============================================================
# SECTION 6: HELPER FUNCTIONS - LLM INTERACTION
# ============================================================

def format_statistics(stats: Dict[str, Any], col_type: str) -> str:
    """Format statistics dictionary into a readable string for the LLM prompt"""
    lines = []
    
    lines.append(f"- Total values: {stats.get('count', 0)}")
    lines.append(f"- Missing values: {stats.get('missing_count', 0)} ({stats.get('missing_percentage', 0):.1f}%)")
    lines.append(f"- Unique values: {stats.get('unique_count', 0)}")
    
    if col_type == 'numeric':
        lines.append(f"- Range: {stats.get('min', 0):.2f} to {stats.get('max', 0):.2f}")
        lines.append(f"- Mean: {stats.get('mean', 0):.2f}")
        lines.append(f"- Median: {stats.get('median', 0):.2f}")
        lines.append(f"- Std Dev: {stats.get('std', 0):.2f}")
        if stats.get('outlier_count', 0) > 0:
            lines.append(f"- Outliers detected: {stats.get('outlier_count', 0)} ({stats.get('outlier_percentage', 0):.1f}%)")
    
    elif col_type == 'categorical':
        lines.append(f"- Distribution: {stats.get('distribution_balance', 'unknown')}")
        if 'top_values' in stats and stats['top_values']:
            lines.append("- Top values:")
            for item in stats['top_values'][:5]:
                lines.append(f"  • {item['value']}: {item['count']} ({item['percentage']:.1f}%)")
    
    elif col_type == 'datetime':
        lines.append(f"- Date range: {stats.get('min_date', 'N/A')} to {stats.get('max_date', 'N/A')}")
        lines.append(f"- Span: {stats.get('date_range_days', 0)} days")
        lines.append(f"- Frequency: {stats.get('frequency', 'unknown')}")
    
    elif col_type == 'text':
        lines.append(f"- Average length: {stats.get('avg_length', 0):.0f} characters")
        lines.append(f"- Length range: {stats.get('min_length', 0)} to {stats.get('max_length', 0)} characters")
        lines.append(f"- Average words: {stats.get('avg_word_count', 0):.1f}")
    
    return '\n'.join(lines)

def get_llm_explanation(
    column_name: str,
    column_profile: Dict[str, Any],
    all_column_names: List[str],
    api_key: str
) -> Dict[str, Any]:
    """
    Call OpenAI API to generate human-readable explanation for a column
    
    Returns dict with explanation components or None if failed
    """
    try:
        # Initialize LLM
        llm = ChatOpenAI(
            model=CONFIG['openai_model'],
            temperature=CONFIG['openai_temperature'],
            max_tokens=CONFIG['max_tokens'],
            timeout=CONFIG['timeout'],
            api_key=api_key,
            model_kwargs={"response_format": {"type": "json_object"}}
        )
        
        # Format the prompt
        col_type = column_profile['column_type']
        stats = column_profile['statistics']
        patterns = column_profile['patterns']
        samples = column_profile['sample_values']
        
        stats_summary = format_statistics(stats, col_type)
        sample_values_str = ', '.join([str(s) for s in samples[:5]])
        patterns_str = ', '.join([f"{k}: {v}" for k, v in patterns.items()])
        other_columns_str = ', '.join([c for c in all_column_names if c != column_name])
        
        user_prompt = USER_PROMPT_TEMPLATE.format(
            column_name=column_name,
            data_type=col_type,
            statistics_summary=stats_summary,
            sample_values=sample_values_str,
            detected_patterns=patterns_str if patterns_str else "None detected",
            other_columns=other_columns_str
        )
        
        # Create messages
        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=user_prompt)
        ]
        
        # Call LLM with retry logic
        for attempt in range(CONFIG['max_retries']):
            try:
                response = llm.invoke(messages)
                result = json.loads(response.content)
                
                # Validate response structure
                required_fields = ['friendly_name', 'description', 'business_meaning', 
                                   'data_quality_notes', 'typical_use_cases', 'column_classification']
                
                if all(field in result for field in required_fields):
                    return result
                else:
                    logger.warning(f"LLM response missing required fields, attempt {attempt + 1}")
                    
            except json.JSONDecodeError as e:
                logger.warning(f"Failed to parse LLM response as JSON, attempt {attempt + 1}: {e}")
            except Exception as e:
                logger.warning(f"LLM call failed, attempt {attempt + 1}: {e}")
            
            if attempt < CONFIG['max_retries'] - 1:
                time.sleep(2 ** attempt)  # Exponential backoff
        
        # Return fallback if all retries failed
        logger.error(f"Failed to get LLM explanation for {column_name} after {CONFIG['max_retries']} attempts")
        return None
        
    except Exception as e:
        logger.error(f"Unexpected error in LLM explanation: {e}")
        return None

# ============================================================
# SECTION 7: HELPER FUNCTIONS - RELATIONSHIP DETECTION
# ============================================================

def find_foreign_keys(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """
    Detect potential foreign key relationships between columns
    """
    relationships = []
    columns = df.columns.tolist()
    
    for i, col1 in enumerate(columns):
        for col2 in columns[i+1:]:
            # Skip if same column
            if col1 == col2:
                continue
            
            # Check if col1 values are subset of col2
            try:
                col1_vals = set(df[col1].dropna().unique())
                col2_vals = set(df[col2].dropna().unique())
                
                if len(col1_vals) > 0 and len(col2_vals) > 0:
                    # Check if col1 is subset of col2
                    if col1_vals.issubset(col2_vals) and len(col1_vals) < len(col2_vals):
                        relationships.append({
                            'type': 'foreign_key',
                            'from_column': col1,
                            'to_column': col2,
                            'confidence': len(col1_vals) / len(col2_vals)
                        })
                    # Check if col2 is subset of col1
                    elif col2_vals.issubset(col1_vals) and len(col2_vals) < len(col1_vals):
                        relationships.append({
                            'type': 'foreign_key',
                            'from_column': col2,
                            'to_column': col1,
                            'confidence': len(col2_vals) / len(col1_vals)
                        })
            except:
                continue
    
    return relationships

def detect_hierarchy(df: pd.DataFrame, col1: str, col2: str) -> bool:
    """
    Check if col1 determines col2 (hierarchical relationship)
    Example: country determines region, category determines subcategory
    """
    try:
        # Group by col1 and check if each group has unique col2 values
        grouped = df.groupby(col1)[col2].nunique()
        
        # If each col1 value maps to exactly one col2 value, it's hierarchical
        return (grouped == 1).all()
    except:
        return False

def find_column_groups(columns: List[str]) -> List[Dict[str, Any]]:
    """
    Detect groups of related columns based on naming patterns
    """
    groups = []
    
    # Common prefixes/suffixes that indicate related fields
    patterns = ['address', 'customer', 'product', 'order', 'shipping', 'billing', 'contact']
    
    for pattern in patterns:
        matching_cols = [col for col in columns if pattern.lower() in col.lower()]
        if len(matching_cols) > 1:
            groups.append({
                'type': 'column_group',
                'pattern': pattern,
                'columns': matching_cols
            })
    
    return groups

def detect_derived_columns(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """
    Detect columns that might be calculated from other columns
    Example: total = price * quantity
    """
    derived = []
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    
    for col in numeric_cols:
        # Check for potential multiplication relationships
        for col1 in numeric_cols:
            for col2 in numeric_cols:
                if col != col1 and col != col2 and col1 != col2:
                    try:
                        # Check if col ≈ col1 * col2
                        calculated = df[col1] * df[col2]
                        diff = abs(df[col] - calculated)
                        
                        # If close match (within 1% tolerance)
                        if (diff / (df[col].abs() + 1e-10)).mean() < 0.01:
                            derived.append({
                                'type': 'derived_column',
                                'column': col,
                                'formula': f"{col1} * {col2}",
                                'confidence': 0.95
                            })
                            break
                    except:
                        continue
    
    return derived

# ============================================================
# SECTION 8: LANGGRAPH STATE DEFINITION
# ============================================================

class AgentState(TypedDict):
    """State schema for the LangGraph workflow"""
    # Input data
    dataframe: pd.DataFrame
    filename: str
    file_format: str
    api_key: str
    
    # Analysis results
    column_profiles: Dict[str, Dict[str, Any]]
    llm_explanations: Dict[str, Dict[str, Any]]
    relationships: List[Dict[str, Any]]
    
    # Processing metadata
    total_columns: int
    processed_columns: int
    current_column: str
    
    # Output
    final_documentation: Dict[str, Any]
    output_filepath: str
    
    # Error tracking
    errors: List[str]
    warnings: List[str]

# ============================================================
# SECTION 9: LANGGRAPH NODE FUNCTIONS
# ============================================================

def data_loader_node(state: AgentState) -> AgentState:
    """
    Node 1: Load and validate input data
    """
    logger.info("\n[1/6] Loading data...")
    
    try:
        # Data should already be loaded, this validates it
        df = state['dataframe']
        
        # Validation
        assert not df.empty, "DataFrame is empty"
        assert len(df.columns) > 0, "No columns found"
        assert len(df) > 0, "No rows found"
        
        logger.info(f"✓ Validated {len(df)} rows and {len(df.columns)} columns")
        
        # Update state
        state['total_columns'] = len(df.columns)
        state['processed_columns'] = 0
        
        return state
        
    except Exception as e:
        error_msg = f"Error in data loader: {str(e)}"
        logger.error(error_msg)
        state['errors'].append(error_msg)
        raise

def column_profiler_node(state: AgentState) -> AgentState:
    """
    Node 2: Analyze each column statistically
    """
    logger.info("\n[2/6] Profiling columns...")
    
    df = state['dataframe']
    column_profiles = {}
    
    for i, col_name in enumerate(df.columns, 1):
        try:
            logger.info(f"  Analyzing column {i}/{len(df.columns)}: {col_name}")
            
            series = df[col_name]
            col_type = detect_column_type(series)
            
            # Get appropriate statistics based on type
            if col_type == 'numeric':
                stats = get_numeric_statistics(series)
            elif col_type == 'categorical' or col_type == 'boolean':
                stats = get_categorical_statistics(series)
            elif col_type == 'datetime':
                stats = get_datetime_statistics(series)
            elif col_type == 'text':
                stats = get_text_statistics(series)
            else:
                stats = {
                    'count': int(len(series)),
                    'missing_count': int(series.isna().sum()),
                    'missing_percentage': float(series.isna().sum() / len(series) * 100),
                }
            
            # Detect patterns
            patterns = detect_patterns(series, col_name)
            
            # Get sample values
            samples = get_sample_values(series, CONFIG['max_sample_values'])
            
            # Create profile
            profile = {
                'column_name': col_name,
                'column_type': col_type,
                'statistics': stats,
                'patterns': patterns,
                'sample_values': samples,
            }
            
            # Calculate quality score
            profile['quality_score'] = calculate_quality_score(profile)
            
            column_profiles[col_name] = profile
            state['processed_columns'] = i
            
        except Exception as e:
            warning_msg = f"Warning: Could not fully profile column {col_name}: {str(e)}"
            logger.warning(warning_msg)
            state['warnings'].append(warning_msg)
            
            # Add minimal profile
            column_profiles[col_name] = {
                'column_name': col_name,
                'column_type': 'unknown',
                'statistics': {},
                'patterns': {},
                'sample_values': [],
                'quality_score': 0.0
            }
    
    state['column_profiles'] = column_profiles
    logger.info(f"✓ Profiled {len(column_profiles)} columns")
    
    return state

def llm_explainer_node(state: AgentState) -> AgentState:
    """
    Node 3: Generate AI-powered explanations for each column
    """
    logger.info("\n[3/6] Generating AI explanations...")
    logger.info("  This may take a moment...")
    
    column_profiles = state['column_profiles']
    all_column_names = list(column_profiles.keys())
    llm_explanations = {}
    
    for i, (col_name, profile) in enumerate(column_profiles.items(), 1):
        try:
            logger.info(f"  Generating explanation {i}/{len(column_profiles)}: {col_name}")
            
            explanation = get_llm_explanation(
                col_name,
                profile,
                all_column_names,
                state['api_key']
            )
            
            if explanation:
                llm_explanations[col_name] = explanation
            else:
                # Fallback explanation
                logger.warning(f"  Using fallback explanation for {col_name}")
                llm_explanations[col_name] = {
                    'friendly_name': col_name.replace('_', ' ').title(),
                    'description': f"A {profile['column_type']} column containing data values.",
                    'business_meaning': "This column contains operational data that may be used for analysis.",
                    'data_quality_notes': f"Quality score: {profile['quality_score']:.0f}/100",
                    'typical_use_cases': ["Data analysis", "Reporting", "Filtering"],
                    'column_classification': 'attribute'
                }
            
        except Exception as e:
            warning_msg = f"Warning: Could not generate explanation for {col_name}: {str(e)}"
            logger.warning(warning_msg)
            state['warnings'].append(warning_msg)
            
            # Add fallback
            llm_explanations[col_name] = {
                'friendly_name': col_name,
                'description': "Unable to generate description",
                'business_meaning': "Unknown",
                'data_quality_notes': "Analysis incomplete",
                'typical_use_cases': [],
                'column_classification': 'unknown'
            }
    
    state['llm_explanations'] = llm_explanations
    logger.info(f"✓ Generated {len(llm_explanations)} explanations")
    
    return state

def relationship_detector_node(state: AgentState) -> AgentState:
    """
    Node 4: Detect relationships between columns
    """
    logger.info("\n[4/6] Detecting relationships...")
    
    df = state['dataframe']
    relationships = []
    
    try:
        # Find foreign keys
        fk_relationships = find_foreign_keys(df)
        relationships.extend(fk_relationships)
        
        # Find column groups
        column_groups = find_column_groups(df.columns.tolist())
        relationships.extend(column_groups)
        
        # Find derived columns
        derived = detect_derived_columns(df)
        relationships.extend(derived)
        
        # Detect hierarchies (sample a few column pairs)
        columns = df.columns.tolist()
        for i in range(min(5, len(columns))):
            for j in range(i+1, min(i+6, len(columns))):
                if detect_hierarchy(df, columns[i], columns[j]):
                    relationships.append({
                        'type': 'hierarchy',
                        'parent_column': columns[i],
                        'child_column': columns[j]
                    })
        
        logger.info(f"✓ Found {len(relationships)} relationships")
        
    except Exception as e:
        warning_msg = f"Warning: Error detecting relationships: {str(e)}"
        logger.warning(warning_msg)
        state['warnings'].append(warning_msg)
    
    state['relationships'] = relationships
    return state

def documentation_builder_node(state: AgentState) -> AgentState:
    """
    Node 5: Build comprehensive JSON documentation
    """
    logger.info("\n[5/6] Building documentation...")
    
    df = state['dataframe']
    column_profiles = state['column_profiles']
    llm_explanations = state['llm_explanations']
    relationships = state['relationships']
    
    # Build metadata
    metadata = {
        'filename': state['filename'],
        'analyzed_date': datetime.now().isoformat(),
        'total_columns': len(df.columns),
        'total_rows': len(df),
        'file_format': state['file_format']
    }
    
    # Build column documentation
    columns_doc = []
    high_quality_count = 0
    issues_count = 0
    
    for col_name in df.columns:
        profile = column_profiles.get(col_name, {})
        explanation = llm_explanations.get(col_name, {})
        
        # Find related columns
        related_columns = []
        for rel in relationships:
            if rel.get('type') == 'column_group' and col_name in rel.get('columns', []):
                related_columns.extend([c for c in rel['columns'] if c != col_name])
            elif rel.get('from_column') == col_name:
                related_columns.append(rel.get('to_column'))
            elif rel.get('to_column') == col_name:
                related_columns.append(rel.get('from_column'))
        
        quality_score = profile.get('quality_score', 0)
        if quality_score >= 80:
            high_quality_count += 1
        elif quality_score < CONFIG['min_quality_score']:
            issues_count += 1
        
        # Combine into column documentation
        col_doc = {
            'column_name': col_name,
            'friendly_name': explanation.get('friendly_name', col_name),
            'data_type': profile.get('column_type', 'unknown'),
            'description': explanation.get('description', ''),
            'business_meaning': explanation.get('business_meaning', ''),
            'statistics': profile.get('statistics', {}),
            'data_quality': {
                'missing_percentage': profile.get('statistics', {}).get('missing_percentage', 0),
                'unique_count': profile.get('statistics', {}).get('unique_count', 0),
                'quality_score': quality_score
            },
            'sample_values': profile.get('sample_values', [])[:CONFIG['max_output_sample_values']] if CONFIG['include_sample_values_in_output'] else [],
            'typical_use_cases': explanation.get('typical_use_cases', []),
            'column_classification': explanation.get('column_classification', 'unknown'),
            'related_columns': list(set(related_columns))
        }
        
        columns_doc.append(col_doc)
    
    # Build summary
    summary = {
        'total_columns_analyzed': len(columns_doc),
        'high_quality_columns': high_quality_count,
        'columns_with_issues': issues_count,
        'detected_relationships': len(relationships)
    }
    
    # Combine everything
    final_doc = {
        'metadata': metadata,
        'columns': columns_doc,
        'relationships': relationships,
        'summary': summary
    }
    
    state['final_documentation'] = final_doc
    logger.info("✓ Documentation built successfully")
    
    return state

def output_exporter_node(state: AgentState) -> AgentState:
    """
    Node 6: Export documentation to JSON file
    """
    logger.info("\n[6/6] Exporting results...")
    
    try:
        # Create output filename
        base_name = Path(state['filename']).stem
        output_filename = f"{base_name}_column_documentation.json"
        output_path = Path(output_filename)
        
        # Save JSON
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(
                state['final_documentation'],
                f,
                indent=CONFIG['json_indent'],
                ensure_ascii=False
            )
        
        state['output_filepath'] = str(output_path)
        logger.info(f"✓ Saved to: {output_path}")
        
    except Exception as e:
        error_msg = f"Error exporting documentation: {str(e)}"
        logger.error(error_msg)
        state['errors'].append(error_msg)
        raise
    
    return state

# ============================================================
# SECTION 10: LANGGRAPH GRAPH DEFINITION
# ============================================================

def create_workflow() -> StateGraph:
    """
    Create and compile the LangGraph workflow
    """
    # Initialize graph
    workflow = StateGraph(AgentState)
    
    # Add nodes
    workflow.add_node("load_data", data_loader_node)
    workflow.add_node("profile_columns", column_profiler_node)
    workflow.add_node("explain_columns", llm_explainer_node)
    workflow.add_node("detect_relationships", relationship_detector_node)
    workflow.add_node("build_documentation", documentation_builder_node)
    workflow.add_node("export_output", output_exporter_node)
    
    # Define edges (workflow flow)
    workflow.set_entry_point("load_data")
    workflow.add_edge("load_data", "profile_columns")
    workflow.add_edge("profile_columns", "explain_columns")
    workflow.add_edge("explain_columns", "detect_relationships")
    workflow.add_edge("detect_relationships", "build_documentation")
    workflow.add_edge("build_documentation", "export_output")
    workflow.add_edge("export_output", END)
    
    # Compile graph
    app = workflow.compile()
    
    return app

# ============================================================
# SECTION 11: MAIN EXECUTION
# ============================================================

def main():
    """
    Main execution function
    """
    print("\n" + "=" * 60)
    print("COLUMN EXPLAINER AGENT")
    print("Production-Grade Data Documentation with LangGraph")
    print("=" * 60)
    print()
    
    # Step 1: Load API key
    try:
        if IS_COLAB:
            api_key = userdata.get('OPENAI_API_KEY')
            if not api_key:
                raise ValueError("OPENAI_API_KEY not found in Colab secrets")
        else:
            api_key = os.getenv('OPENAI_API_KEY')
            if not api_key:
                raise ValueError("OPENAI_API_KEY not found in environment variables")
        
        logger.info("✓ API key loaded successfully")
        
    except Exception as e:
        logger.error(f"Error loading API key: {e}")
        print("\n⚠️  SETUP REQUIRED:")
        if IS_COLAB:
            print("1. Click the key icon (🔑) in the left sidebar")
            print("2. Add secret: name='OPENAI_API_KEY', value='sk-your-key-here'")
            print("3. Enable 'Notebook access' toggle")
        else:
            print("1. Create a .env file in this directory")
            print("2. Add: OPENAI_API_KEY=sk-your-key-here")
        return
    
    # Step 2: Get input file
    print("\n📁 Input File:")
    if IS_COLAB:
        print("Please enter the path to your data file")
        print("(e.g., 'sample_ecommerce_data.csv' or '/content/your_file.xlsx')")
    else:
        print("Please enter the path to your data file")
        print("(e.g., './sample_ecommerce_data.csv' or absolute path)")
    
    filepath = input("\nFile path: ").strip()
    
    if not filepath:
        logger.error("No file path provided")
        return
    
    # Step 3: Load data
    try:
        df = load_data(filepath)
        filename = Path(filepath).name
        file_format = Path(filepath).suffix[1:]  # Remove the dot
        
    except Exception as e:
        logger.error(f"Failed to load data: {e}")
        return
    
    # Step 4: Initialize state
    initial_state = AgentState(
        dataframe=df,
        filename=filename,
        file_format=file_format,
        api_key=api_key,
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
    
    # Step 5: Create and run workflow
    try:
        logger.info("\n🚀 Starting analysis workflow...")
        
        workflow = create_workflow()
        final_state = workflow.invoke(initial_state)
        
        # Step 6: Display results
        print("\n" + "=" * 60)
        print("✅ ANALYSIS COMPLETE")
        print("=" * 60)
        
        summary = final_state['final_documentation']['summary']
        
        print("\n📊 SUMMARY:")
        print(f"   Total columns analyzed: {summary['total_columns_analyzed']}")
        print(f"   High quality columns (≥80): {summary['high_quality_columns']}")
        print(f"   Columns with issues (<60): {summary['columns_with_issues']}")
        print(f"   Relationships detected: {summary['detected_relationships']}")
        
        if final_state['warnings']:
            print(f"\n⚠️  Warnings: {len(final_state['warnings'])}")
            for warning in final_state['warnings'][:3]:
                print(f"   - {warning}")
        
        print(f"\n📄 Output saved to: {final_state['output_filepath']}")
        print("\nYou can now open the JSON file to view the complete documentation.")
        
    except Exception as e:
        logger.error(f"Error during workflow execution: {e}")
        print("\n❌ Analysis failed. Check the logs above for details.")
        return
    
    print("\n" + "=" * 60)

# ============================================================
# SECTION 12: ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()
