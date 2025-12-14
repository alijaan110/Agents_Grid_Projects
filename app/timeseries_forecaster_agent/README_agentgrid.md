# TimeSeriesForecaster Agent (AgentGrid)

## Overview
The **TimeSeriesForecaster Agent** is a production-ready, AgentGrid-compliant time-series forecasting agent.
It analyzes historical time-series data, automatically selects an appropriate forecasting model, generates forecasts with confidence intervals, and produces insights and visualizations.

The agent supports **ARIMA, SARIMA, Prophet, and Exponential Smoothing**, with optional OpenAI-powered insights and safe rule-based fallbacks.

---

## Files

- `timeseries_forecaster_agentgrid.py` — Agent implementation
- `requirements_agentgrid.txt` — Required dependencies
- `README_agentgrid.md` — Running and integration guide (this file)

---

## Agent UUID

Each AgentGrid agent must have a stable UUID.

Example:
```python
TIMESERIES_FORECASTER_ID = "3f7c9c4a-8c3e-4e9a-9e7f-1b6b2d5a9a21"
```

⚠️ **Do not regenerate this UUID after publishing.**

---

## Inputs

| Name | Type | Required | Description |
|---|---|---|---|
| file_data | string | Yes | Base64-encoded CSV / XLSX / JSON |
| file_format | string | Yes | csv, xlsx, or json |
| date_column | string | No | Date column name (auto-detected if omitted) |
| value_column | string | No | Value column to forecast (auto-detected if omitted) |
| forecast_horizon | integer | No | Number of future periods (default: 30) |
| openai_api_key | string | Yes | OpenAI API key (used for insights only) |

---

## Outputs

| Name | Description |
|---|---|
| data_profile | Dataset statistics and metadata |
| analysis_results | Trend, seasonality, stationarity |
| model_info | Selected model and parameters |
| validation_metrics | MAE, RMSE, MAPE |
| forecast_data | Forecast values and summary |
| insights | Pattern insights and recommendations |
| visualizations | Base64-encoded PNG plots |
| errors | Fatal errors (empty on success) |
| warnings | Non-fatal warnings |

---

## Running the Agent

### Example (AgentGrid Runtime)

```python
agent = TimeSeriesForecasterAgent()

result = agent.run({
    "file_data": "<BASE64_DATA>",
    "file_format": "csv",
    "forecast_horizon": 30,
    "openai_api_key": "<OPENAI_API_KEY>"
})
```

---

## Testing in Google Colab

The agent can be tested without an AgentGrid backend using mock classes.

A test is **successful** when:
- `errors` is empty
- Forecast rows equal the forecast horizon
- Forecast plots are generated

---

## LLM Usage and Fallbacks

- LLM is used only for model explanations and insights
- If OpenAI fails, rule-based logic is used
- Forecasting always completes even without LLM access

---

## Integration Checklist

Before publishing:

- [ ] UUID fixed and committed
- [ ] Agent runs successfully in Colab
- [ ] Forecast horizon respected
- [ ] No fatal errors returned
- [ ] requirements_agentgrid.txt frozen

---

## Status

✅ AgentGrid-Compliant  
✅ Colab-Tested  
✅ Production-Ready
