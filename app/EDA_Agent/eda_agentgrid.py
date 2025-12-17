"""
EDA Agent for AgentGrid Platform
Production-grade Exploratory Data Analysis agent
"""

from typing import Dict, Any, List, Tuple, Optional, cast
import json
import tempfile
import gc
import warnings
from pathlib import Path
from datetime import datetime, timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from langchain_openai import ChatOpenAI

from app.agents.base import BaseAgent, AgentInput, AgentOutput
from app.agents.registry import register_agent


# =========================================================
# AGENT CONFIGURATION
# =========================================================
EDA_AGENT_ID = "eda-agent-uuid-placeholder"  # Replace with actual UUID from: python -c "import uuid; print(uuid.uuid4())"

# Memory optimization constants
MAX_ROWS_FOR_CORRELATION = 50000
MAX_SCATTER_POINTS = 5000


# =========================================================
# UTILITY FUNCTIONS
# =========================================================

def _utc_now_iso() -> str:
    """Get current UTC timestamp in ISO format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _fail(message: str) -> None:
    """Raise runtime error with custom message."""
    raise RuntimeError(message)


def _optimize_dataframe_memory(df: pd.DataFrame) -> pd.DataFrame:
    """Optimize dataframe memory usage by downcasting numeric types."""
    for col in df.select_dtypes(include=['int']).columns:
        df[col] = pd.to_numeric(df[col], downcast='integer')
    
    for col in df.select_dtypes(include=['float']).columns:
        df[col] = pd.to_numeric(df[col], downcast='float')
    
    return df


def _safe_to_datetime(series: pd.Series) -> Tuple[pd.Series, bool]:
    """
    Safely convert a series to datetime, handling timezone-aware conversions.
    Returns (converted_series, is_datetime_bool).
    """
    # Already datetime? Handle timezone if present
    if pd.api.types.is_datetime64_any_dtype(series):
        s = series.copy()
        if isinstance(s.dtype, pd.DatetimeTZDtype):
            s = s.dt.tz_convert('UTC').dt.tz_localize(None)
        return s, True
    
    # Try to convert string/object types to datetime
    if pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
        try:
            # First attempt: Try ISO8601 format (suppresses warnings)
            s = pd.to_datetime(series, errors='coerce', format='ISO8601')
            if isinstance(s.dtype, pd.DatetimeTZDtype):
                s = s.dt.tz_convert('UTC').dt.tz_localize(None)
        except (TypeError, ValueError):
            try:
                with warnings.catch_warnings():
                    warnings.filterwarnings('ignore', category=UserWarning, message='.*Could not infer format.*')
                    s = pd.to_datetime(series, errors='coerce', utc=True)
                    if isinstance(s.dtype, pd.DatetimeTZDtype):
                        s = s.dt.tz_convert('UTC').dt.tz_localize(None)
            except Exception:
                try:
                    s = pd.to_datetime(series, errors='coerce')
                except Exception:
                    return series, False
        
        # Check if conversion was successful (>=80% non-null)
        non_null = int(s.notna().sum())
        total = int(len(s))
        
        if total > 0 and (non_null / total) >= 0.8:
            return s, True
    
    return series, False


def _to_jsonable(x: Any) -> Any:
    """Convert numpy/pandas objects to JSON-serializable types recursively."""
    if x is None:
        return None
    if isinstance(x, (str, int, float, bool)):
        return x
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        val = float(x)
        if np.isnan(val) or np.isinf(val):
            return None
        return val
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if isinstance(x, (pd.Timestamp, datetime)):
        try:
            return x.isoformat()
        except Exception:
            return str(x)
    if isinstance(x, dict):
        return {str(k): _to_jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_to_jsonable(v) for v in x]
    return str(x)


def _safe_filename(name: str) -> str:
    """Create safe filename from column name."""
    keep = []
    for ch in str(name):
        keep.append(ch if (ch.isalnum() or ch in ("_", "-")) else "_")
    cleaned = "".join(keep).strip("_")
    return cleaned[:80] if cleaned else "col"


def _save_plot(fig: plt.Figure, out_dir: Path, filename: str) -> str:
    """Save matplotlib figure and close it to free memory."""
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / filename
    fig.tight_layout()
    fig.savefig(out_path, dpi=160, bbox_inches="tight")
    plt.close(fig)
    gc.collect()
    return str(out_path)


# =========================================================
# EDA PROCESSING FUNCTIONS
# =========================================================

def _load_dataframe(file_path: str) -> Tuple[pd.DataFrame, str]:
    """Load dataframe from file with memory optimization."""
    p = Path(file_path)
    if not p.exists() or not p.is_file():
        _fail(f"Input file does not exist: {p}")

    suffix = p.suffix.lower()
    try:
        if suffix == ".csv":
            df = pd.read_csv(p, low_memory=False)
        elif suffix in [".xlsx", ".xls"]:
            df = pd.read_excel(p, engine='openpyxl')
        elif suffix == ".json":
            try:
                df = pd.read_json(p, lines=True)
            except ValueError:
                df = pd.read_json(p)
        else:
            _fail(f"Unsupported format '{suffix}'. Supported: .csv, .xlsx, .json")
            df = pd.DataFrame()
    except Exception as e:
        _fail(f"Failed to load dataset: {e}")
        df = pd.DataFrame()

    if df.empty:
        _fail("Dataset is empty. Provide a non-empty file.")
    
    df = _optimize_dataframe_memory(df)
    return df, suffix


def _column_type_summary(df: pd.DataFrame) -> Dict[str, Any]:
    """Analyze and categorize column types with datetime conversion."""
    inferred: Dict[str, str] = {}
    datetime_cols: List[str] = []
    numeric_cols: List[str] = []
    categorical_cols: List[str] = []
    boolean_cols: List[str] = []
    other_cols: List[str] = []

    for col in df.columns:
        s = df[col]
        
        s2, is_dt = _safe_to_datetime(s)
        if is_dt:
            df[col] = s2
            datetime_cols.append(str(col))
            inferred[str(col)] = "datetime"
            continue

        if pd.api.types.is_bool_dtype(s):
            boolean_cols.append(str(col))
            inferred[str(col)] = "boolean"
        elif pd.api.types.is_numeric_dtype(s):
            numeric_cols.append(str(col))
            inferred[str(col)] = "numeric"
        elif (isinstance(s.dtype, pd.CategoricalDtype) or 
              pd.api.types.is_object_dtype(s) or 
              pd.api.types.is_string_dtype(s)):
            categorical_cols.append(str(col))
            inferred[str(col)] = "categorical"
        else:
            other_cols.append(str(col))
            inferred[str(col)] = "other"

    return {
        "inferred_types": inferred,
        "numeric_columns": numeric_cols,
        "categorical_columns": categorical_cols,
        "datetime_columns": datetime_cols,
        "boolean_columns": boolean_cols,
        "other_columns": other_cols,
    }


def _generate_statistics(df: pd.DataFrame, type_summary: Dict[str, Any]) -> Dict[str, Any]:
    """Generate comprehensive statistics for the dataset."""
    stats: Dict[str, Any] = {}
    
    # Numeric statistics
    numeric_cols = [
        c for c in df.columns
        if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
    ]
    
    if numeric_cols:
        desc = df[numeric_cols].describe(include=[np.number]).T
        stats["numeric"] = _to_jsonable(desc.replace({np.nan: None}).to_dict(orient="index"))
        
        # Correlation matrix (with sampling for large datasets)
        if len(numeric_cols) >= 2:
            if len(df) > MAX_ROWS_FOR_CORRELATION:
                df_sample = df[numeric_cols].sample(n=MAX_ROWS_FOR_CORRELATION, random_state=42)
                corr = df_sample.corr(numeric_only=True).round(6)
            else:
                corr = df[numeric_cols].corr(numeric_only=True).round(6)
            stats["correlation_pearson"] = _to_jsonable(corr.replace({np.nan: None}).to_dict())
        else:
            stats["correlation_pearson"] = {}
    else:
        stats["numeric"] = {}
        stats["correlation_pearson"] = {}
    
    # Categorical statistics
    cat_cols = [c for c, t in type_summary["inferred_types"].items() if t == "categorical"]
    cat_summary: Dict[str, Any] = {}
    for col in cat_cols:
        s = df[col].astype("string")
        vc = s.value_counts(dropna=True)
        top_n = min(10, len(vc))
        cat_summary[str(col)] = {
            "unique": int(s.nunique(dropna=True)),
            "top_values": [{"value": str(idx), "count": int(cnt)} for idx, cnt in vc.head(top_n).items()],
        }
    stats["categorical"] = _to_jsonable(cat_summary)
    
    # Datetime statistics
    dt_cols = [c for c, t in type_summary["inferred_types"].items() if t == "datetime"]
    dt_summary: Dict[str, Any] = {}
    for col in dt_cols:
        s = cast(pd.Series, df[col]).dropna()
        if s.empty:
            dt_summary[str(col)] = {"min": None, "max": None, "non_null": 0}
        else:
            min_val = pd.Timestamp(s.min())
            max_val = pd.Timestamp(s.max())
            dt_summary[str(col)] = {
                "min": min_val.isoformat(),
                "max": max_val.isoformat(),
                "non_null": int(s.shape[0]),
            }
    stats["datetime"] = _to_jsonable(dt_summary)
    
    return stats


def _calculate_data_quality(df: pd.DataFrame, type_summary: Dict[str, Any]) -> Dict[str, Any]:
    """Calculate data quality metrics."""
    missing_by_col = df.isna().sum().to_dict()
    missing_pct_by_col = (df.isna().mean() * 100.0).round(3).to_dict()
    duplicate_rows = int(df.duplicated().sum())
    
    # Outliers (IQR) on numeric columns
    outliers_iqr: Dict[str, int] = {}
    numeric_cols = [
        c for c in df.columns
        if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
    ]
    
    for col in numeric_cols:
        s = df[col].dropna()
        if len(s) < 4:
            outliers_iqr[str(col)] = 0
            continue
        q1 = float(s.quantile(0.25))
        q3 = float(s.quantile(0.75))
        iqr = q3 - q1
        if iqr == 0.0:
            outliers_iqr[str(col)] = 0
            continue
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        outliers_iqr[str(col)] = int(((s < lower) | (s > upper)).sum())
    
    return {
        "missing_values": {
            "by_column": {str(k): int(v) for k, v in missing_by_col.items()},
            "percent_by_column": {str(k): float(v) for k, v in missing_pct_by_col.items()},
            "total_missing_cells": int(df.isna().sum().sum()),
        },
        "duplicates": {"duplicate_rows": duplicate_rows},
        "outliers_iqr": outliers_iqr,
    }


def _generate_charts(df: pd.DataFrame, type_summary: Dict[str, Any], output_dir: Path) -> List[Dict[str, Any]]:
    """Generate visualization charts."""
    inferred = type_summary["inferred_types"]
    numeric_cols = [c for c, t in inferred.items() if t == "numeric"]
    cat_cols = [c for c, t in inferred.items() if t == "categorical"]
    dt_cols = [c for c, t in inferred.items() if t == "datetime"]
    
    charts_dir = output_dir / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)
    
    charts: List[Dict[str, Any]] = []
    
    # 1) Missingness bar chart
    miss = df.isna().mean().sort_values(ascending=False)
    miss = miss[miss > 0]
    if not miss.empty:
        miss = miss.head(20)
        fig = plt.figure(figsize=(10, 6))
        ax = fig.add_subplot(1, 1, 1)
        ax.bar([str(i) for i in miss.index], (miss.values * 100.0))
        ax.set_title("Missingness by Column (Top 20)", fontsize=14, fontweight='bold')
        ax.set_xlabel("Column", fontsize=12)
        ax.set_ylabel("Missing (%)", fontsize=12)
        ax.tick_params(axis="x", rotation=45)
        ax.grid(axis='y', alpha=0.3)
        p = _save_plot(fig, charts_dir, "missingness_top20.png")
        charts.append({
            "chart_type": "missingness_bar",
            "columns": [str(c) for c in miss.index],
            "path": p,
            "description": "Percent missing values per column (top 20)."
        })
    
    # 2) Histograms + Boxplots (up to 6 numeric)
    for col in numeric_cols[:6]:
        s = df[col].dropna()
        if s.empty:
            continue
        
        # Histogram
        fig = plt.figure(figsize=(8, 5))
        ax = fig.add_subplot(1, 1, 1)
        ax.hist(s.to_numpy(), bins=30, edgecolor='black', alpha=0.7)
        ax.set_title(f"Distribution: {col}", fontsize=14, fontweight='bold')
        ax.set_xlabel(col, fontsize=12)
        ax.set_ylabel("Frequency", fontsize=12)
        ax.grid(axis='y', alpha=0.3)
        p = _save_plot(fig, charts_dir, f"hist_{_safe_filename(col)}.png")
        charts.append({
            "chart_type": "histogram",
            "columns": [col],
            "path": p,
            "description": f"Distribution of {col} (30-bin histogram)."
        })
        
        # Boxplot
        fig = plt.figure(figsize=(6, 8))
        ax = fig.add_subplot(1, 1, 1)
        ax.boxplot(s.to_numpy(), vert=True, showfliers=True, patch_artist=True)
        ax.set_title(f"Boxplot: {col}", fontsize=14, fontweight='bold')
        ax.set_ylabel(col, fontsize=12)
        ax.grid(axis='y', alpha=0.3)
        p = _save_plot(fig, charts_dir, f"box_{_safe_filename(col)}.png")
        charts.append({
            "chart_type": "boxplot",
            "columns": [col],
            "path": p,
            "description": f"Boxplot for {col} (outliers visible)."
        })
    
    # 3) Correlation heatmap
    if len(numeric_cols) >= 2:
        if len(df) > MAX_ROWS_FOR_CORRELATION:
            df_sample = df[numeric_cols].sample(n=MAX_ROWS_FOR_CORRELATION, random_state=42)
            corr = df_sample.corr(numeric_only=True)
        else:
            corr = df[numeric_cols].corr(numeric_only=True)
        
        fig = plt.figure(figsize=(10, 8))
        ax = fig.add_subplot(1, 1, 1)
        im = ax.imshow(corr.to_numpy(), aspect="auto", cmap='coolwarm', vmin=-1, vmax=1)
        ax.set_title("Correlation Heatmap (Pearson)", fontsize=14, fontweight='bold')
        ax.set_xticks(range(len(corr.columns)))
        ax.set_yticks(range(len(corr.index)))
        ax.set_xticklabels(corr.columns, rotation=45, ha="right")
        ax.set_yticklabels(corr.index)
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        p = _save_plot(fig, charts_dir, "correlation_heatmap.png")
        charts.append({
            "chart_type": "correlation_heatmap",
            "columns": list(corr.columns),
            "path": p,
            "description": "Pearson correlation heatmap for numeric columns."
        })
        
        # 4) Scatter for strongest correlation pair
        corr_abs = corr.abs().copy()
        np.fill_diagonal(corr_abs.values, 0.0)
        max_idx = np.unravel_index(np.argmax(corr_abs.values), corr_abs.shape)
        x = list(corr.columns)[int(max_idx[0])]
        y = list(corr.columns)[int(max_idx[1])]
        
        mask = df[x].notna() & df[y].notna()
        if int(mask.sum()) > 0:
            if int(mask.sum()) > MAX_SCATTER_POINTS:
                sample_mask = df[mask].sample(n=MAX_SCATTER_POINTS, random_state=42).index
                x_vals = df.loc[sample_mask, x].to_numpy()
                y_vals = df.loc[sample_mask, y].to_numpy()
            else:
                x_vals = df.loc[mask, x].to_numpy()
                y_vals = df.loc[mask, y].to_numpy()
            
            fig = plt.figure(figsize=(8, 6))
            ax = fig.add_subplot(1, 1, 1)
            ax.scatter(x_vals, y_vals, s=10, alpha=0.5)
            ax.set_title(f"Scatter: {x} vs {y}", fontsize=14, fontweight='bold')
            ax.set_xlabel(x, fontsize=12)
            ax.set_ylabel(y, fontsize=12)
            ax.grid(alpha=0.3)
            p = _save_plot(fig, charts_dir, f"scatter_{_safe_filename(x)}__{_safe_filename(y)}.png")
            charts.append({
                "chart_type": "scatter_strongest_corr_pair",
                "columns": [x, y],
                "path": p,
                "description": f"Scatter plot for strongest absolute correlation pair: {x} vs {y}."
            })
    
    # 5) Top-category bars (up to 6 categorical)
    for col in cat_cols[:6]:
        s = df[col].astype("string")
        vc = s.value_counts(dropna=True)
        if vc.empty:
            continue
        top_n = min(10, len(vc))
        vc = vc.head(top_n)
        fig = plt.figure(figsize=(10, 6))
        ax = fig.add_subplot(1, 1, 1)
        ax.bar([str(i) for i in vc.index], vc.to_numpy(), edgecolor='black', alpha=0.7)
        ax.set_title(f"Top Categories: {col}", fontsize=14, fontweight='bold')
        ax.set_xlabel(col, fontsize=12)
        ax.set_ylabel("Count", fontsize=12)
        ax.tick_params(axis="x", rotation=45)
        ax.grid(axis='y', alpha=0.3)
        p = _save_plot(fig, charts_dir, f"bar_{_safe_filename(col)}.png")
        charts.append({
            "chart_type": "bar_top_categories",
            "columns": [col],
            "path": p,
            "description": f"Top {top_n} category counts for {col}."
        })
    
    # 6) Daily count time series
    if dt_cols:
        dt_col = dt_cols[0]
        s = df[dt_col].dropna()
        if not s.empty:
            counts = s.dt.floor("D").value_counts().sort_index()
            if not counts.empty:
                fig = plt.figure(figsize=(12, 6))
                ax = fig.add_subplot(1, 1, 1)
                ax.plot(counts.index.to_numpy(), counts.to_numpy(), linewidth=2)
                ax.set_title(f"Daily Count: {dt_col}", fontsize=14, fontweight='bold')
                ax.set_xlabel("Date", fontsize=12)
                ax.set_ylabel("Count", fontsize=12)
                ax.grid(alpha=0.3)
                fig.autofmt_xdate()
                p = _save_plot(fig, charts_dir, f"ts_count_{_safe_filename(dt_col)}.png")
                charts.append({
                    "chart_type": "time_series_daily_count",
                    "columns": [dt_col],
                    "path": p,
                    "description": f"Daily record counts based on {dt_col}."
                })
    
    return _to_jsonable(charts)


def _generate_insights(
    dataset_overview: Dict[str, Any],
    data_quality: Dict[str, Any],
    statistics: Dict[str, Any],
    openai_api_key: str,
    model: str = "gpt-4o-mini"
) -> Dict[str, Any]:
    """Generate AI-powered insights using LLM."""
    try:
        llm = ChatOpenAI(
            model=model,
            temperature=0.0,
            timeout=60,
            max_retries=2,
            openai_api_key=openai_api_key,
            model_kwargs={"response_format": {"type": "json_object"}},
        )
        
        # Create compact summary for LLM
        compact = {
            "dataset_overview": {
                "format": dataset_overview.get("format"),
                "columns": dataset_overview.get("columns", []),
                "column_types": dataset_overview.get("column_types", {}),
            },
            "data_quality": data_quality,
            "statistics": {
                "numeric": list(statistics.get("numeric", {}).items())[:30],
                "categorical": statistics.get("categorical", {}),
                "datetime": statistics.get("datetime", {}),
            },
        }
        
        system_prompt = (
            "You are an expert data analyst. Generate insights strictly from the provided EDA summary JSON.\n"
            "Rules:\n"
            "- Use ONLY the provided summary; do NOT invent values or context.\n"
            "- Output MUST be a single JSON object with EXACT keys:\n"
            '  {"key_patterns": [], "anomalies": [], "business_insights": [], "recommended_next_steps": []}\n'
            "- Each list item MUST be a concise string.\n"
            "- If evidence is insufficient, keep items general and cautious.\n"
            "- Focus on actionable insights and data quality issues.\n"
        )
        
        user_prompt = (
            "Produce insights based on the EDA summary below.\n"
            "Return ONLY valid JSON (no markdown, no extra keys).\n\n"
            f"{json.dumps(compact, ensure_ascii=False)}"
        )
        
        msg = llm.invoke([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ])
        
        content = msg.content if isinstance(msg.content, str) else ""
        insights = json.loads(content) if content.strip() else {}
        
        # Validate structure
        required_keys = ["key_patterns", "anomalies", "business_insights", "recommended_next_steps"]
        validated = {}
        for key in required_keys:
            val = insights.get(key, [])
            if not isinstance(val, list):
                val = []
            validated[key] = [str(item).strip() for item in val if isinstance(item, str) and item.strip()]
        
        return validated
    except Exception as e:
        # Return empty insights on failure
        return {
            "key_patterns": [],
            "anomalies": [f"Insight generation failed: {str(e)}"],
            "business_insights": [],
            "recommended_next_steps": ["Review data quality manually"]
        }


# =========================================================
# AGENTGRID AGENT CLASS
# =========================================================

@register_agent(EDA_AGENT_ID)
class EDAAgent(BaseAgent):
    """
    Exploratory Data Analysis Agent
    
    Performs comprehensive EDA on uploaded datasets including:
    - Data quality assessment
    - Statistical analysis
    - Correlation analysis
    - Visualizations (histograms, boxplots, heatmaps, etc.)
    - AI-generated insights
    """
    
    @property
    def name(self) -> str:
        return "EDA Agent"
    
    @property
    def description(self) -> str:
        return (
            "Production-grade Exploratory Data Analysis agent. "
            "Analyzes datasets (CSV, Excel, JSON) and generates comprehensive reports "
            "including statistics, visualizations, data quality metrics, and AI-powered insights."
        )
    
    @property
    def inputs(self) -> List[AgentInput]:
        return [
            AgentInput(
                name="file_path",
                type="string",
                description="Path to the dataset file (.csv, .xlsx, .json). Required."
            ),
            AgentInput(
                name="output_dir",
                type="string",
                description="Directory to save output files (report and charts). Optional, defaults to temp directory."
            ),
            AgentInput(
                name="openai_api_key",
                type="string",
                description="OpenAI API key for generating insights. Required."
            ),
            AgentInput(
                name="model",
                type="string",
                description="OpenAI model to use for insights (default: gpt-4o-mini). Optional."
            )
        ]
    
    @property
    def outputs(self) -> List[AgentOutput]:
        return [
            AgentOutput(
                name="report",
                type="object",
                description="Complete EDA report including overview, statistics, quality metrics, and insights."
            ),
            AgentOutput(
                name="report_path",
                type="string",
                description="Path to the saved JSON report file."
            ),
            AgentOutput(
                name="charts_directory",
                type="string",
                description="Directory containing all generated chart images."
            ),
            AgentOutput(
                name="summary",
                type="object",
                description="Quick summary of key findings."
            )
        ]
    
    def run(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute EDA analysis.
        
        Args:
            inputs: Dictionary containing:
                - file_path (str): Path to dataset file
                - output_dir (str, optional): Output directory
                - openai_api_key (str): OpenAI API key
                - model (str, optional): OpenAI model name
        
        Returns:
            Dictionary containing report, paths, and summary
        """
        # Validate inputs
        file_path = inputs.get("file_path")
        if not file_path:
            raise ValueError("file_path is required")
        
        openai_api_key = inputs.get("openai_api_key")
        if not openai_api_key:
            raise ValueError("openai_api_key is required")
        
        output_dir = inputs.get("output_dir")
        if not output_dir:
            output_dir = tempfile.mkdtemp(prefix="eda_output_")
        
        model = inputs.get("model", "gpt-4o-mini")
        
        # Convert to Path
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        # Load data
        df, file_format = _load_dataframe(file_path)
        
        # Type analysis
        type_summary = _column_type_summary(df)
        
        # Dataset overview
        preview_rows = min(5, len(df))
        sample_rows = (
            df.head(preview_rows)
            .where(pd.notna(df.head(preview_rows)), None)
            .to_dict(orient="records")
        )
        
        dataset_overview = {
            "format": file_format,
            "columns": [str(c) for c in df.columns],
            "column_types": type_summary["inferred_types"],
            "sample_rows": _to_jsonable(sample_rows),
        }
        
        # Data quality
        data_quality = _calculate_data_quality(df, type_summary)
        
        # Statistics
        statistics = _generate_statistics(df, type_summary)
        
        # Visualizations
        charts = _generate_charts(df, type_summary, output_path)
        
        visual_analysis = {
            "charts": charts,
            "chart_storage": {
                "directory": str(output_path / "charts"),
                "note": "Charts are saved as PNG files and referenced by path."
            }
        }
        
        # AI Insights
        insights = _generate_insights(
            dataset_overview,
            data_quality,
            statistics,
            openai_api_key,
            model
        )
        
        # Build complete report
        report = {
            "dataset_overview": dataset_overview,
            "data_quality": data_quality,
            "statistics": statistics,
            "visual_analysis": visual_analysis,
            "insights": insights,
            "metadata": {
                "rows": int(df.shape[0]),
                "columns": int(df.shape[1]),
                "generated_at": _utc_now_iso(),
                "agent_version": "1.0.0-agentgrid",
            }
        }
        
        # Save report
        report_path = output_path / "eda_report.json"
        with report_path.open("w", encoding="utf-8") as f:
            json.dump(_to_jsonable(report), f, ensure_ascii=False, indent=2)
        
        # Create summary
        summary = {
            "total_rows": int(df.shape[0]),
            "total_columns": int(df.shape[1]),
            "missing_cells": data_quality["missing_values"]["total_missing_cells"],
            "duplicate_rows": data_quality["duplicates"]["duplicate_rows"],
            "charts_generated": len(charts),
            "insights_count": sum(len(v) for v in insights.values()),
            "key_findings": insights.get("key_patterns", [])[:3],
        }
        
        return {
            "report": report,
            "report_path": str(report_path),
            "charts_directory": str(output_path / "charts"),
            "summary": summary
        }
