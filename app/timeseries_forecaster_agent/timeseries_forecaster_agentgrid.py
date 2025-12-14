"""
TimeSeriesForecaster Agent - AgentGrid Compliant
A production-grade LangGraph-based agent for automated time-series forecasting.

Compatible with AgentGrid backend architecture.
"""

import os
import sys
import json
import base64
import io
import logging
import warnings
import pickle
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple
from pathlib import Path

import pandas as pd
import numpy as np
import matplotlib

matplotlib.use("Agg")  # Use non-interactive backend
import matplotlib.pyplot as plt
import seaborn as sns
from statsmodels.tsa.stattools import adfuller, kpss
from statsmodels.tsa.seasonal import seasonal_decompose
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.statespace.sarimax import SARIMAX
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from prophet import Prophet
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    mean_absolute_percentage_error,
)

from langgraph.graph import StateGraph, END
from typing_extensions import TypedDict

# Import AgentGrid base classes
from app.agents.base import BaseAgent, AgentInput, AgentOutput
from app.agents.registry import register_agent

# Suppress warnings
warnings.filterwarnings("ignore")
plt.style.use("seaborn-v0_8-darkgrid")

# ============================================================================
# AGENT CONFIGURATION
# ============================================================================

TIMESERIES_FORECASTER_ID = "ts-forecaster-uuid-12345"  # Replace with actual UUID

CONFIG = {
    "min_observations": 50,
    "max_missing_pct": 0.5,
    "train_test_split": 0.8,
    "max_model_retries": 3,
    "confidence_levels": [80, 95],
    "default_horizon": 30,
    "openai_model": "gpt-4o-mini",
    "temperature": 0.7,
    "max_tokens": 2000,
    "max_retry_attempts": 3,
    "figure_size": (14, 8),
    "dpi": 100,
}

# ============================================================================
# LOGGING CONFIGURATION
# ============================================================================

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# ============================================================================
# CUSTOM EXCEPTIONS
# ============================================================================


class TimeSeriesError(Exception):
    """Base exception for time series operations"""

    pass


class DataValidationError(TimeSeriesError):
    """Exception raised for data validation errors"""

    pass


class ModelTrainingError(TimeSeriesError):
    """Exception raised for model training errors"""

    pass


# ============================================================================
# STATE DEFINITION
# ============================================================================


class TimeSeriesState(TypedDict):
    """State for time-series forecasting workflow"""

    # Input
    file_data: str  # Base64 encoded file
    file_format: str  # csv, xlsx, json
    date_column: Optional[str]
    value_column: Optional[str]
    forecast_horizon: int
    openai_api_key: str

    # Data
    raw_data: Optional[pd.Series]
    frequency: Optional[str]

    # Analysis
    data_profile: Optional[Dict]
    trend_analysis: Optional[Dict]
    seasonality_analysis: Optional[Dict]
    stationarity_test: Optional[Dict]
    decomposition: Optional[Dict]

    # Modeling
    recommended_models: Optional[List[Dict]]
    selected_model_type: Optional[str]
    model_parameters: Optional[Dict]
    train_data: Optional[pd.Series]
    test_data: Optional[pd.Series]
    trained_model: Optional[Any]

    # Evaluation
    validation_metrics: Optional[Dict]
    residual_analysis: Optional[Dict]

    # Forecasting
    forecast_values: Optional[pd.Series]
    confidence_intervals: Optional[Dict]
    forecast_dates: Optional[pd.DatetimeIndex]

    # Insights
    pattern_insights: Optional[List[str]]
    forecast_insights: Optional[List[str]]
    recommendations: Optional[List[str]]

    # Output
    plots: Optional[Dict[str, str]]
    processing_stage: str
    errors: List[str]
    warnings: List[str]
    retry_count: int


# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================


def _clear_proxy_env_for_openai():
    """
    Colab environments sometimes set proxy env vars.
    Some OpenAI/http client combinations can error if proxies are auto-detected.
    We clear them to avoid passing unsupported proxy kwargs into HTTP clients.
    """
    for k in [
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "http_proxy",
        "https_proxy",
        "ALL_PROXY",
        "all_proxy",
        "NO_PROXY",
        "no_proxy",
    ]:
        os.environ.pop(k, None)


def get_openai_client(api_key: str):
    """Get OpenAI client with API key (defensive against proxy/env issues)."""
    _clear_proxy_env_for_openai()
    from openai import OpenAI

    return OpenAI(api_key=api_key)


def decode_base64_file(base64_data: str, file_format: str) -> pd.DataFrame:
    """
    Decode base64 file data and load into DataFrame.
    """
    try:
        # Remove data URI prefix if present
        if "," in base64_data:
            base64_data = base64_data.split(",")[1]

        # Decode base64
        file_bytes = base64.b64decode(base64_data)
        file_buffer = io.BytesIO(file_bytes)

        # Load based on format
        if file_format.lower() == "csv":
            df = pd.read_csv(file_buffer)
        elif file_format.lower() in ["xlsx", "xls"]:
            df = pd.read_excel(file_buffer, sheet_name=0)
        elif file_format.lower() == "json":
            df = pd.read_json(file_buffer)
        else:
            raise DataValidationError(f"Unsupported file format: {file_format}")

        if df.empty:
            raise DataValidationError("Decoded file is empty")

        logger.info(f"Successfully decoded {file_format} file with {len(df)} rows")
        return df

    except Exception as e:
        logger.error(f"Error decoding file: {str(e)}")
        raise DataValidationError(f"Failed to decode file: {str(e)}")


def call_llm_structured(
    api_key: str,
    system_prompt: str,
    user_prompt: str,
    response_format: Optional[Dict] = None,
) -> Dict:
    """
    Call OpenAI API with structured output.

    FIX: Never raise hard errors here.
    If OpenAI/http client fails, return {} so the workflow can safely fallback.
    """
    try:
        client = get_openai_client(api_key)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        if response_format:
            response = client.chat.completions.create(
                model=CONFIG["openai_model"],
                messages=messages,
                temperature=CONFIG["temperature"],
                max_tokens=CONFIG["max_tokens"],
                response_format={"type": "json_object"},
            )
        else:
            response = client.chat.completions.create(
                model=CONFIG["openai_model"],
                messages=messages,
                temperature=CONFIG["temperature"],
                max_tokens=CONFIG["max_tokens"],
            )

        content = response.choices[0].message.content

        if response_format:
            return json.loads(content)
        else:
            return {"content": content}

    except Exception as e:
        logger.warning(f"LLM call failed, returning empty structured result: {e}")
        return {}


# ============================================================================
# TIME SERIES ANALYSIS FUNCTIONS
# ============================================================================


def detect_trend(series: pd.Series) -> Dict:
    """Detect trend in time series"""
    try:
        x = np.arange(len(series))
        y = series.values

        mask = ~np.isnan(y)
        x_clean = x[mask]
        y_clean = y[mask]

        if len(x_clean) < 2:
            return {"trend_detected": False, "trend_strength": 0}

        coefficients = np.polyfit(x_clean, y_clean, 1)
        slope = coefficients[0]

        y_pred = np.polyval(coefficients, x_clean)
        ss_res = np.sum((y_clean - y_pred) ** 2)
        ss_tot = np.sum((y_clean - np.mean(y_clean)) ** 2)
        r_squared = 1 - (ss_res / ss_tot) if ss_tot != 0 else 0

        trend_type = (
            "increasing" if slope > 0 else "decreasing" if slope < 0 else "flat"
        )

        return {
            "trend_detected": abs(slope) > 0.01,
            "trend_type": trend_type,
            "slope": float(slope),
            "trend_strength": float(r_squared),
        }

    except Exception as e:
        logger.error(f"Trend detection failed: {e}")
        return {"trend_detected": False, "trend_strength": 0}


def detect_seasonality(series: pd.Series, frequency: int = None) -> Dict:
    """Detect seasonality patterns"""
    try:
        if frequency is None:
            if len(series) >= 730:
                frequency = 365
            elif len(series) >= 60:
                frequency = 7
            else:
                return {"seasonality_detected": False}

        if len(series) < 2 * frequency:
            return {"seasonality_detected": False}

        series_clean = series.dropna()
        if len(series_clean) < frequency + 1:
            return {"seasonality_detected": False}

        autocorr = series_clean.autocorr(lag=frequency)
        seasonality_detected = abs(autocorr) > 0.3

        return {
            "seasonality_detected": seasonality_detected,
            "frequency": frequency,
            "autocorr": float(autocorr) if not np.isnan(autocorr) else 0.0,
            "strength": abs(float(autocorr)) if not np.isnan(autocorr) else 0.0,
        }

    except Exception as e:
        logger.error(f"Seasonality detection failed: {e}")
        return {"seasonality_detected": False}


def test_stationarity(series: pd.Series) -> Dict:
    """Test time series for stationarity using ADF and KPSS tests"""
    try:
        series_clean = series.dropna()

        if len(series_clean) < 10:
            return {"is_stationary": False, "confidence": "low"}

        adf_result = adfuller(series_clean, autolag="AIC")

        try:
            kpss_result = kpss(series_clean, regression="c", nlags="auto")
            kpss_p_value = kpss_result[1]
        except Exception:
            kpss_p_value = None

        adf_statistic = adf_result[0]
        adf_p_value = adf_result[1]
        adf_critical_values = adf_result[4]

        is_stationary = adf_p_value < 0.05

        if kpss_p_value is not None:
            is_stationary = is_stationary and kpss_p_value > 0.05

        return {
            "is_stationary": is_stationary,
            "adf_statistic": float(adf_statistic),
            "adf_p_value": float(adf_p_value),
            "adf_critical_values": {k: float(v) for k, v in adf_critical_values.items()},
            "kpss_p_value": float(kpss_p_value) if kpss_p_value else None,
            "confidence": "high" if adf_p_value < 0.01 else "medium",
        }

    except Exception as e:
        logger.error(f"Stationarity test failed: {e}")
        return {"is_stationary": False, "confidence": "low"}


def decompose_series(series: pd.Series, frequency: int = None) -> Dict:
    """Decompose time series into trend, seasonal, and residual components"""
    try:
        if frequency is None:
            frequency = 7 if len(series) < 730 else 365

        if len(series) < 2 * frequency:
            return {"decomposition_successful": False}

        decomposition = seasonal_decompose(
            series.dropna(), model="additive", period=frequency, extrapolate_trend="freq"
        )

        return {
            "decomposition_successful": True,
            "trend": decomposition.trend,
            "seasonal": decomposition.seasonal,
            "residual": decomposition.resid,
            "frequency": frequency,
        }

    except Exception as e:
        logger.error(f"Decomposition failed: {e}")
        return {"decomposition_successful": False}


def detect_outliers(series: pd.Series) -> Dict:
    """Detect outliers using IQR method"""
    try:
        Q1 = series.quantile(0.25)
        Q3 = series.quantile(0.75)
        IQR = Q3 - Q1

        lower_bound = Q1 - 1.5 * IQR
        upper_bound = Q3 + 1.5 * IQR

        outliers = (series < lower_bound) | (series > upper_bound)
        outlier_count = outliers.sum()
        outlier_pct = (outlier_count / len(series)) * 100

        return {
            "outlier_count": int(outlier_count),
            "outlier_pct": float(outlier_pct),
            "outlier_indices": outliers[outliers].index.tolist(),
        }

    except Exception as e:
        logger.error(f"Outlier detection failed: {e}")
        return {"outlier_count": 0, "outlier_pct": 0.0}


def find_optimal_arima_params(series: pd.Series, seasonal: bool = False) -> Tuple:
    """Find optimal ARIMA parameters using grid search"""
    try:
        best_aic = float("inf")
        best_params = (1, 1, 1)

        for p in range(0, 3):
            for d in range(0, 2):
                for q in range(0, 3):
                    try:
                        if seasonal:
                            model = SARIMAX(
                                series,
                                order=(p, d, q),
                                seasonal_order=(1, 1, 1, 7),
                            )
                        else:
                            model = ARIMA(series, order=(p, d, q))

                        model_fit = model.fit(disp=False)

                        if model_fit.aic < best_aic:
                            best_aic = model_fit.aic
                            best_params = (p, d, q)
                    except Exception:
                        continue

        if seasonal:
            return best_params + (1, 1, 1, 7)
        return best_params

    except Exception as e:
        logger.error(f"Parameter optimization failed: {e}")
        return (1, 1, 1) if not seasonal else (1, 1, 1, 1, 1, 1, 7)


def train_model(series: pd.Series, model_type: str, parameters: Dict) -> Any:
    """Train forecasting model"""
    try:
        if model_type == "ARIMA":
            model = ARIMA(series, order=parameters["order"])
            return model.fit()

        elif model_type == "SARIMA":
            model = SARIMAX(
                series,
                order=parameters["order"],
                seasonal_order=parameters["seasonal_order"],
            )
            return model.fit(disp=False)

        elif model_type == "Prophet":
            df = pd.DataFrame({"ds": series.index, "y": series.values})
            model = Prophet(
                yearly_seasonality=parameters.get("yearly_seasonality", True),
                weekly_seasonality=parameters.get("weekly_seasonality", True),
                daily_seasonality=parameters.get("daily_seasonality", False),
            )
            model.fit(df)
            return model

        elif model_type == "ExponentialSmoothing":
            model = ExponentialSmoothing(
                series,
                seasonal_periods=parameters.get("seasonal_periods", 7),
                trend=parameters.get("trend"),
                seasonal=parameters.get("seasonal"),
            )
            return model.fit()

        else:
            raise ModelTrainingError(f"Unsupported model type: {model_type}")

    except Exception as e:
        logger.error(f"Model training failed: {e}")
        raise ModelTrainingError(f"Failed to train {model_type}: {str(e)}")


def evaluate_model(model: Any, test_data: pd.Series, model_type: str) -> Dict:
    """Evaluate model on test data"""
    try:
        if model_type == "Prophet":
            future = pd.DataFrame({"ds": test_data.index})
            forecast = model.predict(future)
            predictions = forecast["yhat"].values
        else:
            predictions = model.forecast(steps=len(test_data))

        mae = mean_absolute_error(test_data, predictions)
        rmse = np.sqrt(mean_squared_error(test_data, predictions))
        mape = mean_absolute_percentage_error(test_data, predictions) * 100

        return {
            "mae": float(mae),
            "rmse": float(rmse),
            "mape": float(mape),
            "predictions": predictions,
        }

    except Exception as e:
        logger.error(f"Model evaluation failed: {e}")
        return {"mae": None, "rmse": None, "mape": None}


def generate_forecast(model: Any, horizon: int, model_type: str, frequency: str) -> Tuple:
    """Generate forecasts"""
    try:
        if model_type == "Prophet":
            future = model.make_future_dataframe(periods=horizon, freq=frequency)
            forecast = model.predict(future)

            forecast_values = forecast["yhat"].iloc[-horizon:]
            lower_95 = forecast["yhat_lower"].iloc[-horizon:]
            upper_95 = forecast["yhat_upper"].iloc[-horizon:]

            return forecast_values, lower_95, upper_95

        else:
            forecast_result = model.forecast(steps=horizon)

            if hasattr(forecast_result, "predicted_mean"):
                forecast_values = forecast_result.predicted_mean
                conf_int = forecast_result.conf_int(alpha=0.05)
                lower_95 = conf_int.iloc[:, 0]
                upper_95 = conf_int.iloc[:, 1]
            else:
                forecast_values = forecast_result
                std_err = np.std(forecast_values) * 0.1
                lower_95 = forecast_values - 1.96 * std_err
                upper_95 = forecast_values + 1.96 * std_err

            return forecast_values, lower_95, upper_95

    except Exception as e:
        logger.error(f"Forecast generation failed: {e}")
        raise TimeSeriesError(f"Failed to generate forecast: {str(e)}")


def encode_plot_to_base64(plt_object) -> str:
    """Convert matplotlib plot to base64 string"""
    buffer = io.BytesIO()
    plt_object.savefig(buffer, format="png", dpi=CONFIG["dpi"], bbox_inches="tight")
    buffer.seek(0)
    image_base64 = base64.b64encode(buffer.read()).decode("utf-8")
    plt.close()
    return f"data:image/png;base64,{image_base64}"


# ============================================================================
# LANGGRAPH NODES
# ============================================================================


def column_detection_node(state: TimeSeriesState) -> TimeSeriesState:
    """Detect date and value columns"""
    logger.info("Stage 1: Column Detection")

    try:
        df = decode_base64_file(state["file_data"], state["file_format"])

        # Auto-detect date column
        date_col = state.get("date_column")
        if not date_col:
            for col in df.columns:
                try:
                    pd.to_datetime(df[col])
                    date_col = col
                    break
                except Exception:
                    continue

        if not date_col:
            raise DataValidationError("No date column found")

        # Auto-detect value column
        value_col = state.get("value_column")
        if not value_col:
            numeric_cols = df.select_dtypes(include=[np.number]).columns
            if len(numeric_cols) == 0:
                raise DataValidationError("No numeric column found")
            value_col = numeric_cols[0]

        state["date_column"] = date_col
        state["value_column"] = value_col
        state["raw_data"] = df
        state["processing_stage"] = "columns_detected"

        logger.info(f"✓ Date column: {date_col}")
        logger.info(f"✓ Value column: {value_col}")

    except Exception as e:
        state["errors"].append(f"Column detection failed: {str(e)}")
        logger.error(f"✗ Column detection failed: {e}")

    return state


def data_validation_node(state: TimeSeriesState) -> TimeSeriesState:
    """Validate and prepare time-series data"""
    logger.info("Stage 2: Data Validation")

    try:
        df = state["raw_data"].copy()
        date_col = state["date_column"]
        value_col = state["value_column"]

        df[date_col] = pd.to_datetime(df[date_col])
        df = df.sort_values(date_col)
        df = df.set_index(date_col)

        series = df[value_col]

        if len(series) < CONFIG["min_observations"]:
            raise DataValidationError(
                f"Insufficient data: {len(series)} rows (minimum {CONFIG['min_observations']} required)"
            )

        missing_pct = series.isna().sum() / len(series)
        if missing_pct > CONFIG["max_missing_pct"]:
            raise DataValidationError(f"Too many missing values: {missing_pct:.1%}")

        freq = pd.infer_freq(series.index)
        if freq is None:
            time_diffs = series.index.to_series().diff().dropna()
            median_diff = time_diffs.median()

            if median_diff <= pd.Timedelta(days=1):
                freq = "D"
            elif median_diff <= pd.Timedelta(days=7):
                freq = "W"
            else:
                freq = "MS"

        state["frequency"] = freq
        state["raw_data"] = series
        state["processing_stage"] = "data_validated"

        state["data_profile"] = {
            "total_observations": len(series),
            "date_range": {"start": str(series.index.min()), "end": str(series.index.max())},
            "missing_values": int(series.isna().sum()),
            "missing_pct": float(missing_pct * 100),
            "frequency": freq,
            "statistics": {
                "mean": float(series.mean()),
                "median": float(series.median()),
                "std": float(series.std()),
                "min": float(series.min()),
                "max": float(series.max()),
            },
        }

        logger.info(f"✓ Data validated: {len(series)} observations")

    except Exception as e:
        state["errors"].append(f"Data validation failed: {str(e)}")
        logger.error(f"✗ Data validation failed: {e}")

    return state


def exploratory_analysis_node(state: TimeSeriesState) -> TimeSeriesState:
    """Perform exploratory time-series analysis"""
    logger.info("Stage 3: Exploratory Analysis")

    try:
        series = state["raw_data"]

        trend_info = detect_trend(series)
        state["trend_analysis"] = trend_info

        freq_map = {"D": 7, "W": 52, "MS": 12, "M": 12}
        frequency = freq_map.get(state["frequency"], 7)

        seasonality_info = detect_seasonality(series, frequency)
        state["seasonality_analysis"] = seasonality_info

        outlier_info = detect_outliers(series)

        state["processing_stage"] = "exploratory_complete"

        logger.info(f"✓ Trend detected: {trend_info.get('trend_detected', False)}")
        logger.info(f"✓ Seasonality detected: {seasonality_info.get('seasonality_detected', False)}")
        logger.info(f"✓ Outliers: {outlier_info['outlier_count']}")

    except Exception as e:
        state["errors"].append(f"Exploratory analysis failed: {str(e)}")
        logger.error(f"✗ Exploratory analysis failed: {e}")

    return state


def stationarity_test_node(state: TimeSeriesState) -> TimeSeriesState:
    """Test for stationarity and perform decomposition"""
    logger.info("Stage 4: Stationarity Testing")

    try:
        series = state["raw_data"]

        stationarity_result = test_stationarity(series)
        state["stationarity_test"] = stationarity_result

        freq_map = {"D": 7, "W": 52, "MS": 12, "M": 12}
        frequency = freq_map.get(state["frequency"], 7)

        decomp_result = decompose_series(series, frequency)
        state["decomposition"] = decomp_result

        state["processing_stage"] = "stationarity_tested"

        logger.info(f"✓ Stationarity: {stationarity_result['is_stationary']}")

    except Exception as e:
        state["errors"].append(f"Stationarity testing failed: {str(e)}")
        logger.error(f"✗ Stationarity testing failed: {e}")

    return state


def model_recommendation_node(state: TimeSeriesState) -> TimeSeriesState:
    """Use LLM to recommend forecasting models"""
    logger.info("Stage 5: Model Recommendation")

    try:
        analysis_summary = {
            "data_profile": state["data_profile"],
            "trend": state["trend_analysis"],
            "seasonality": state["seasonality_analysis"],
            "stationarity": {
                "is_stationary": state["stationarity_test"]["is_stationary"],
                "adf_p_value": state["stationarity_test"].get("adf_p_value"),
            },
        }

        system_prompt = """You are an expert time-series forecasting analyst.
Based on the data characteristics, recommend the most appropriate forecasting models.

Available models:
- ARIMA: For stationary or differenced data without strong seasonality
- SARIMA: For data with seasonal patterns
- Prophet: For data with multiple seasonalities and holidays
- ExponentialSmoothing: For data with trend and/or seasonality

Return your response as a JSON object with this structure:
{
    "recommended_models": [
        {
            "model_type": "model_name",
            "priority": 1,
            "reasoning": "why this model is suitable",
            "expected_performance": "high|medium|low"
        }
    ],
    "primary_recommendation": "model_name"
}"""

        user_prompt = f"""Analyze this time-series data and recommend forecasting models:

{json.dumps(analysis_summary, indent=2, default=str)}

Consider:
1. Trend presence and strength
2. Seasonality patterns
3. Stationarity
4. Data length and frequency

Recommend 2-3 models ranked by suitability. Return only valid JSON."""

        result = call_llm_structured(
            state["openai_api_key"], system_prompt, user_prompt, response_format=True
        )

        # FIX: Guard against empty/failed LLM response
        if result and "primary_recommendation" in result:
            state["recommended_models"] = result.get("recommended_models", [])
            state["selected_model_type"] = result.get("primary_recommendation")
            state["processing_stage"] = "model_recommended"
            logger.info(f"✓ Primary recommendation: {state['selected_model_type']}")
        else:
            raise ValueError("Empty/invalid LLM response")

    except Exception as e:
        logger.warning(f"LLM recommendation failed, using rule-based fallback: {e}")

        has_seasonality = state["seasonality_analysis"].get("seasonality_detected", False)
        is_stationary = state["stationarity_test"].get("is_stationary", False)

        if has_seasonality:
            model_type = "SARIMA"
        elif not is_stationary:
            model_type = "ARIMA"
        else:
            model_type = "ExponentialSmoothing"

        state["selected_model_type"] = model_type
        state["recommended_models"] = [{"model_type": model_type, "priority": 1}]
        state["processing_stage"] = "model_recommended"

        logger.info(f"✓ Fallback recommendation: {model_type}")

    return state


def model_selection_node(state: TimeSeriesState) -> TimeSeriesState:
    """Select model and determine optimal parameters"""
    logger.info("Stage 6: Model Selection & Parameter Tuning")

    try:
        model_type = state["selected_model_type"]
        series = state["raw_data"]

        parameters = {}

        if model_type == "ARIMA":
            order = find_optimal_arima_params(series, seasonal=False)
            parameters["order"] = order
            logger.info(f"✓ ARIMA parameters: {order}")

        elif model_type == "SARIMA":
            seasonal_order = find_optimal_arima_params(series, seasonal=True)
            parameters["order"] = seasonal_order[:3]
            parameters["seasonal_order"] = (
                seasonal_order[3:] if len(seasonal_order) > 3 else (0, 1, 0, 7)
            )
            logger.info(
                f"✓ SARIMA parameters: {parameters['order']} x {parameters['seasonal_order']}"
            )

        elif model_type == "Prophet":
            parameters["yearly_seasonality"] = state["seasonality_analysis"].get(
                "seasonality_detected", True
            )
            parameters["weekly_seasonality"] = True
            parameters["daily_seasonality"] = False
            logger.info("✓ Prophet parameters configured")

        elif model_type == "ExponentialSmoothing":
            freq_map = {"D": 7, "W": 52, "MS": 12, "M": 12}
            parameters["seasonal_periods"] = freq_map.get(state["frequency"], 7)
            parameters["trend"] = "add" if state["trend_analysis"].get("trend_detected") else None
            parameters["seasonal"] = (
                "add" if state["seasonality_analysis"].get("seasonality_detected") else None
            )
            logger.info("✓ ExponentialSmoothing parameters configured")

        state["model_parameters"] = parameters
        state["processing_stage"] = "model_selected"

    except Exception as e:
        state["errors"].append(f"Model selection failed: {str(e)}")
        logger.error(f"✗ Model selection failed: {e}")

    return state


def data_splitting_node(state: TimeSeriesState) -> TimeSeriesState:
    """Split data into training and testing sets"""
    logger.info("Stage 7: Data Splitting")

    try:
        series = state["raw_data"]
        split_point = int(len(series) * CONFIG["train_test_split"])

        train_data = series.iloc[:split_point]
        test_data = series.iloc[split_point:]

        state["train_data"] = train_data
        state["test_data"] = test_data
        state["processing_stage"] = "data_split"

        logger.info(f"✓ Training: {len(train_data)}, Testing: {len(test_data)}")

    except Exception as e:
        state["errors"].append(f"Data splitting failed: {str(e)}")
        logger.error(f"✗ Data splitting failed: {e}")

    return state


def model_training_node(state: TimeSeriesState) -> TimeSeriesState:
    """Train the selected model"""
    logger.info("Stage 8: Model Training")

    try:
        model = train_model(
            state["train_data"], state["selected_model_type"], state["model_parameters"]
        )

        state["trained_model"] = model
        state["processing_stage"] = "model_trained"

        logger.info(f"✓ Model trained successfully: {state['selected_model_type']}")

    except Exception as e:
        state["errors"].append(f"Model training failed: {str(e)}")
        logger.error(f"✗ Model training failed: {e}")

    return state


def model_evaluation_node(state: TimeSeriesState) -> TimeSeriesState:
    """Evaluate model on test data"""
    logger.info("Stage 9: Model Evaluation")

    try:
        metrics = evaluate_model(
            state["trained_model"], state["test_data"], state["selected_model_type"]
        )

        state["validation_metrics"] = metrics
        state["processing_stage"] = "model_evaluated"

        if metrics.get("mae") is not None:
            logger.info(
                f"✓ MAE: {metrics['mae']:.2f}, RMSE: {metrics['rmse']:.2f}, MAPE: {metrics['mape']:.2f}%"
            )
        else:
            state["warnings"].append("Model evaluation incomplete")

    except Exception as e:
        state["warnings"].append(f"Model evaluation failed: {str(e)}")
        logger.warning(f"⚠ Model evaluation failed: {e}")
        state["processing_stage"] = "model_evaluated"

    return state


def forecast_generation_node(state: TimeSeriesState) -> TimeSeriesState:
    """Generate future forecasts"""
    logger.info("Stage 10: Forecast Generation")

    try:
        horizon = state["forecast_horizon"]

        forecast_values, lower_95, upper_95 = generate_forecast(
            state["trained_model"],
            horizon,
            state["selected_model_type"],
            state["frequency"],
        )

        # Generate future dates
        last_date = state["raw_data"].index[-1]
        if state["frequency"] == "D":
            future_dates = pd.date_range(
                last_date + timedelta(days=1), periods=horizon, freq="D"
            )
        elif state["frequency"] == "W":
            future_dates = pd.date_range(
                last_date + timedelta(weeks=1), periods=horizon, freq="W"
            )
        else:
            future_dates = pd.date_range(
                last_date + timedelta(days=30), periods=horizon, freq="MS"
            )

        state["forecast_values"] = pd.Series(
            forecast_values.values if hasattr(forecast_values, "values") else forecast_values,
            index=future_dates,
        )
        state["forecast_dates"] = future_dates
        state["confidence_intervals"] = {
            "95_lower": lower_95.values if hasattr(lower_95, "values") else lower_95,
            "95_upper": upper_95.values if hasattr(upper_95, "values") else upper_95,
        }
        state["processing_stage"] = "forecast_generated"

        logger.info(f"✓ Generated {horizon} period forecast")

    except Exception as e:
        state["errors"].append(f"Forecast generation failed: {str(e)}")
        logger.error(f"✗ Forecast generation failed: {e}")

    return state


def insights_generation_node(state: TimeSeriesState) -> TimeSeriesState:
    """Generate AI insights and recommendations"""
    logger.info("Stage 11: Insights Generation")

    try:
        context = {
            "data_profile": state["data_profile"],
            "trend": state["trend_analysis"],
            "seasonality": state["seasonality_analysis"],
            "forecast_summary": {
                "mean": float(state["forecast_values"].mean()),
                "min": float(state["forecast_values"].min()),
                "max": float(state["forecast_values"].max()),
                "horizon": state["forecast_horizon"],
            },
        }

        system_prompt = """You are a data analyst expert specializing in time-series forecasting insights.
Generate actionable insights and recommendations based on the analysis.

Return a JSON object with:
{
    "pattern_insights": ["insight 1", "insight 2", "insight 3"],
    "forecast_insights": ["insight 1", "insight 2", "insight 3"],
    "recommendations": ["recommendation 1", "recommendation 2", "recommendation 3"]
}"""

        user_prompt = f"""Analyze this time-series forecast and provide insights:

{json.dumps(context, indent=2, default=str)}

Provide:
1. Pattern insights about historical data
2. Forecast insights about predicted values
3. Actionable business recommendations

Return only valid JSON."""

        result = call_llm_structured(
            state["openai_api_key"], system_prompt, user_prompt, response_format=True
        )

        # FIX: Guard against empty/failed LLM response
        if result:
            state["pattern_insights"] = result.get("pattern_insights", [])
            state["forecast_insights"] = result.get("forecast_insights", [])
            state["recommendations"] = result.get("recommendations", [])
            state["processing_stage"] = "insights_generated"
            logger.info("✓ Generated insights and recommendations")
        else:
            raise ValueError("Empty/invalid LLM insights response")

    except Exception as e:
        logger.warning(f"Insights generation failed: {e}")
        state["pattern_insights"] = ["Analysis complete"]
        state["forecast_insights"] = ["Forecast generated successfully"]
        state["recommendations"] = ["Review forecast and adjust as needed"]
        state["processing_stage"] = "insights_generated"

    return state


def visualization_node(state: TimeSeriesState) -> TimeSeriesState:
    """Create visualizations"""
    logger.info("Stage 12: Visualization")

    plots = {}

    try:
        # Forecast plot
        fig, ax = plt.subplots(figsize=CONFIG["figure_size"])

        series = state["raw_data"]
        ax.plot(series.index, series.values, label="Historical", linewidth=2)

        forecast_dates = state["forecast_dates"]
        forecast_values = state["forecast_values"]
        ax.plot(
            forecast_dates,
            forecast_values.values,
            label="Forecast",
            linewidth=2,
            linestyle="--",
        )

        ax.fill_between(
            forecast_dates,
            state["confidence_intervals"]["95_lower"],
            state["confidence_intervals"]["95_upper"],
            alpha=0.2,
            label="95% Confidence Interval",
        )

        ax.set_xlabel("Date", fontsize=12)
        ax.set_ylabel("Value", fontsize=12)
        ax.set_title("Time Series Forecast", fontsize=14, fontweight="bold")
        ax.legend(loc="best")
        ax.grid(True, alpha=0.3)
        plt.tight_layout()

        plots["forecast"] = encode_plot_to_base64(plt)
        logger.info("✓ Forecast plot created")

        # Decomposition plot
        if state.get("decomposition") and state["decomposition"].get("decomposition_successful"):
            fig, axes = plt.subplots(4, 1, figsize=(14, 10))

            decomp = state["decomposition"]
            axes[0].plot(series.index, series.values)
            axes[0].set_title("Original")
            axes[0].grid(True, alpha=0.3)

            axes[1].plot(decomp["trend"].index, decomp["trend"].values)
            axes[1].set_title("Trend")
            axes[1].grid(True, alpha=0.3)

            axes[2].plot(decomp["seasonal"].index, decomp["seasonal"].values)
            axes[2].set_title("Seasonal")
            axes[2].grid(True, alpha=0.3)

            axes[3].plot(decomp["residual"].index, decomp["residual"].values)
            axes[3].set_title("Residual")
            axes[3].grid(True, alpha=0.3)

            plt.tight_layout()
            plots["decomposition"] = encode_plot_to_base64(plt)
            logger.info("✓ Decomposition plot created")

        state["plots"] = plots
        state["processing_stage"] = "visualizations_created"

    except Exception as e:
        state["warnings"].append(f"Visualization failed: {str(e)}")
        logger.warning(f"⚠ Visualization failed: {e}")
        state["plots"] = plots
        state["processing_stage"] = "visualizations_created"

    return state


# ============================================================================
# LANGGRAPH WORKFLOW
# ============================================================================


def create_forecast_workflow() -> StateGraph:
    """Create the forecasting workflow graph"""

    workflow = StateGraph(TimeSeriesState)

    workflow.add_node("column_detection", column_detection_node)
    workflow.add_node("data_validation", data_validation_node)
    workflow.add_node("exploratory_analysis", exploratory_analysis_node)
    workflow.add_node("stationarity_test", stationarity_test_node)
    workflow.add_node("model_recommendation", model_recommendation_node)
    workflow.add_node("model_selection", model_selection_node)
    workflow.add_node("data_splitting", data_splitting_node)
    workflow.add_node("model_training", model_training_node)
    workflow.add_node("model_evaluation", model_evaluation_node)
    workflow.add_node("forecast_generation", forecast_generation_node)
    workflow.add_node("insights_generation", insights_generation_node)
    workflow.add_node("visualization", visualization_node)

    workflow.set_entry_point("column_detection")
    workflow.add_edge("column_detection", "data_validation")
    workflow.add_edge("data_validation", "exploratory_analysis")
    workflow.add_edge("exploratory_analysis", "stationarity_test")
    workflow.add_edge("stationarity_test", "model_recommendation")
    workflow.add_edge("model_recommendation", "model_selection")
    workflow.add_edge("model_selection", "data_splitting")
    workflow.add_edge("data_splitting", "model_training")
    workflow.add_edge("model_training", "model_evaluation")
    workflow.add_edge("model_evaluation", "forecast_generation")
    workflow.add_edge("forecast_generation", "insights_generation")
    workflow.add_edge("insights_generation", "visualization")
    workflow.add_edge("visualization", END)

    return workflow.compile()


# ============================================================================
# AGENTGRID AGENT CLASS
# ============================================================================


@register_agent(TIMESERIES_FORECASTER_ID)
class TimeSeriesForecasterAgent(BaseAgent):
    """
    AgentGrid-compliant Time Series Forecaster Agent.

    Analyzes time-series data and generates forecasts using LangGraph and OpenAI.
    """

    @property
    def name(self) -> str:
        return "Time Series Forecaster"

    @property
    def description(self) -> str:
        return "Advanced time-series forecasting agent using ARIMA, SARIMA, Prophet, and Exponential Smoothing models with AI-powered insights."

    @property
    def inputs(self) -> List[AgentInput]:
        return [
            AgentInput(
                name="file_data",
                type="string",
                description="Base64 encoded time-series data file (CSV, XLSX, or JSON)",
            ),
            AgentInput(
                name="file_format",
                type="string",
                description="File format: csv, xlsx, or json",
            ),
            AgentInput(
                name="date_column",
                type="string",
                description="Name of the date/timestamp column (optional, auto-detected if not provided)",
            ),
            AgentInput(
                name="value_column",
                type="string",
                description="Name of the value column to forecast (optional, auto-detected if not provided)",
            ),
            AgentInput(
                name="forecast_horizon",
                type="integer",
                description="Number of periods to forecast (default: 30)",
            ),
            AgentInput(
                name="openai_api_key",
                type="string",
                description="OpenAI API key for AI insights generation",
            ),
        ]

    @property
    def outputs(self) -> List[AgentOutput]:
        return [
            AgentOutput(
                name="data_profile",
                type="object",
                description="Statistical profile of the input data",
            ),
            AgentOutput(
                name="analysis_results",
                type="object",
                description="Trend, seasonality, and stationarity analysis results",
            ),
            AgentOutput(
                name="model_info",
                type="object",
                description="Selected model type and parameters",
            ),
            AgentOutput(
                name="validation_metrics",
                type="object",
                description="Model performance metrics (MAE, RMSE, MAPE)",
            ),
            AgentOutput(
                name="forecast_data",
                type="object",
                description="Forecast values with confidence intervals",
            ),
            AgentOutput(
                name="insights",
                type="object",
                description="AI-generated insights and recommendations",
            ),
            AgentOutput(
                name="visualizations",
                type="object",
                description="Base64-encoded forecast and decomposition plots",
            ),
            AgentOutput(
                name="errors",
                type="array",
                description="List of errors encountered during processing",
            ),
            AgentOutput(
                name="warnings",
                type="array",
                description="List of warnings from the analysis",
            ),
        ]

    def run(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute the time-series forecasting workflow.
        """
        try:
            initial_state = TimeSeriesState(
                file_data=inputs.get("file_data"),
                file_format=inputs.get("file_format", "csv").lower(),
                date_column=inputs.get("date_column"),
                value_column=inputs.get("value_column"),
                forecast_horizon=inputs.get("forecast_horizon", CONFIG["default_horizon"]),
                openai_api_key=inputs.get("openai_api_key"),
                raw_data=None,
                frequency=None,
                data_profile=None,
                trend_analysis=None,
                seasonality_analysis=None,
                stationarity_test=None,
                decomposition=None,
                recommended_models=None,
                selected_model_type=None,
                model_parameters=None,
                train_data=None,
                test_data=None,
                trained_model=None,
                validation_metrics=None,
                residual_analysis=None,
                forecast_values=None,
                confidence_intervals=None,
                forecast_dates=None,
                pattern_insights=None,
                forecast_insights=None,
                recommendations=None,
                plots=None,
                processing_stage="initialized",
                errors=[],
                warnings=[],
                retry_count=0,
            )

            if not initial_state["file_data"]:
                raise ValueError("file_data is required")
            if not initial_state["openai_api_key"]:
                raise ValueError("openai_api_key is required")

            workflow = create_forecast_workflow()
            final_state = workflow.invoke(initial_state)

            forecast_df = pd.DataFrame(
                {
                    "date": final_state["forecast_dates"].tolist()
                    if final_state.get("forecast_dates") is not None
                    else [],
                    "forecast": final_state["forecast_values"].values.tolist()
                    if final_state.get("forecast_values") is not None
                    else [],
                    "lower_95": final_state["confidence_intervals"]["95_lower"].tolist()
                    if final_state.get("confidence_intervals")
                    else [],
                    "upper_95": final_state["confidence_intervals"]["95_upper"].tolist()
                    if final_state.get("confidence_intervals")
                    else [],
                }
            )

            return {
                "data_profile": final_state.get("data_profile", {}),
                "analysis_results": {
                    "trend": final_state.get("trend_analysis", {}),
                    "seasonality": final_state.get("seasonality_analysis", {}),
                    "stationarity": final_state.get("stationarity_test", {}),
                },
                "model_info": {
                    "type": final_state.get("selected_model_type", "unknown"),
                    "parameters": final_state.get("model_parameters", {}),
                    "recommendations": final_state.get("recommended_models", []),
                },
                "validation_metrics": final_state.get("validation_metrics", {}),
                "forecast_data": {
                    # FIX: use keyword arg orient to avoid pandas signature mismatch
                    "values": forecast_df.to_dict(orient="records"),
                    "summary": {
                        "mean": float(final_state["forecast_values"].mean())
                        if final_state.get("forecast_values") is not None
                        else None,
                        "min": float(final_state["forecast_values"].min())
                        if final_state.get("forecast_values") is not None
                        else None,
                        "max": float(final_state["forecast_values"].max())
                        if final_state.get("forecast_values") is not None
                        else None,
                    },
                },
                "insights": {
                    "pattern_insights": final_state.get("pattern_insights", []),
                    "forecast_insights": final_state.get("forecast_insights", []),
                    "recommendations": final_state.get("recommendations", []),
                },
                "visualizations": final_state.get("plots", {}),
                "errors": final_state.get("errors", []),
                "warnings": final_state.get("warnings", []),
            }

        except Exception as e:
            logger.error(f"TimeSeriesForecaster execution failed: {str(e)}")
            return {
                "data_profile": {},
                "analysis_results": {},
                "model_info": {},
                "validation_metrics": {},
                "forecast_data": {"values": [], "summary": {}},
                "insights": {
                    "pattern_insights": [],
                    "forecast_insights": [],
                    "recommendations": [],
                },
                "visualizations": {},
                "errors": [str(e)],
                "warnings": [],
            }
