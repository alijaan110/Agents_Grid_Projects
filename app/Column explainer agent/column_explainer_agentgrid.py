"""
ColumnExplainer Agent - AgentGrid Format
=========================================
Automatically analyzes datasets and generates comprehensive documentation
for each column using AI-powered insights.

Author: Data Nest
Version: 1.0.0 (AgentGrid Compatible)
UUID: a1b2c3d4-e5f6-7890-abcd-ef1234567890
"""

from typing import Dict, Any, List
import json
import logging
from datetime import datetime
from pathlib import Path
import time
import base64

# Core libraries
import pandas as pd
import numpy as np

# LangChain for OpenAI
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

# AgentGrid imports (will be mocked in testing)
try:
    from app.agents.base import BaseAgent, AgentInput, AgentOutput
    from app.agents.registry import register_agent
    AGENTGRID_MODE = True
except ImportError:
    AGENTGRID_MODE = False

# Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Agent UUID
COLUMN_EXPLAINER_AGENT_ID = "a1b2c3d4-e5f6-7890-abcd-ef1234567890"

# Configuration
CONFIG = {
    "openai_model": "gpt-4o-mini",
    "openai_temperature": 0.3,
    "max_tokens": 1000,
    "timeout": 30,
    "max_retries": 3,
    "max_sample_values": 5,
    "outlier_threshold": 1.5,
    "max_unique_for_categorical": 50,
}

# Prompts
SYSTEM_PROMPT = """You are a data analyst. Analyze column metadata and generate clear, business-friendly explanations."""

USER_PROMPT_TEMPLATE = """Analyze this column:

COLUMN: {column_name}
TYPE: {data_type}
STATS: {statistics_summary}
SAMPLES: {sample_values}

Respond in JSON:
{{
    "friendly_name": "Business name",
    "description": "What this represents",
    "business_meaning": "Why it matters",
    "data_quality_notes": "Quality observations",
    "typical_use_cases": ["Use 1", "Use 2"],
    "column_classification": "dimension/metric/identifier/attribute"
}}"""

# ============================================================
# HELPER FUNCTIONS
# ============================================================

def load_data_from_base64(file_content: str, filename: str) -> pd.DataFrame:
    """Load data from base64"""
    file_bytes = base64.b64decode(file_content)
    file_ext = Path(filename).suffix.lower()
    
    if file_ext == '.csv':
        from io import StringIO
        for encoding in ['utf-8', 'latin-1', 'cp1252']:
            try:
                text = file_bytes.decode(encoding)
                return pd.read_csv(StringIO(text))
            except:
                continue
        raise ValueError("Could not decode CSV")
        
    elif file_ext in ['.xlsx', '.xls']:
        from io import BytesIO
        return pd.read_excel(BytesIO(file_bytes))
        
    elif file_ext == '.json':
        from io import StringIO
        text = file_bytes.decode('utf-8')
        return pd.read_json(StringIO(text))
    
    raise ValueError(f"Unsupported file type: {file_ext}")

def detect_column_type(series: pd.Series) -> str:
    """Detect column type"""
    non_null = series.dropna()
    if len(non_null) == 0:
        return 'empty'
    
    if pd.api.types.is_datetime64_any_dtype(series):
        return 'datetime'
    if pd.api.types.is_numeric_dtype(series):
        return 'numeric'
    
    unique_count = len(non_null.unique())
    if unique_count <= CONFIG['max_unique_for_categorical']:
        return 'categorical'
    
    if non_null.dtype == 'object':
        avg_len = non_null.astype(str).str.len().mean()
        return 'text' if avg_len > 50 else 'categorical'
    
    return 'mixed'

def get_numeric_statistics(series: pd.Series) -> Dict[str, Any]:
    """Get numeric stats"""
    non_null = series.dropna()
    if len(non_null) == 0:
        return {}
    
    q1, q3 = non_null.quantile([0.25, 0.75])
    iqr = q3 - q1
    outliers = non_null[(non_null < q1 - 1.5*iqr) | (non_null > q3 + 1.5*iqr)]
    
    return {
        'count': int(len(series)),
        'missing_count': int(series.isna().sum()),
        'missing_percentage': float(series.isna().sum() / len(series) * 100),
        'unique_count': int(series.nunique()),
        'min': float(non_null.min()),
        'max': float(non_null.max()),
        'mean': float(non_null.mean()),
        'median': float(non_null.median()),
        'std': float(non_null.std()) if len(non_null) > 1 else 0.0,
        'outlier_count': int(len(outliers)),
        'outlier_percentage': float(len(outliers) / len(non_null) * 100),
    }

def get_categorical_statistics(series: pd.Series) -> Dict[str, Any]:
    """Get categorical stats"""
    value_counts = series.value_counts().head(5)
    return {
        'count': int(len(series)),
        'missing_count': int(series.isna().sum()),
        'missing_percentage': float(series.isna().sum() / len(series) * 100),
        'unique_count': int(series.nunique()),
        'top_values': [{'value': str(v), 'count': int(c)} for v, c in value_counts.items()]
    }

def detect_patterns(series: pd.Series, column_name: str) -> Dict[str, Any]:
    """Detect patterns"""
    patterns = {}
    if series.nunique() / len(series) > 0.95:
        patterns['is_identifier'] = True
    
    name_lower = column_name.lower()
    if any(x in name_lower for x in ['id', 'key']):
        patterns['name_suggests_id'] = True
    if any(x in name_lower for x in ['email', 'mail']):
        patterns['name_suggests_email'] = True
    
    return patterns

def get_sample_values(series: pd.Series, n: int = 5) -> List[str]:
    """Get sample values"""
    non_null = series.dropna()
    if len(non_null) == 0:
        return []
    
    sample_size = min(n, len(non_null))
    samples = non_null.sample(n=sample_size, random_state=42).tolist()
    
    return [str(v)[:100] for v in samples]

def calculate_quality_score(profile: Dict[str, Any]) -> float:
    """Calculate quality score 0-100"""
    score = 100.0
    stats = profile.get('statistics', {})
    
    missing_pct = stats.get('missing_percentage', 0)
    score -= min(missing_pct * 0.5, 30)
    
    outlier_pct = stats.get('outlier_percentage', 0)
    score -= min(outlier_pct * 0.3, 15)
    
    return max(0.0, min(100.0, score))

def format_statistics(stats: Dict[str, Any], col_type: str) -> str:
    """Format stats for LLM"""
    lines = [
        f"Total: {stats.get('count', 0)}",
        f"Missing: {stats.get('missing_percentage', 0):.1f}%",
        f"Unique: {stats.get('unique_count', 0)}"
    ]
    
    if col_type == 'numeric':
        lines.append(f"Range: {stats.get('min', 0):.2f}-{stats.get('max', 0):.2f}")
        lines.append(f"Mean: {stats.get('mean', 0):.2f}")
    
    return ', '.join(lines)

def get_llm_explanation(col_name: str, profile: Dict[str, Any], 
                       all_cols: List[str], api_key: str) -> Dict[str, Any]:
    """Get AI explanation"""
    try:
        llm = ChatOpenAI(
            model=CONFIG['openai_model'],
            temperature=CONFIG['openai_temperature'],
            max_tokens=CONFIG['max_tokens'],
            api_key=api_key,
            model_kwargs={"response_format": {"type": "json_object"}}
        )
        
        prompt = USER_PROMPT_TEMPLATE.format(
            column_name=col_name,
            data_type=profile['column_type'],
            statistics_summary=format_statistics(profile['statistics'], profile['column_type']),
            sample_values=', '.join(profile['sample_values'][:3])
        )
        
        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=prompt)
        ]
        
        for attempt in range(CONFIG['max_retries']):
            try:
                response = llm.invoke(messages)
                result = json.loads(response.content)
                if 'friendly_name' in result and 'description' in result:
                    return result
            except Exception as e:
                if attempt < CONFIG['max_retries'] - 1:
                    time.sleep(2 ** attempt)
        
        return None
        
    except Exception as e:
        logger.error(f"LLM error for {col_name}: {e}")
        return None

# ============================================================
# AGENT CLASS
# ============================================================

if AGENTGRID_MODE:
    @register_agent(COLUMN_EXPLAINER_AGENT_ID)
    class ColumnExplainerAgent(BaseAgent):
        """AgentGrid-compatible ColumnExplainer Agent"""
        
        @property
        def name(self) -> str:
            return "Column Explainer"
        
        @property
        def description(self) -> str:
            return ("Analyzes datasets (CSV/Excel/JSON) and generates comprehensive "
                   "column documentation with AI-powered insights, statistics, and quality scores.")
        
        @property
        def inputs(self) -> List[AgentInput]:
            return [
                AgentInput(
                    name="file_content",
                    type="string",
                    description="Base64 encoded file content"
                ),
                AgentInput(
                    name="filename",
                    type="string",
                    description="Filename with extension (e.g., 'data.csv')"
                ),
                AgentInput(
                    name="openai_api_key",
                    type="string",
                    description="OpenAI API key"
                )
            ]
        
        @property
        def outputs(self) -> List[AgentOutput]:
            return [
                AgentOutput(
                    name="documentation",
                    type="object",
                    description="Complete column documentation"
                ),
                AgentOutput(
                    name="summary",
                    type="object",
                    description="Analysis summary"
                ),
                AgentOutput(
                    name="status",
                    type="string",
                    description="Status: success/failed"
                )
            ]
        
        def run(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
            """Execute agent"""
            try:
                # Validate
                if not inputs.get("file_content"):
                    raise ValueError("file_content required")
                if not inputs.get("filename"):
                    raise ValueError("filename required")
                if not inputs.get("openai_api_key"):
                    raise ValueError("openai_api_key required")
                
                logger.info(f"Analyzing: {inputs['filename']}")
                
                # Load data
                df = load_data_from_base64(inputs["file_content"], inputs["filename"])
                logger.info(f"Loaded {len(df)} rows, {len(df.columns)} columns")
                
                # Profile columns
                column_profiles = {}
                for col_name in df.columns:
                    series = df[col_name]
                    col_type = detect_column_type(series)
                    
                    stats = (get_numeric_statistics(series) if col_type == 'numeric' 
                            else get_categorical_statistics(series))
                    
                    profile = {
                        'column_name': col_name,
                        'column_type': col_type,
                        'statistics': stats,
                        'patterns': detect_patterns(series, col_name),
                        'sample_values': get_sample_values(series),
                    }
                    profile['quality_score'] = calculate_quality_score(profile)
                    column_profiles[col_name] = profile
                
                # AI explanations
                llm_explanations = {}
                all_cols = list(column_profiles.keys())
                
                for col_name, profile in column_profiles.items():
                    explanation = get_llm_explanation(
                        col_name, profile, all_cols, inputs["openai_api_key"]
                    )
                    
                    if explanation:
                        llm_explanations[col_name] = explanation
                    else:
                        # Fallback
                        llm_explanations[col_name] = {
                            'friendly_name': col_name.replace('_', ' ').title(),
                            'description': f"A {profile['column_type']} column",
                            'business_meaning': "Data field for analysis",
                            'data_quality_notes': f"Quality: {profile['quality_score']:.0f}/100",
                            'typical_use_cases': ["Analysis", "Reporting"],
                            'column_classification': 'attribute'
                        }
                
                # Build documentation
                columns_doc = []
                high_quality = 0
                issues = 0
                
                for col_name in df.columns:
                    profile = column_profiles[col_name]
                    explanation = llm_explanations[col_name]
                    quality = profile['quality_score']
                    
                    if quality >= 80:
                        high_quality += 1
                    elif quality < 60:
                        issues += 1
                    
                    columns_doc.append({
                        'column_name': col_name,
                        'friendly_name': explanation['friendly_name'],
                        'data_type': profile['column_type'],
                        'description': explanation['description'],
                        'business_meaning': explanation['business_meaning'],
                        'statistics': profile['statistics'],
                        'quality_score': quality,
                        'sample_values': profile['sample_values'],
                        'typical_use_cases': explanation.get('typical_use_cases', []),
                        'column_classification': explanation.get('column_classification', 'attribute')
                    })
                
                documentation = {
                    'metadata': {
                        'filename': inputs['filename'],
                        'analyzed_date': datetime.now().isoformat(),
                        'total_columns': len(df.columns),
                        'total_rows': len(df)
                    },
                    'columns': columns_doc
                }
                
                summary = {
                    'total_columns_analyzed': len(columns_doc),
                    'high_quality_columns': high_quality,
                    'columns_with_issues': issues,
                }
                
                logger.info(f"Complete: {summary}")
                
                return {
                    'documentation': documentation,
                    'summary': summary,
                    'status': 'success'
                }
                
            except Exception as e:
                logger.error(f"Failed: {str(e)}")
                return {
                    'documentation': {},
                    'summary': {'error': str(e)},
                    'status': 'failed'
                }

else:
    # Mock class for testing
    class ColumnExplainerAgent:
        def __init__(self):
            self.name = "Column Explainer"
        
        def run(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
            """Same logic as AgentGrid version"""
            try:
                if not inputs.get("file_content"):
                    raise ValueError("file_content required")
                if not inputs.get("filename"):
                    raise ValueError("filename required")
                if not inputs.get("openai_api_key"):
                    raise ValueError("openai_api_key required")
                
                logger.info(f"Analyzing: {inputs['filename']}")
                df = load_data_from_base64(inputs["file_content"], inputs["filename"])
                logger.info(f"Loaded {len(df)} rows, {len(df.columns)} columns")
                
                column_profiles = {}
                for col_name in df.columns:
                    series = df[col_name]
                    col_type = detect_column_type(series)
                    stats = (get_numeric_statistics(series) if col_type == 'numeric' 
                            else get_categorical_statistics(series))
                    
                    profile = {
                        'column_name': col_name,
                        'column_type': col_type,
                        'statistics': stats,
                        'patterns': detect_patterns(series, col_name),
                        'sample_values': get_sample_values(series),
                    }
                    profile['quality_score'] = calculate_quality_score(profile)
                    column_profiles[col_name] = profile
                
                llm_explanations = {}
                all_cols = list(column_profiles.keys())
                
                for col_name, profile in column_profiles.items():
                    explanation = get_llm_explanation(
                        col_name, profile, all_cols, inputs["openai_api_key"]
                    )
                    if explanation:
                        llm_explanations[col_name] = explanation
                    else:
                        llm_explanations[col_name] = {
                            'friendly_name': col_name.replace('_', ' ').title(),
                            'description': f"A {profile['column_type']} column",
                            'business_meaning': "Data field for analysis",
                            'data_quality_notes': f"Quality: {profile['quality_score']:.0f}/100",
                            'typical_use_cases': ["Analysis", "Reporting"],
                            'column_classification': 'attribute'
                        }
                
                columns_doc = []
                high_quality = 0
                issues = 0
                
                for col_name in df.columns:
                    profile = column_profiles[col_name]
                    explanation = llm_explanations[col_name]
                    quality = profile['quality_score']
                    
                    if quality >= 80:
                        high_quality += 1
                    elif quality < 60:
                        issues += 1
                    
                    columns_doc.append({
                        'column_name': col_name,
                        'friendly_name': explanation['friendly_name'],
                        'data_type': profile['column_type'],
                        'description': explanation['description'],
                        'business_meaning': explanation['business_meaning'],
                        'statistics': profile['statistics'],
                        'quality_score': quality,
                        'sample_values': profile['sample_values'],
                        'typical_use_cases': explanation.get('typical_use_cases', []),
                        'column_classification': explanation.get('column_classification', 'attribute')
                    })
                
                documentation = {
                    'metadata': {
                        'filename': inputs['filename'],
                        'analyzed_date': datetime.now().isoformat(),
                        'total_columns': len(df.columns),
                        'total_rows': len(df)
                    },
                    'columns': columns_doc
                }
                
                summary = {
                    'total_columns_analyzed': len(columns_doc),
                    'high_quality_columns': high_quality,
                    'columns_with_issues': issues,
                }
                
                logger.info(f"Complete: {summary}")
                
                return {
                    'documentation': documentation,
                    'summary': summary,
                    'status': 'success'
                }
                
            except Exception as e:
                logger.error(f"Failed: {str(e)}")
                return {
                    'documentation': {},
                    'summary': {'error': str(e)},
                    'status': 'failed'
                }
