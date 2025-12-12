"""
Feature Engineer Agent for AgentGrid
Automated Feature Engineering with LangGraph and GPT-4o-mini

This agent analyzes datasets and automatically generates derived features
to improve ML model performance using statistical methods and AI-powered strategy.
"""

import os
import json
import logging
import warnings
import uuid
from typing import Dict, Any, List, Optional, TypedDict, Literal
from datetime import datetime
import base64
from io import BytesIO

import pandas as pd
import numpy as np
from scipy import stats
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.feature_selection import VarianceThreshold

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import StateGraph, END

from app.agents.base import BaseAgent, AgentInput, AgentOutput
from app.agents.registry import register_agent

warnings.filterwarnings('ignore')

# ============================================================================
# AGENT UUID - Generate using: python -c "import uuid; print(uuid.uuid4())"
# ============================================================================
FEATURE_ENGINEER_AGENT_ID = "a1b2c3d4-e5f6-7890-abcd-ef1234567890"

# ============================================================================
# LOGGING CONFIGURATION
# ============================================================================
logger = logging.getLogger(__name__)

# ============================================================================
# CONFIGURATION
# ============================================================================
CONFIG = {
    "max_iterations": 3,
    "min_feature_correlation": 0.05,
    "max_features_to_keep": 50,
    "human_in_loop": False,  # Disabled for AgentGrid (stateless)
    "target_variable": None,
    "openai_model": "gpt-4o-mini",
    "temperature": 0.7,
    "variance_threshold": 0.01
}

# ============================================================================
# STATE SCHEMA
# ============================================================================
class FeatureEngineerState(TypedDict):
    """State schema for the Feature Engineer Agent."""
    original_dataframe: Optional[pd.DataFrame]
    data_profile: Optional[Dict[str, Any]]
    feature_strategy: Optional[Dict[str, Any]]
    generated_features: Optional[Dict[str, pd.Series]]
    feature_scores: Optional[Dict[str, float]]
    selected_features: Optional[List[str]]
    transformation_pipeline: Optional[List[Dict[str, Any]]]
    user_feedback: Optional[str]
    current_iteration: int
    metadata: Dict[str, Any]

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def initialize_llm(api_key: str) -> ChatOpenAI:
    """Initialize OpenAI LLM with configuration."""
    return ChatOpenAI(
        model=CONFIG["openai_model"],
        temperature=CONFIG["temperature"],
        api_key=api_key
    )

def decode_file_content(file_content: str, file_format: str) -> pd.DataFrame:
    """
    Decode base64 file content and load into DataFrame.
    
    Args:
        file_content: Base64 encoded file content
        file_format: File format (csv, excel, json)
        
    Returns:
        Loaded DataFrame
    """
    try:
        # Decode base64 content
        file_bytes = base64.b64decode(file_content)
        
        if file_format == 'csv':
            df = pd.read_csv(BytesIO(file_bytes))
        elif file_format == 'excel':
            df = pd.read_excel(BytesIO(file_bytes))
        elif file_format == 'json':
            df = pd.read_json(BytesIO(file_bytes))
        else:
            raise ValueError(f"Unsupported file format: {file_format}")
        
        if df.empty or len(df.columns) == 0:
            raise ValueError("DataFrame is empty or has no columns")
        
        logger.info(f"✓ Loaded {len(df)} rows and {len(df.columns)} columns")
        return df
        
    except Exception as e:
        logger.error(f"Error decoding file: {e}")
        raise

def encode_dataframe_to_base64(df: pd.DataFrame, file_format: str) -> str:
    """
    Encode DataFrame to base64 string in specified format.
    
    Args:
        df: DataFrame to encode
        file_format: Output format (csv, excel, json)
        
    Returns:
        Base64 encoded string
    """
    try:
        buffer = BytesIO()
        
        if file_format == 'csv':
            df.to_csv(buffer, index=False)
        elif file_format == 'excel':
            df.to_excel(buffer, index=False, engine='openpyxl')
        elif file_format == 'json':
            df.to_json(buffer, orient='records', indent=2)
        else:
            raise ValueError(f"Unsupported file format: {file_format}")
        
        buffer.seek(0)
        encoded = base64.b64encode(buffer.read()).decode('utf-8')
        
        return encoded
        
    except Exception as e:
        logger.error(f"Error encoding DataFrame: {e}")
        raise

def analyze_column_type(series: pd.Series) -> str:
    """Determine the semantic type of a column."""
    if pd.api.types.is_numeric_dtype(series):
        return "numeric"
    elif pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    elif series.nunique() / len(series) < 0.05 and series.nunique() < 50:
        return "categorical"
    elif pd.api.types.is_string_dtype(series):
        if series.str.len().mean() > 50:
            return "text"
        return "categorical"
    else:
        return "unknown"

def profile_dataframe(df: pd.DataFrame) -> Dict[str, Any]:
    """Generate comprehensive data profile for feature engineering strategy."""
    logger.info("Profiling dataset...")
    
    profile = {
        "n_rows": len(df),
        "n_columns": len(df.columns),
        "columns": {},
        "missing_summary": {},
        "correlations": {}
    }
    
    for col in df.columns:
        col_profile = {
            "dtype": str(df[col].dtype),
            "semantic_type": analyze_column_type(df[col]),
            "missing_count": int(df[col].isnull().sum()),
            "missing_pct": float(df[col].isnull().sum() / len(df) * 100),
            "unique_count": int(df[col].nunique()),
            "unique_pct": float(df[col].nunique() / len(df) * 100)
        }
        
        if col_profile["semantic_type"] == "numeric":
            col_profile.update({
                "mean": float(df[col].mean()) if not df[col].isnull().all() else None,
                "std": float(df[col].std()) if not df[col].isnull().all() else None,
                "min": float(df[col].min()) if not df[col].isnull().all() else None,
                "max": float(df[col].max()) if not df[col].isnull().all() else None,
                "skewness": float(df[col].skew()) if not df[col].isnull().all() else None
            })
        elif col_profile["semantic_type"] == "categorical":
            col_profile["top_values"] = df[col].value_counts().head(5).to_dict()
        
        profile["columns"][col] = col_profile
    
    numeric_cols = df.select_dtypes(include=[np.number]).columns
    if len(numeric_cols) > 1:
        corr_matrix = df[numeric_cols].corr()
        profile["correlations"] = corr_matrix.to_dict()
    
    logger.info(f"✓ Profiled {len(df.columns)} columns with {len(df)} rows")
    return profile

# ============================================================================
# FEATURE ENGINEERING FUNCTIONS
# ============================================================================

def engineer_numeric_features(df: pd.DataFrame, col: str) -> Dict[str, pd.Series]:
    """Generate features from numeric columns."""
    features = {}
    
    try:
        series = df[col].copy()
        
        if series.isnull().all():
            return features
        
        if (series > 0).all():
            features[f"{col}_log"] = np.log1p(series)
        
        if (series >= 0).all():
            features[f"{col}_sqrt"] = np.sqrt(series)
        
        features[f"{col}_squared"] = series ** 2
        
        try:
            features[f"{col}_binned"] = pd.qcut(series, q=5, labels=False, duplicates='drop')
        except:
            pass
        
        if series.std() > 0:
            features[f"{col}_zscore"] = (series - series.mean()) / series.std()
        
        min_val, max_val = series.min(), series.max()
        if max_val > min_val:
            features[f"{col}_minmax"] = (series - min_val) / (max_val - min_val)
        
    except Exception as e:
        logger.warning(f"Error engineering numeric features for {col}: {e}")
    
    return features

def engineer_categorical_features(df: pd.DataFrame, col: str) -> Dict[str, pd.Series]:
    """Generate features from categorical columns."""
    features = {}
    
    try:
        series = df[col].copy()
        
        freq_map = series.value_counts(normalize=True).to_dict()
        features[f"{col}_frequency"] = series.map(freq_map)
        
        count_map = series.value_counts().to_dict()
        features[f"{col}_count"] = series.map(count_map)
        
        le = LabelEncoder()
        features[f"{col}_label_encoded"] = pd.Series(
            le.fit_transform(series.astype(str)),
            index=series.index
        )
        
        rare_threshold = len(df) * 0.05
        features[f"{col}_is_rare"] = series.map(count_map).apply(
            lambda x: 1 if x < rare_threshold else 0
        )
        
    except Exception as e:
        logger.warning(f"Error engineering categorical features for {col}: {e}")
    
    return features

def engineer_datetime_features(df: pd.DataFrame, col: str) -> Dict[str, pd.Series]:
    """Generate features from datetime columns."""
    features = {}
    
    try:
        series = pd.to_datetime(df[col], errors='coerce')
        
        features[f"{col}_year"] = series.dt.year
        features[f"{col}_month"] = series.dt.month
        features[f"{col}_day"] = series.dt.day
        features[f"{col}_dayofweek"] = series.dt.dayofweek
        features[f"{col}_quarter"] = series.dt.quarter
        features[f"{col}_is_weekend"] = series.dt.dayofweek.isin([5, 6]).astype(int)
        features[f"{col}_is_month_start"] = series.dt.is_month_start.astype(int)
        features[f"{col}_is_month_end"] = series.dt.is_month_end.astype(int)
        features[f"{col}_days_since_epoch"] = (series - pd.Timestamp("1970-01-01")).dt.days
        
    except Exception as e:
        logger.warning(f"Error engineering datetime features for {col}: {e}")
    
    return features

def engineer_text_features(df: pd.DataFrame, col: str) -> Dict[str, pd.Series]:
    """Generate features from text columns."""
    features = {}
    
    try:
        series = df[col].astype(str)
        
        features[f"{col}_length"] = series.str.len()
        features[f"{col}_word_count"] = series.str.split().str.len()
        features[f"{col}_char_count"] = series.str.len()
        features[f"{col}_uppercase_count"] = series.str.count(r'[A-Z]')
        features[f"{col}_lowercase_count"] = series.str.count(r'[a-z]')
        features[f"{col}_digit_count"] = series.str.count(r'\d')
        features[f"{col}_special_char_count"] = series.str.count(r'[^a-zA-Z0-9\s]')
        features[f"{col}_whitespace_count"] = series.str.count(r'\s')
        
    except Exception as e:
        logger.warning(f"Error engineering text features for {col}: {e}")
    
    return features

def engineer_interaction_features(df: pd.DataFrame, numeric_cols: List[str]) -> Dict[str, pd.Series]:
    """Generate interaction features between numeric columns."""
    features = {}
    
    try:
        max_interactions = 20
        interaction_count = 0
        
        for i, col1 in enumerate(numeric_cols):
            if interaction_count >= max_interactions:
                break
            for col2 in numeric_cols[i+1:]:
                if interaction_count >= max_interactions:
                    break
                
                try:
                    features[f"{col1}_x_{col2}"] = df[col1] * df[col2]
                    
                    if (df[col2] != 0).all():
                        features[f"{col1}_div_{col2}"] = df[col1] / df[col2]
                    
                    features[f"{col1}_plus_{col2}"] = df[col1] + df[col2]
                    features[f"{col1}_minus_{col2}"] = df[col1] - df[col2]
                    
                    interaction_count += 1
                except:
                    pass
                    
    except Exception as e:
        logger.warning(f"Error engineering interaction features: {e}")
    
    return features

def calculate_feature_importance(
    df: pd.DataFrame,
    feature_name: str,
    target_col: Optional[str] = None
) -> float:
    """Calculate feature importance score using statistical methods."""
    try:
        feature = df[feature_name]
        
        if feature.var() < CONFIG["variance_threshold"]:
            return 0.0
        
        if target_col and target_col in df.columns:
            target = df[target_col]
            
            if pd.api.types.is_numeric_dtype(feature) and pd.api.types.is_numeric_dtype(target):
                corr = abs(feature.corr(target))
                if not np.isnan(corr):
                    return float(corr)
        
        unique_ratio = feature.nunique() / len(feature)
        missing_ratio = 1 - (feature.isnull().sum() / len(feature))
        
        score = (0.5 * (1 - abs(unique_ratio - 0.5)) + 0.5 * missing_ratio)
        
        return float(score)
        
    except Exception as e:
        logger.warning(f"Error calculating importance for {feature_name}: {e}")
        return 0.0

# ============================================================================
# LANGGRAPH NODES
# ============================================================================

def data_profiler_node(state: FeatureEngineerState) -> FeatureEngineerState:
    """Node 1: Profile the input dataset."""
    logger.info("NODE 1: DATA PROFILER")
    
    try:
        df = state["original_dataframe"]
        profile = profile_dataframe(df)
        
        state["data_profile"] = profile
        state["metadata"]["profiling_completed"] = True
        
        logger.info("✓ Data profiling completed")
        
    except Exception as e:
        logger.error(f"Error in data profiler node: {e}")
        state["metadata"]["error"] = str(e)
    
    return state

def strategy_planner_node(state: FeatureEngineerState) -> FeatureEngineerState:
    """
    Node 2: Use LLM to plan feature engineering strategy.
    
    System Prompt: Expert Feature Engineering Strategist with 15+ years experience.
    """
    logger.info("NODE 2: STRATEGY PLANNER (LLM)")
    
    try:
        api_key = state["metadata"].get("openai_api_key")
        if not api_key:
            raise ValueError("OpenAI API key not provided")
        
        llm = initialize_llm(api_key)
        profile = state["data_profile"]
        
        profile_summary = {
            "n_rows": profile["n_rows"],
            "n_columns": profile["n_columns"],
            "column_types": {
                col: info["semantic_type"] 
                for col, info in profile["columns"].items()
            },
            "missing_data": {
                col: f"{info['missing_pct']:.1f}%" 
                for col, info in profile["columns"].items() 
                if info['missing_pct'] > 0
            }
        }
        
        system_prompt = """You are a Feature Engineering Strategist with 15+ years of experience in machine learning and data science. Your expertise includes:

- Advanced statistical methods and transformations
- Domain knowledge across multiple industries
- Deep understanding of feature engineering techniques
- Expertise in identifying patterns and relationships in data
- Knowledge of which transformations work best for different data types

Your role is to analyze data profiles and recommend optimal feature engineering strategies that will improve model performance."""

        user_prompt = f"""Analyze this dataset profile and recommend a feature engineering strategy:

Dataset Profile:
{json.dumps(profile_summary, indent=2)}

Target Variable: {CONFIG.get('target_variable', 'Not specified')}

Provide a JSON response with the following structure:
{{
    "recommended_techniques": ["technique 1", "technique 2"],
    "priority_columns": ["column1", "column2"],
    "interaction_candidates": [["col1", "col2"]],
    "reasoning": "Brief explanation of strategy"
}}

Focus on techniques that will create meaningful features without overfitting."""

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt)
        ]
        
        response = llm.invoke(messages)
        
        try:
            strategy = json.loads(response.content)
        except:
            strategy = {
                "recommended_techniques": ["numeric_transforms", "categorical_encoding"],
                "priority_columns": list(profile["columns"].keys())[:5],
                "interaction_candidates": [],
                "reasoning": "Using default strategy"
            }
        
        state["feature_strategy"] = strategy
        state["metadata"]["strategy_planned"] = True
        
        logger.info(f"✓ Strategy planned: {strategy['reasoning']}")
        
    except Exception as e:
        logger.error(f"Error in strategy planner node: {e}")
        state["metadata"]["error"] = str(e)
    
    return state

def feature_generator_node(state: FeatureEngineerState) -> FeatureEngineerState:
    """Node 3: Generate features based on the planned strategy."""
    logger.info("NODE 3: FEATURE GENERATOR")
    
    try:
        df = state["original_dataframe"]
        profile = state["data_profile"]
        
        all_features = {}
        transformation_pipeline = []
        
        for col, col_profile in profile["columns"].items():
            if col == CONFIG.get("target_variable"):
                continue
            
            semantic_type = col_profile["semantic_type"]
            
            if semantic_type == "numeric":
                features = engineer_numeric_features(df, col)
                all_features.update(features)
                transformation_pipeline.append({
                    "column": col,
                    "type": "numeric",
                    "transformations": list(features.keys())
                })
                
            elif semantic_type == "categorical":
                features = engineer_categorical_features(df, col)
                all_features.update(features)
                transformation_pipeline.append({
                    "column": col,
                    "type": "categorical",
                    "transformations": list(features.keys())
                })
                
            elif semantic_type == "datetime":
                features = engineer_datetime_features(df, col)
                all_features.update(features)
                transformation_pipeline.append({
                    "column": col,
                    "type": "datetime",
                    "transformations": list(features.keys())
                })
                
            elif semantic_type == "text":
                features = engineer_text_features(df, col)
                all_features.update(features)
                transformation_pipeline.append({
                    "column": col,
                    "type": "text",
                    "transformations": list(features.keys())
                })
        
        numeric_cols = [
            col for col, info in profile["columns"].items()
            if info["semantic_type"] == "numeric" and col != CONFIG.get("target_variable")
        ]
        
        if len(numeric_cols) >= 2:
            interaction_features = engineer_interaction_features(df, numeric_cols[:5])
            all_features.update(interaction_features)
            transformation_pipeline.append({
                "type": "interactions",
                "transformations": list(interaction_features.keys())
            })
        
        state["generated_features"] = all_features
        state["transformation_pipeline"] = transformation_pipeline
        state["metadata"]["features_generated"] = len(all_features)
        
        logger.info(f"✓ Generated {len(all_features)} new features")
        
    except Exception as e:
        logger.error(f"Error in feature generator node: {e}")
        state["metadata"]["error"] = str(e)
    
    return state

def feature_evaluator_node(state: FeatureEngineerState) -> FeatureEngineerState:
    """Node 4: Evaluate and score generated features."""
    logger.info("NODE 4: FEATURE EVALUATOR")
    
    try:
        df = state["original_dataframe"]
        generated_features = state["generated_features"]
        target_col = CONFIG.get("target_variable")
        
        temp_df = df.copy()
        for feat_name, feat_series in generated_features.items():
            temp_df[feat_name] = feat_series
        
        feature_scores = {}
        for feat_name in generated_features.keys():
            score = calculate_feature_importance(temp_df, feat_name, target_col)
            feature_scores[feat_name] = score
        
        sorted_features = sorted(
            feature_scores.items(),
            key=lambda x: x[1],
            reverse=True
        )
        
        state["feature_scores"] = dict(sorted_features)
        state["metadata"]["features_evaluated"] = len(feature_scores)
        
        logger.info(f"✓ Evaluated {len(feature_scores)} features")
        
    except Exception as e:
        logger.error(f"Error in feature evaluator node: {e}")
        state["metadata"]["error"] = str(e)
    
    return state

def feature_selector_node(state: FeatureEngineerState) -> FeatureEngineerState:
    """Node 5: Select final features based on scores."""
    logger.info("NODE 5: FEATURE SELECTOR")
    
    try:
        feature_scores = state["feature_scores"]
        
        # Automatic selection (stateless for AgentGrid)
        selected = [
            feat for feat, score in feature_scores.items()
            if score >= CONFIG["min_feature_correlation"]
        ][:CONFIG["max_features_to_keep"]]
        
        state["selected_features"] = selected
        state["metadata"]["features_selected"] = len(selected)
        
        logger.info(f"✓ Selected {len(selected)} features")
        
    except Exception as e:
        logger.error(f"Error in feature selector node: {e}")
        state["metadata"]["error"] = str(e)
    
    return state

def output_formatter_node(state: FeatureEngineerState) -> FeatureEngineerState:
    """
    Node 6: Format and prepare final output with documentation.
    
    System Prompt: Technical Documentation Specialist with 15+ years experience.
    """
    logger.info("NODE 6: OUTPUT FORMATTER (LLM)")
    
    try:
        api_key = state["metadata"].get("openai_api_key")
        if not api_key:
            raise ValueError("OpenAI API key not provided")
        
        llm = initialize_llm(api_key)
        
        df = state["original_dataframe"]
        selected_features = state["selected_features"]
        feature_scores = state["feature_scores"]
        transformation_pipeline = state["transformation_pipeline"]
        
        enhanced_df = df.copy()
        generated_features = state["generated_features"]
        
        for feat_name in selected_features:
            if feat_name in generated_features:
                enhanced_df[feat_name] = generated_features[feat_name]
        
        feature_summary = []
        for feat in selected_features[:20]:
            feature_summary.append({
                "name": feat,
                "score": feature_scores.get(feat, 0.0),
                "type": "engineered"
            })
        
        system_prompt = """You are a Technical Documentation Specialist with 15+ years of experience in data science and machine learning. Your expertise includes:

- Creating clear, comprehensive technical documentation
- Explaining complex feature engineering concepts
- Translating statistical methods into business insights
- Writing documentation that serves both technical and non-technical audiences

Your role is to create feature documentation that helps data scientists and stakeholders understand the feature engineering process and decisions."""

        user_prompt = f"""Create comprehensive documentation for these engineered features:

Selected Features ({len(selected_features)} total):
{json.dumps(feature_summary, indent=2)}

Transformation Pipeline:
{json.dumps(transformation_pipeline, indent=2)}

Provide a JSON response with the following structure:
{{
    "summary": "Overall summary of feature engineering process",
    "total_features_generated": number,
    "total_features_selected": number,
    "original_columns": number,
    "final_columns": number,
    "top_features": [
        {{"name": "feature_name", "score": 0.xx, "description": "what it represents"}}
    ],
    "transformation_types": {{
        "numeric": number,
        "categorical": number,
        "datetime": number,
        "text": number,
        "interaction": number
    }},
    "recommendations": "Key recommendations for using these features",
    "quality_assessment": "Overall quality of generated features"
}}

Keep descriptions concise and actionable."""

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt)
        ]
        
        response = llm.invoke(messages)
        
        try:
            documentation = json.loads(response.content)
        except:
            documentation = {
                "summary": "Feature engineering completed successfully",
                "total_features_generated": len(state["generated_features"]),
                "total_features_selected": len(selected_features),
                "original_columns": len(df.columns),
                "final_columns": len(enhanced_df.columns),
                "top_features": [
                    {"name": feat, "score": feature_scores.get(feat, 0.0), "description": "Engineered feature"}
                    for feat in selected_features[:10]
                ],
                "transformation_types": {
                    "numeric": sum(1 for t in transformation_pipeline if t.get("type") == "numeric"),
                    "categorical": sum(1 for t in transformation_pipeline if t.get("type") == "categorical"),
                    "datetime": sum(1 for t in transformation_pipeline if t.get("type") == "datetime"),
                    "text": sum(1 for t in transformation_pipeline if t.get("type") == "text"),
                    "interaction": sum(1 for t in transformation_pipeline if t.get("type") == "interactions")
                },
                "recommendations": "Use these features in your ML model for improved performance",
                "quality_assessment": "Features have been selected based on statistical relevance"
            }
        
        state["metadata"]["enhanced_df"] = enhanced_df
        state["metadata"]["documentation"] = documentation
        state["metadata"]["output_ready"] = True
        
        logger.info(f"✓ Output formatted with {len(enhanced_df.columns)} total columns")
        
    except Exception as e:
        logger.error(f"Error in output formatter node: {e}")
        state["metadata"]["error"] = str(e)
    
    return state

# ============================================================================
# LANGGRAPH CONSTRUCTION
# ============================================================================

def create_feature_engineer_graph() -> StateGraph:
    """Create and configure the LangGraph for feature engineering."""
    
    workflow = StateGraph(FeatureEngineerState)
    
    workflow.add_node("data_profiler", data_profiler_node)
    workflow.add_node("strategy_planner", strategy_planner_node)
    workflow.add_node("feature_generator", feature_generator_node)
    workflow.add_node("feature_evaluator", feature_evaluator_node)
    workflow.add_node("feature_selector", feature_selector_node)
    workflow.add_node("output_formatter", output_formatter_node)
    
    workflow.set_entry_point("data_profiler")
    workflow.add_edge("data_profiler", "strategy_planner")
    workflow.add_edge("strategy_planner", "feature_generator")
    workflow.add_edge("feature_generator", "feature_evaluator")
    workflow.add_edge("feature_evaluator", "feature_selector")
    workflow.add_edge("feature_selector", "output_formatter")
    workflow.add_edge("output_formatter", END)
    
    return workflow.compile()

# ============================================================================
# AGENTGRID AGENT CLASS
# ============================================================================

@register_agent(FEATURE_ENGINEER_AGENT_ID)
class FeatureEngineerAgent(BaseAgent):
    """
    Feature Engineer Agent for AgentGrid.
    
    Automatically generates derived features from raw datasets to improve
    ML model performance using statistical methods and AI-powered strategy.
    """
    
    @property
    def name(self) -> str:
        return "Feature Engineer Agent"
    
    @property
    def description(self) -> str:
        return ("Automated feature engineering agent that analyzes datasets and "
                "intelligently generates new features using statistical methods, "
                "LangGraph orchestration, and GPT-4o-mini strategy planning. "
                "Supports CSV, Excel, and JSON formats with comprehensive reporting.")
    
    @property
    def inputs(self) -> List[AgentInput]:
        return [
            AgentInput(
                name="file_content",
                type="string",
                description="Base64 encoded file content (CSV, Excel, or JSON)"
            ),
            AgentInput(
                name="file_format",
                type="string",
                description="File format: 'csv', 'excel', or 'json'"
            ),
            AgentInput(
                name="target_variable",
                type="string",
                description="Optional target variable name for supervised feature engineering"
            ),
            AgentInput(
                name="max_features",
                type="integer",
                description="Maximum number of features to keep (default: 50)"
            ),
            AgentInput(
                name="openai_api_key",
                type="string",
                description="OpenAI API key for LLM-powered strategy planning"
            )
        ]
    
    @property
    def outputs(self) -> List[AgentOutput]:
        return [
            AgentOutput(
                name="enhanced_data",
                type="string",
                description="Base64 encoded enhanced dataset with engineered features (same format as input)"
            ),
            AgentOutput(
                name="feature_report",
                type="object",
                description="Comprehensive JSON report with feature documentation and statistics"
            ),
            AgentOutput(
                name="status",
                type="string",
                description="Execution status: 'success' or 'failed'"
            ),
            AgentOutput(
                name="message",
                type="string",
                description="Status message or error details"
            )
        ]
    
    def run(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute the Feature Engineer Agent.
        
        Args:
            inputs: Dictionary containing:
                - file_content: Base64 encoded file
                - file_format: csv/excel/json
                - target_variable: Optional target column name
                - max_features: Max features to keep
                - openai_api_key: OpenAI API key
                
        Returns:
            Dictionary containing:
                - enhanced_data: Base64 encoded enhanced dataset
                - feature_report: JSON report
                - status: success/failed
                - message: Status message
        """
        try:
            # Validate inputs
            file_content = inputs.get("file_content")
            file_format = inputs.get("file_format", "csv").lower()
            target_variable = inputs.get("target_variable")
            max_features = inputs.get("max_features", 50)
            openai_api_key = inputs.get("openai_api_key")
            
            if not file_content:
                raise ValueError("file_content is required")
            
            if not openai_api_key:
                raise ValueError("openai_api_key is required")
            
            if file_format not in ['csv', 'excel', 'json']:
                raise ValueError("file_format must be 'csv', 'excel', or 'json'")
            
            # Update config
            CONFIG["target_variable"] = target_variable if target_variable else None
            CONFIG["max_features_to_keep"] = int(max_features)
            
            # Decode input file
            logger.info(f"Loading {file_format} file...")
            df = decode_file_content(file_content, file_format)
            
            # Initialize state
            initial_state = FeatureEngineerState(
                original_dataframe=df,
                data_profile=None,
                feature_strategy=None,
                generated_features=None,
                feature_scores=None,
                selected_features=None,
                transformation_pipeline=None,
                user_feedback="approved",  # Auto-approve for stateless execution
                current_iteration=1,
                metadata={
                    "start_time": datetime.now().isoformat(),
                    "config": CONFIG.copy(),
                    "input_format": file_format,
                    "openai_api_key": openai_api_key
                }
            )
            
            # Execute LangGraph
            logger.info("Executing feature engineering pipeline...")
            graph = create_feature_engineer_graph()
            final_state = graph.invoke(initial_state)
            
            # Check for errors
            if "error" in final_state["metadata"]:
                raise Exception(final_state["metadata"]["error"])
            
            if not final_state["metadata"].get("output_ready"):
                raise Exception("Pipeline did not complete successfully")
            
            # Get results
            enhanced_df = final_state["metadata"]["enhanced_df"]
            documentation = final_state["metadata"]["documentation"]
            transformation_pipeline = final_state["transformation_pipeline"]
            
            # Encode output in same format as input
            logger.info(f"Encoding output as {file_format}...")
            enhanced_data_encoded = encode_dataframe_to_base64(enhanced_df, file_format)
            
            # Create comprehensive report
            feature_report = {
                "timestamp": datetime.now().isoformat(),
                "input_format": file_format,
                "feature_engineering_summary": documentation,
                "transformation_pipeline": transformation_pipeline,
                "statistics": {
                    "original_rows": len(df),
                    "original_columns": len(df.columns),
                    "engineered_columns": len(final_state["selected_features"]),
                    "total_columns": len(enhanced_df.columns)
                }
            }
            
            logger.info("✅ Feature engineering completed successfully")
            
            return {
                "enhanced_data": enhanced_data_encoded,
                "feature_report": feature_report,
                "status": "success",
                "message": f"Generated {len(final_state['selected_features'])} features from {len(df.columns)} original columns"
            }
            
        except Exception as e:
            logger.error(f"❌ Feature engineering failed: {e}", exc_info=True)
            return {
                "enhanced_data": "",
                "feature_report": {},
                "status": "failed",
                "message": f"Error: {str(e)}"
            }
