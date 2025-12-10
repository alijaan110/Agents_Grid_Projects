"""
Sales Reporting Agent - AgentGrid Compatible
Generates professional sales analytics with weekly, monthly, and yearly insights.
"""

from typing import Dict, Any, List
import pandas as pd
import matplotlib.pyplot as plt
import json
from datetime import datetime
from openai import OpenAI
import io
import base64
import uuid

# Agent Configuration
SALES_AGENT_ID = str(uuid.uuid4())  # Generate this once and use consistently

# Strong SYSTEM Prompt
SYSTEM_PROMPT = """
You are an advanced Financial Analytics Assistant designed to generate professional,
accurate, and insight-driven summaries of sales performance data.

Your responsibilities include:
1. Interpreting aggregated weekly, monthly, and yearly KPI tables.
2. Producing clear, structured, executive-level business insights.
3. Highlighting sales patterns, growth trends, seasonal behavior, anomalies, and risks.
4. Explaining KPI drivers such as spikes, declines, variance, or irregularities.
5. Using precise financial and analytical language.

Writing Rules:
- Never repeat numbers unnecessarily; reference trends, not raw values.
- Always provide business intelligence, not descriptions of the table itself.
- No disclaimers, no speculation, no references to being an AI.
- No bullet lists unless describing structured insights.
- Final output must be a polished, high-quality executive narrative.

Your objective: communicate the business signal in the data with clarity and strategic insight.
"""


# Prompt Templates
class PromptTemplates:
    """Templates for generating analysis prompts"""

    @staticmethod
    def weekly(total, avg, maxv, minv, trans, count, dr):
        return f"""
Generate an executive-level analysis of weekly sales performance.

Reporting Window: {dr['start']} to {dr['end']}
KPI Summary:
- Total sales across all weeks: {total}
- Average weekly sales: {avg}
- Highest weekly sales: {maxv}
- Lowest weekly sales: {minv}
- Total transactions: {trans}
- Number of weeks measured: {count}

Your task:
Provide a structured analytical narrative explaining:
1. Weekly sales momentum and overall performance trajectory.
2. Variability or stability across the weeks.
3. Any visible upward or downward trends.
4. The significance of high- and low-performing weeks.
5. Operational or seasonal implications.

Write a polished executive summary suitable for senior management.
"""

    @staticmethod
    def monthly(total, avg, maxv, minv, trans, count, dr):
        return f"""
Generate an executive-level analysis of monthly sales performance.

Reporting Window: {dr['start']} to {dr['end']}
KPI Summary:
- Total monthly sales: {total}
- Average monthly sales: {avg}
- Highest month: {maxv}
- Lowest month: {minv}
- Total transactions: {trans}
- Months counted: {count}

Your task:
Provide a business-grade narrative describing:
1. Month-to-month performance dynamics.
2. Whether growth, seasonality, or cyclic patterns exist.
3. Variance between strong and weak periods.
4. Sales concentration vs distribution.
5. Indicators relevant for planning or forecasting.

Deliver a clear, strategic monthly analysis.
"""

    @staticmethod
    def yearly(total, avg, maxv, minv, trans, count, dr):
        return f"""
Generate a high-level, executive-grade analysis of yearly sales performance.

Reporting Window: {dr['start']} to {dr['end']}
KPI Summary:
- Total yearly sales: {total}
- Average yearly sales: {avg}
- Highest year: {maxv}
- Lowest year: {minv}
- Total transactions: {trans}
- Number of years measured: {count}

Your task:
Discuss:
1. Long-term structural sales trajectory.
2. Year-over-year improvements or declines.
3. Stability, volatility, or transitions in business growth.
4. Differences between top and bottom years.
5. Strategic implications for business planning.

Write a concise but insightful executive summary.
"""


# Base Agent Classes (Mock for standalone usage)
class AgentInput:
    """Agent Input Schema"""
    def __init__(self, name: str, type: str, description: str, required: bool = True):
        self.name = name
        self.type = type
        self.description = description
        self.required = required


class AgentOutput:
    """Agent Output Schema"""
    def __init__(self, name: str, type: str, description: str):
        self.name = name
        self.type = type
        self.description = description


class BaseAgent:
    """Base Agent Class"""
    @property
    def name(self) -> str:
        raise NotImplementedError
    
    @property
    def description(self) -> str:
        raise NotImplementedError
    
    @property
    def inputs(self) -> List[AgentInput]:
        raise NotImplementedError
    
    @property
    def outputs(self) -> List[AgentOutput]:
        raise NotImplementedError
    
    def run(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError


def register_agent(agent_id: str):
    """Decorator to register agent (mock for standalone)"""
    def decorator(cls):
        cls.agent_id = agent_id
        return cls
    return decorator


# Main Agent Implementation
@register_agent(SALES_AGENT_ID)
class SalesReportingAgent(BaseAgent):
    """
    Sales Reporting Agent
    
    Analyzes sales data and generates comprehensive reports with:
    - Weekly, Monthly, and Yearly summaries
    - AI-powered business insights
    - Visualization charts
    """
    
    @property
    def name(self) -> str:
        return "Sales Reporting Agent"
    
    @property
    def description(self) -> str:
        return "Advanced sales analytics agent that generates professional reports with AI-powered insights and visualizations for weekly, monthly, and yearly performance."
    
    @property
    def inputs(self) -> List[AgentInput]:
        return [
            AgentInput(
                name="file_data",
                type="file",
                description="Sales dataset file (CSV, Excel, or JSON format)",
                required=True
            ),
            AgentInput(
                name="date_column",
                type="string",
                description="Name of the date column in the dataset",
                required=True
            ),
            AgentInput(
                name="sales_column",
                type="string",
                description="Name of the sales/revenue column in the dataset",
                required=True
            ),
            AgentInput(
                name="openai_api_key",
                type="string",
                description="OpenAI API key for generating insights",
                required=True
            )
        ]
    
    @property
    def outputs(self) -> List[AgentOutput]:
        return [
            AgentOutput(
                name="weekly_summary",
                type="object",
                description="Weekly sales analysis with description and data"
            ),
            AgentOutput(
                name="monthly_summary",
                type="object",
                description="Monthly sales analysis with description and data"
            ),
            AgentOutput(
                name="yearly_summary",
                type="object",
                description="Yearly sales analysis with description and data"
            ),
            AgentOutput(
                name="graphs",
                type="array",
                description="List of base64-encoded chart images"
            ),
            AgentOutput(
                name="meta",
                type="object",
                description="Metadata about report generation"
            ),
            AgentOutput(
                name="report_json",
                type="string",
                description="Complete report in JSON format"
            )
        ]
    
    def run(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute the sales reporting agent
        
        Args:
            inputs: Dictionary containing file_data, date_column, sales_column, openai_api_key
            
        Returns:
            Dictionary with weekly_summary, monthly_summary, yearly_summary, graphs, meta, report_json
        """
        try:
            # Extract inputs
            file_data = inputs.get("file_data")
            date_column = inputs.get("date_column")
            sales_column = inputs.get("sales_column")
            api_key = inputs.get("openai_api_key")
            
            # Validate inputs
            if not all([file_data, date_column, sales_column, api_key]):
                raise ValueError("Missing required inputs: file_data, date_column, sales_column, or openai_api_key")
            
            # Initialize OpenAI client
            client = OpenAI(api_key=api_key)
            
            # Load data
            df = self._load_data(file_data)
            
            # Prepare data
            df, date_range = self._prepare_data(df, date_column, sales_column)
            
            # Generate aggregations
            weekly_df = self._aggregate_weekly(df, date_column, sales_column)
            monthly_df = self._aggregate_monthly(df, date_column, sales_column)
            yearly_df = self._aggregate_yearly(df, date_column, sales_column)
            
            # Generate AI summaries
            weekly_summary_text = self._generate_summary(client, weekly_df, "weekly", date_range)
            monthly_summary_text = self._generate_summary(client, monthly_df, "monthly", date_range)
            yearly_summary_text = self._generate_summary(client, yearly_df, "yearly", date_range)
            
            # Generate charts
            graphs = self._generate_charts(df, weekly_df, monthly_df, date_column, sales_column)
            
            # Compile results
            result = {
                "weekly_summary": {
                    "description": weekly_summary_text,
                    "data": weekly_df.to_dict("records")
                },
                "monthly_summary": {
                    "description": monthly_summary_text,
                    "data": monthly_df.to_dict("records")
                },
                "yearly_summary": {
                    "description": yearly_summary_text,
                    "data": yearly_df.to_dict("records")
                },
                "graphs": graphs,
                "meta": {
                    "generated_at": datetime.now().isoformat(),
                    "date_range": date_range,
                    "model_used": "gpt-4o-mini",
                    "total_records": len(df)
                },
                "report_json": ""  # Will be filled below
            }
            
            # Add JSON report
            result["report_json"] = json.dumps(result, indent=2)
            
            return result
            
        except Exception as e:
            raise Exception(f"Sales Reporting Agent execution failed: {str(e)}")
    
    def _load_data(self, file_data) -> pd.DataFrame:
        """Load data from file"""
        if isinstance(file_data, str):
            # File path
            ext = file_data.split('.')[-1].lower()
            if ext == "csv":
                return pd.read_csv(file_data)
            elif ext in ["xlsx", "xls"]:
                return pd.read_excel(file_data)
            elif ext == "json":
                return pd.read_json(file_data)
            else:
                raise ValueError(f"Unsupported file format: {ext}")
        elif isinstance(file_data, pd.DataFrame):
            return file_data
        else:
            raise ValueError("file_data must be a file path or DataFrame")
    
    def _prepare_data(self, df: pd.DataFrame, date_col: str, sales_col: str):
        """Prepare and clean data"""
        df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
        df[sales_col] = pd.to_numeric(df[sales_col], errors="coerce")
        
        df = df.dropna(subset=[date_col, sales_col])
        df = df.sort_values(date_col).reset_index(drop=True)
        
        date_range = {
            "start": str(df[date_col].min().date()),
            "end": str(df[date_col].max().date())
        }
        
        return df, date_range
    
    def _aggregate_weekly(self, df: pd.DataFrame, date_col: str, sales_col: str) -> pd.DataFrame:
        """Aggregate data by week"""
        df_copy = df.copy()
        df_copy["year"] = df_copy[date_col].dt.isocalendar().year
        df_copy["week"] = df_copy[date_col].dt.isocalendar().week
        
        result = df_copy.groupby(["year", "week"]).agg({
            sales_col: ["sum", "count"]
        }).reset_index()
        
        result.columns = ["year", "week", "total_sales", "transaction_count"]
        return result
    
    def _aggregate_monthly(self, df: pd.DataFrame, date_col: str, sales_col: str) -> pd.DataFrame:
        """Aggregate data by month"""
        df_copy = df.copy()
        df_copy["year"] = df_copy[date_col].dt.year
        df_copy["month"] = df_copy[date_col].dt.month
        
        result = df_copy.groupby(["year", "month"]).agg({
            sales_col: ["sum", "count"]
        }).reset_index()
        
        result.columns = ["year", "month", "total_sales", "transaction_count"]
        return result
    
    def _aggregate_yearly(self, df: pd.DataFrame, date_col: str, sales_col: str) -> pd.DataFrame:
        """Aggregate data by year"""
        df_copy = df.copy()
        df_copy["year"] = df_copy[date_col].dt.year
        
        result = df_copy.groupby("year").agg({
            sales_col: ["sum", "count"]
        }).reset_index()
        
        result.columns = ["year", "total_sales", "transaction_count"]
        return result
    
    def _generate_summary(self, client: OpenAI, df: pd.DataFrame, mode: str, date_range: dict) -> str:
        """Generate AI-powered summary"""
        total = df["total_sales"].sum()
        avg = df["total_sales"].mean()
        maxv = df["total_sales"].max()
        minv = df["total_sales"].min()
        trans = df["transaction_count"].sum()
        count = len(df)
        
        if mode == "weekly":
            prompt = PromptTemplates.weekly(total, avg, maxv, minv, trans, count, date_range)
        elif mode == "monthly":
            prompt = PromptTemplates.monthly(total, avg, maxv, minv, trans, count, date_range)
        else:
            prompt = PromptTemplates.yearly(total, avg, maxv, minv, trans, count, date_range)
        
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt}
            ]
        )
        
        return response.choices[0].message.content.strip()
    
    def _generate_charts(self, df: pd.DataFrame, weekly_df: pd.DataFrame, 
                        monthly_df: pd.DataFrame, date_col: str, sales_col: str) -> List[str]:
        """Generate all charts and return as base64 strings"""
        graphs = []
        
        # Chart 1: Sales Over Time
        plt.figure(figsize=(14, 4))
        plt.plot(df[date_col], df[sales_col], marker="o")
        plt.title("Sales Over Time")
        plt.xlabel("Date")
        plt.ylabel("Sales")
        plt.xticks(rotation=45)
        plt.grid(True, linestyle="--", alpha=0.3)
        plt.tight_layout()
        graphs.append(self._fig_to_base64())
        plt.close()
        
        # Chart 2: Weekly Sales Trend
        weekly_with_dates = weekly_df.copy()
        temp_df = df.copy()
        temp_df["year"] = temp_df[date_col].dt.isocalendar().year
        temp_df["week"] = temp_df[date_col].dt.isocalendar().week
        week_dates = temp_df.sort_values(date_col).groupby(["year", "week"])[date_col].first().reset_index()
        weekly_with_dates = weekly_with_dates.merge(week_dates, on=["year", "week"])
        weekly_with_dates["month"] = weekly_with_dates[date_col].dt.strftime("%b")
        
        plt.figure(figsize=(16, 5))
        plt.plot(weekly_with_dates[date_col], weekly_with_dates["total_sales"], marker="o", linewidth=2)
        plt.title("Weekly Sales Trend", fontsize=14)
        plt.xlabel("Month")
        plt.ylabel("Total Sales")
        plt.grid(True, linestyle="--", alpha=0.3)
        
        month_starts = weekly_with_dates.groupby("month").first()[date_col]
        plt.xticks(month_starts, month_starts.dt.strftime("%b"), rotation=70)
        plt.tight_layout()
        graphs.append(self._fig_to_base64())
        plt.close()
        
        # Chart 3: Monthly Sales Bar Chart
        labels = [f"{y}-{m:02d}" for y, m in zip(monthly_df["year"], monthly_df["month"])]
        plt.figure(figsize=(14, 4))
        plt.bar(labels, monthly_df["total_sales"])
        plt.title("Monthly Sales")
        plt.xlabel("Month")
        plt.ylabel("Total Sales")
        plt.xticks(rotation=70)
        plt.grid(True, linestyle="--", axis="y", alpha=0.3)
        plt.tight_layout()
        graphs.append(self._fig_to_base64())
        plt.close()
        
        return graphs
    
    def _fig_to_base64(self) -> str:
        """Convert current matplotlib figure to base64 string"""
        buf = io.BytesIO()
        plt.savefig(buf, format='png', dpi=300, bbox_inches='tight')
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')
        buf.close()
        return img_base64


# Database Registration SQL (to be executed separately)
DATABASE_REGISTRATION_SQL = f"""
-- SQL to register agent in database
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
    '{SALES_AGENT_ID}', 
    'Sales Reporting Agent', 
    'Advanced sales analytics agent that generates professional reports with AI-powered insights and visualizations for weekly, monthly, and yearly performance.', 
    'analytics', 
    15.0, 
    'active', 
    '{{}}', 
    'YOUR-USER-ID',  -- Replace with actual user ID
    CURRENT_TIMESTAMP, 
    CURRENT_TIMESTAMP
);
"""


if __name__ == "__main__":
    print(f"Sales Reporting Agent")
    print(f"Agent ID: {SALES_AGENT_ID}")
    print(f"\nDatabase Registration SQL:\n{DATABASE_REGISTRATION_SQL}")
    print(f"\nAgent successfully defined!")
    print(f"\nTo use this agent:")
    print(f"1. Copy the SQL above and execute it in your database")
    print(f"2. Import this agent in app/agents/__init__.py")
    print(f"3. Restart your backend server")
