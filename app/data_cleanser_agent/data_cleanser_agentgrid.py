"""
DataCleanser Agent for AgentGrid
=================================
A production-grade AI-powered data cleaning agent that automatically detects and fixes
data quality issues in CSV, Excel, and JSON files.

Author: Data Engineering Team
Version: 2.0.0 (AgentGrid Compatible)
License: MIT
"""

from typing import Dict, Any, List
import pandas as pd
import numpy as np
import json
import io
import base64
from datetime import datetime
from pathlib import Path
import logging

# AgentGrid imports
from app.agents.base import BaseAgent, AgentInput, AgentOutput
from app.agents.registry import register_agent

# Optional dependencies with fallbacks
try:
    import phonenumbers
    PHONE_AVAILABLE = True
except ImportError:
    PHONE_AVAILABLE = False

try:
    from email_validator import validate_email, EmailNotValidError
    EMAIL_AVAILABLE = True
except ImportError:
    EMAIL_AVAILABLE = False

try:
    from openai import OpenAI
    import os
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

# Setup logging
logger = logging.getLogger(__name__)

# Agent UUID - Generated using: python -c "import uuid; print(uuid.uuid4())"
DATA_CLEANSER_AGENT_ID = "a7f3c2d1-8e4b-4a9c-b5d6-3f2e1a9c8b7d"


class DataCleanserConfig:
    """Configuration constants for the DataCleanser Agent"""
    
    # Missing value representations
    MISSING_VALUES = ['', ' ', 'NA', 'N/A', 'n/a', 'null', 'NULL', 'None', 
                      'NONE', 'nan', 'NaN', 'NAN', 'Unknown', 'unknown', 
                      'UNKNOWN', '-', '--', '?', 'N.A.', 'n.a.']
    
    # Numeric fill strategies
    NUMERIC_STRATEGIES = ['mean', 'median', 'mode', 'forward_fill', 'zero']
    
    # Categorical fill strategies
    CATEGORICAL_STRATEGIES = ['mode', 'unknown', 'forward_fill']
    
    # Duplicate handling strategies
    DUPLICATE_STRATEGIES = ['first', 'last', 'most_complete']
    
    # Date format standardization
    TARGET_DATE_FORMAT = '%Y-%m-%d'
    
    # Outlier detection (IQR multiplier)
    OUTLIER_IQR_MULTIPLIER = 3.0
    
    # OpenAI model
    OPENAI_MODEL = 'gpt-4o-mini'
    
    # AI System Prompt
    AI_SYSTEM_PROMPT = """You are an expert data quality analyst and data engineer specializing in data cleaning and standardization.

Your role is to:
1. Analyze data quality issues and provide intelligent recommendations
2. Suggest appropriate data type conversions based on content patterns
3. Standardize column names to be clean, consistent, and meaningful
4. Provide context-aware missing value imputation strategies
5. Explain detected anomalies and outliers with business context
6. Recommend optimal cleaning strategies based on data patterns

Guidelines:
- Be concise and actionable in your recommendations
- Consider the business context when making suggestions
- Prioritize data integrity and consistency
- Explain your reasoning clearly
- Provide specific examples when helpful
- Focus on practical, implementable solutions

Always respond in JSON format when requested for structured outputs."""


@register_agent(DATA_CLEANSER_AGENT_ID)
class DataCleanserAgent(BaseAgent):
    """
    DataCleanser Agent for AgentGrid
    
    Automatically detects and fixes data quality issues including:
    - Missing values
    - Duplicate records
    - Formatting inconsistencies
    - Data type mismatches
    - Statistical outliers
    """
    
    @property
    def name(self) -> str:
        return "DataCleanser Agent"
    
    @property
    def description(self) -> str:
        return "AI-powered data cleaning agent that automatically detects and fixes data quality issues in CSV, Excel, and JSON files. Handles missing values, duplicates, formatting inconsistencies, type mismatches, and outliers."
    
    @property
    def inputs(self) -> List[AgentInput]:
        return [
            AgentInput(
                name="file_data",
                type="string",
                description="Base64 encoded file content (CSV, Excel, or JSON format)",
                required=True
            ),
            AgentInput(
                name="file_type",
                type="string",
                description="File format: 'csv', 'xlsx', 'xls', or 'json'",
                required=True
            ),
            AgentInput(
                name="numeric_strategy",
                type="string",
                description="Strategy for numeric missing values: mean, median, mode, forward_fill, or zero (default: median)",
                required=False
            ),
            AgentInput(
                name="categorical_strategy",
                type="string",
                description="Strategy for categorical missing values: mode, unknown, or forward_fill (default: mode)",
                required=False
            ),
            AgentInput(
                name="duplicate_strategy",
                type="string",
                description="Strategy for duplicates: first, last, or most_complete (default: first)",
                required=False
            ),
            AgentInput(
                name="standardize_dates",
                type="boolean",
                description="Whether to standardize date formats to YYYY-MM-DD (default: true)",
                required=False
            ),
            AgentInput(
                name="standardize_text",
                type="boolean",
                description="Whether to standardize text case to Title Case (default: true)",
                required=False
            ),
            AgentInput(
                name="remove_outliers",
                type="boolean",
                description="Whether to handle statistical outliers (default: false)",
                required=False
            ),
            AgentInput(
                name="use_ai",
                type="boolean",
                description="Whether to use AI-powered analysis (requires OpenAI API key, default: true)",
                required=False
            )
        ]
    
    @property
    def outputs(self) -> List[AgentOutput]:
        return [
            AgentOutput(
                name="cleaned_data",
                type="string",
                description="Base64 encoded cleaned CSV file"
            ),
            AgentOutput(
                name="cleaning_report",
                type="object",
                description="Detailed cleaning report with statistics"
            ),
            AgentOutput(
                name="issues_detected",
                type="object",
                description="Summary of data quality issues found"
            ),
            AgentOutput(
                name="summary",
                type="object",
                description="High-level summary of cleaning operations"
            )
        ]
    
    def run(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute the data cleaning process.
        
        Args:
            inputs: Dictionary containing file_data, file_type, and cleaning preferences
            
        Returns:
            Dictionary containing cleaned_data, cleaning_report, issues_detected, and summary
        """
        try:
            # Extract inputs with defaults
            file_data = inputs.get("file_data")
            file_type = inputs.get("file_type", "csv").lower()
            numeric_strategy = inputs.get("numeric_strategy", "median")
            categorical_strategy = inputs.get("categorical_strategy", "mode")
            duplicate_strategy = inputs.get("duplicate_strategy", "first")
            standardize_dates = inputs.get("standardize_dates", True)
            standardize_text = inputs.get("standardize_text", True)
            remove_outliers = inputs.get("remove_outliers", False)
            use_ai = inputs.get("use_ai", True)
            
            # Validate required inputs
            if not file_data:
                raise ValueError("file_data is required")
            
            if file_type not in ['csv', 'xlsx', 'xls', 'json']:
                raise ValueError(f"Unsupported file_type: {file_type}. Must be csv, xlsx, xls, or json")
            
            # Decode file data
            try:
                file_bytes = base64.b64decode(file_data)
            except Exception as e:
                raise ValueError(f"Invalid base64 encoded file_data: {e}")
            
            # Load data based on file type
            df_original = self._load_data(file_bytes, file_type)
            df_cleaned = df_original.copy()
            
            # Initialize tracking
            config = DataCleanserConfig()
            cleaning_report = []
            
            # Setup AI client if requested
            ai_client = None
            if use_ai and OPENAI_AVAILABLE:
                try:
                    api_key = os.getenv('OPENAI_API_KEY')
                    if api_key:
                        ai_client = OpenAI(api_key=api_key)
                        logger.info("AI features enabled")
                except Exception as e:
                    logger.warning(f"Could not setup OpenAI: {e}")
            
            # Step 1: Detect issues
            issues_detected = self._detect_all_issues(df_original, config)
            
            # Step 2: Clean missing values
            df_cleaned, missing_report = self._clean_missing_values(
                df_cleaned, numeric_strategy, categorical_strategy, config
            )
            cleaning_report.extend(missing_report)
            
            # Step 3: Remove duplicates
            df_cleaned, dup_report = self._clean_duplicates(df_cleaned, duplicate_strategy)
            if dup_report:
                cleaning_report.append(dup_report)
            
            # Step 4: Standardize formatting
            if standardize_dates:
                df_cleaned, date_reports = self._standardize_dates(df_cleaned, config)
                cleaning_report.extend(date_reports)
            
            if standardize_text:
                df_cleaned, text_reports = self._standardize_text(df_cleaned)
                cleaning_report.extend(text_reports)
            
            # Clean whitespace
            df_cleaned = self._clean_whitespace(df_cleaned)
            
            # Standardize phone numbers
            if PHONE_AVAILABLE:
                df_cleaned, phone_reports = self._standardize_phone_numbers(df_cleaned)
                cleaning_report.extend(phone_reports)
            
            # Validate emails
            if EMAIL_AVAILABLE:
                df_cleaned, email_reports = self._validate_emails(df_cleaned)
                cleaning_report.extend(email_reports)
            
            # Step 5: Fix data types
            df_cleaned, type_reports = self._fix_data_types(df_cleaned)
            cleaning_report.extend(type_reports)
            
            # Step 6: Handle outliers
            if remove_outliers:
                df_cleaned, outlier_reports = self._handle_outliers(df_cleaned, config)
                cleaning_report.extend(outlier_reports)
            
            # Generate summary
            summary = {
                'original_rows': len(df_original),
                'cleaned_rows': len(df_cleaned),
                'rows_removed': len(df_original) - len(df_cleaned),
                'total_columns': len(df_cleaned.columns),
                'operations_performed': len(cleaning_report),
                'timestamp': datetime.now().isoformat()
            }
            
            # Convert cleaned data to CSV and encode
            csv_buffer = io.StringIO()
            df_cleaned.to_csv(csv_buffer, index=False)
            cleaned_csv = csv_buffer.getvalue()
            cleaned_data_b64 = base64.b64encode(cleaned_csv.encode()).decode()
            
            return {
                "cleaned_data": cleaned_data_b64,
                "cleaning_report": cleaning_report,
                "issues_detected": issues_detected,
                "summary": summary
            }
            
        except Exception as e:
            logger.error(f"DataCleanser execution failed: {e}")
            raise
    
    def _load_data(self, file_bytes: bytes, file_type: str) -> pd.DataFrame:
        """Load data from bytes based on file type"""
        config = DataCleanserConfig()
        
        try:
            if file_type == 'csv':
                return pd.read_csv(io.BytesIO(file_bytes), na_values=config.MISSING_VALUES)
            elif file_type in ['xlsx', 'xls']:
                return pd.read_excel(io.BytesIO(file_bytes), na_values=config.MISSING_VALUES)
            elif file_type == 'json':
                return pd.read_json(io.BytesIO(file_bytes))
            else:
                raise ValueError(f"Unsupported file type: {file_type}")
        except Exception as e:
            raise ValueError(f"Failed to load {file_type} file: {e}")
    
    def _detect_all_issues(self, df: pd.DataFrame, config: DataCleanserConfig) -> Dict[str, Any]:
        """Detect all data quality issues"""
        issues = {
            'missing_values': {},
            'duplicates': {'exact_count': 0, 'exact_rows': []},
            'formatting': {
                'inconsistent_case': [],
                'whitespace_issues': [],
                'mixed_date_formats': [],
                'mixed_phone_formats': [],
                'invalid_emails': []
            },
            'data_types': {},
            'outliers': {}
        }
        
        # Detect missing values
        for col in df.columns:
            missing_count = df[col].isna().sum()
            if missing_count > 0:
                issues['missing_values'][col] = {
                    'count': int(missing_count),
                    'percentage': float(missing_count / len(df) * 100),
                    'data_type': str(df[col].dtype)
                }
        
        # Detect duplicates
        exact_dupes = df.duplicated(keep=False).sum()
        issues['duplicates']['exact_count'] = int(exact_dupes)
        issues['duplicates']['exact_rows'] = df[df.duplicated(keep=False)].index.tolist()
        
        # Detect formatting issues
        for col in df.columns:
            if df[col].dtype == 'object':
                non_null = df[col].dropna()
                if len(non_null) > 0:
                    # Check text case inconsistency
                    has_upper = non_null.str.isupper().any()
                    has_lower = non_null.str.islower().any()
                    has_title = non_null.str.istitle().any()
                    
                    if sum([has_upper, has_lower, has_title]) > 1:
                        issues['formatting']['inconsistent_case'].append(col)
                    
                    # Check whitespace
                    if non_null.str.contains(r'^\s|\s$|\s{2,}', regex=True).any():
                        issues['formatting']['whitespace_issues'].append(col)
                    
                    # Check dates
                    if self._could_be_dates(non_null):
                        issues['formatting']['mixed_date_formats'].append(col)
                    
                    # Check phones
                    if self._could_be_phones(non_null):
                        issues['formatting']['mixed_phone_formats'].append(col)
                    
                    # Check emails
                    if self._could_be_emails(non_null):
                        issues['formatting']['invalid_emails'].append(col)
        
        # Detect data type issues
        for col in df.columns:
            current_type = str(df[col].dtype)
            if current_type == 'object':
                non_null = df[col].dropna()
                if len(non_null) > 0:
                    sample = non_null.head(100).astype(str).str.replace(',', '').str.replace('$', '').str.replace('€', '')
                    try:
                        pd.to_numeric(sample, errors='raise')
                        issues['data_types'][col] = f"Should be numeric, currently {current_type}"
                    except:
                        if self._could_be_dates(non_null):
                            issues['data_types'][col] = f"Should be datetime, currently {current_type}"
        
        # Detect outliers
        numeric_cols = df.select_dtypes(include=[np.number]).columns
        for col in numeric_cols:
            Q1 = df[col].quantile(0.25)
            Q3 = df[col].quantile(0.75)
            IQR = Q3 - Q1
            
            lower_bound = Q1 - config.OUTLIER_IQR_MULTIPLIER * IQR
            upper_bound = Q3 + config.OUTLIER_IQR_MULTIPLIER * IQR
            
            outlier_values = df[(df[col] < lower_bound) | (df[col] > upper_bound)][col].tolist()
            if outlier_values:
                issues['outliers'][col] = outlier_values[:10]
        
        return issues
    
    def _clean_missing_values(self, df: pd.DataFrame, numeric_strategy: str, 
                              categorical_strategy: str, config: DataCleanserConfig) -> tuple:
        """Clean missing values"""
        reports = []
        
        for col in df.columns:
            if df[col].isna().any():
                if pd.api.types.is_numeric_dtype(df[col]):
                    # Numeric column
                    before_count = df[col].isna().sum()
                    
                    if numeric_strategy == 'mean':
                        fill_value = df[col].mean()
                    elif numeric_strategy == 'median':
                        fill_value = df[col].median()
                    elif numeric_strategy == 'mode':
                        fill_value = df[col].mode()[0] if not df[col].mode().empty else 0
                    elif numeric_strategy == 'zero':
                        fill_value = 0
                    elif numeric_strategy == 'forward_fill':
                        df[col].fillna(method='ffill', inplace=True)
                        reports.append({
                            'column': col,
                            'issue': 'missing_values',
                            'action': f'Filled with forward_fill',
                            'before': int(before_count),
                            'after': int(df[col].isna().sum())
                        })
                        continue
                    else:
                        fill_value = df[col].median()
                    
                    df[col].fillna(fill_value, inplace=True)
                    reports.append({
                        'column': col,
                        'issue': 'missing_values',
                        'action': f'Filled with {numeric_strategy}',
                        'before': int(before_count),
                        'after': int(df[col].isna().sum())
                    })
                else:
                    # Categorical column
                    before_count = df[col].isna().sum()
                    
                    if categorical_strategy == 'mode':
                        fill_value = df[col].mode()[0] if not df[col].mode().empty else 'Unknown'
                    elif categorical_strategy == 'unknown':
                        fill_value = 'Unknown'
                    elif categorical_strategy == 'forward_fill':
                        df[col].fillna(method='ffill', inplace=True)
                        reports.append({
                            'column': col,
                            'issue': 'missing_values',
                            'action': f'Filled with forward_fill',
                            'before': int(before_count),
                            'after': int(df[col].isna().sum())
                        })
                        continue
                    else:
                        fill_value = df[col].mode()[0] if not df[col].mode().empty else 'Unknown'
                    
                    df[col].fillna(fill_value, inplace=True)
                    reports.append({
                        'column': col,
                        'issue': 'missing_values',
                        'action': f'Filled with {categorical_strategy}',
                        'before': int(before_count),
                        'after': int(df[col].isna().sum())
                    })
        
        return df, reports
    
    def _clean_duplicates(self, df: pd.DataFrame, strategy: str) -> tuple:
        """Remove duplicate rows"""
        before_count = len(df)
        
        if strategy == 'first':
            df.drop_duplicates(keep='first', inplace=True)
        elif strategy == 'last':
            df.drop_duplicates(keep='last', inplace=True)
        elif strategy == 'most_complete':
            df['_missing_count'] = df.isna().sum(axis=1)
            df.sort_values('_missing_count', inplace=True)
            df.drop_duplicates(subset=df.columns.difference(['_missing_count']), keep='first', inplace=True)
            df.drop('_missing_count', axis=1, inplace=True)
        else:
            df.drop_duplicates(keep='first', inplace=True)
        
        after_count = len(df)
        removed = before_count - after_count
        
        if removed > 0:
            return df, {
                'column': 'ALL',
                'issue': 'duplicates',
                'action': f'Removed duplicates (keep {strategy})',
                'before': before_count,
                'after': after_count,
                'removed': removed
            }
        return df, None
    
    def _standardize_dates(self, df: pd.DataFrame, config: DataCleanserConfig) -> tuple:
        """Standardize date formats"""
        reports = []
        
        for col in df.columns:
            if self._could_be_dates(df[col].dropna()):
                try:
                    df[col] = pd.to_datetime(df[col], errors='coerce', infer_datetime_format=True)
                    df[col] = df[col].dt.strftime(config.TARGET_DATE_FORMAT)
                    
                    reports.append({
                        'column': col,
                        'issue': 'date_format',
                        'action': f'Standardized to {config.TARGET_DATE_FORMAT}',
                        'status': 'success'
                    })
                except Exception as e:
                    logger.warning(f"Could not standardize dates in {col}: {e}")
        
        return df, reports
    
    def _standardize_text(self, df: pd.DataFrame) -> tuple:
        """Standardize text case to title case"""
        reports = []
        
        for col in df.columns:
            if df[col].dtype == 'object':
                sample = df[col].dropna().head(5).astype(str)
                if sample.str.contains(' ').any():
                    try:
                        df[col] = df[col].str.title()
                        reports.append({
                            'column': col,
                            'issue': 'text_case',
                            'action': 'Standardized to title case',
                            'status': 'success'
                        })
                    except:
                        pass
        
        return df, reports
    
    def _clean_whitespace(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove extra whitespace"""
        for col in df.columns:
            if df[col].dtype == 'object':
                df[col] = df[col].str.strip().str.replace(r'\s+', ' ', regex=True)
        return df
    
    def _standardize_phone_numbers(self, df: pd.DataFrame) -> tuple:
        """Standardize phone number formats"""
        reports = []
        
        for col in df.columns:
            if self._could_be_phones(df[col].dropna()):
                def format_phone(phone):
                    if pd.isna(phone):
                        return phone
                    try:
                        parsed = phonenumbers.parse(str(phone), "US")
                        return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
                    except:
                        return phone
                
                df[col] = df[col].apply(format_phone)
                reports.append({
                    'column': col,
                    'issue': 'phone_format',
                    'action': 'Standardized to E.164 format',
                    'status': 'success'
                })
        
        return df, reports
    
    def _validate_emails(self, df: pd.DataFrame) -> tuple:
        """Validate and clean email addresses"""
        reports = []
        
        for col in df.columns:
            if self._could_be_emails(df[col].dropna()):
                def clean_email(email):
                    if pd.isna(email):
                        return email
                    try:
                        validated = validate_email(str(email), check_deliverability=False)
                        return validated.normalized
                    except EmailNotValidError:
                        return None
                
                before_valid = df[col].notna().sum()
                df[col] = df[col].apply(clean_email)
                after_valid = df[col].notna().sum()
                
                reports.append({
                    'column': col,
                    'issue': 'email_validation',
                    'action': 'Validated emails',
                    'before': int(before_valid),
                    'after': int(after_valid),
                    'invalid_removed': int(before_valid - after_valid)
                })
        
        return df, reports
    
    def _fix_data_types(self, df: pd.DataFrame) -> tuple:
        """Convert columns to appropriate data types"""
        reports = []
        
        for col in df.columns:
            if df[col].dtype == 'object':
                cleaned = df[col].astype(str).str.replace(',', '').str.replace('$', '').str.replace('€', '').str.replace('USD', '').str.strip()
                
                try:
                    df[col] = pd.to_numeric(cleaned, errors='raise')
                    reports.append({
                        'column': col,
                        'issue': 'data_type',
                        'action': 'Converted to numeric',
                        'status': 'success'
                    })
                except:
                    pass
        
        return df, reports
    
    def _handle_outliers(self, df: pd.DataFrame, config: DataCleanserConfig) -> tuple:
        """Handle statistical outliers"""
        reports = []
        numeric_cols = df.select_dtypes(include=[np.number]).columns
        
        for col in numeric_cols:
            Q1 = df[col].quantile(0.25)
            Q3 = df[col].quantile(0.75)
            IQR = Q3 - Q1
            
            lower_bound = Q1 - config.OUTLIER_IQR_MULTIPLIER * IQR
            upper_bound = Q3 + config.OUTLIER_IQR_MULTIPLIER * IQR
            
            outlier_mask = (df[col] < lower_bound) | (df[col] > upper_bound)
            outlier_count = outlier_mask.sum()
            
            if outlier_count > 0:
                median_val = df[col].median()
                df.loc[outlier_mask, col] = median_val
                
                reports.append({
                    'column': col,
                    'issue': 'outliers',
                    'action': f'Replaced {outlier_count} outliers with median',
                    'median_value': float(median_val),
                    'count': int(outlier_count)
                })
        
        return df, reports
    
    def _could_be_dates(self, series: pd.Series) -> bool:
        """Check if a series could contain dates"""
        sample = series.head(10).astype(str)
        date_patterns = [
            r'\d{4}-\d{2}-\d{2}',
            r'\d{2}/\d{2}/\d{4}',
            r'\d{1,2}-\d{1,2}-\d{2,4}',
            r'\d{1,2}/\d{1,2}/\d{2,4}'
        ]
        
        for pattern in date_patterns:
            if sample.str.contains(pattern, regex=True).any():
                return True
        return False
    
    def _could_be_phones(self, series: pd.Series) -> bool:
        """Check if a series could contain phone numbers"""
        sample = series.head(10).astype(str)
        return sample.str.contains(r'\d{3}[-.\s]?\d{3}[-.\s]?\d{4}', regex=True).any()
    
    def _could_be_emails(self, series: pd.Series) -> bool:
        """Check if a series could contain emails"""
        sample = series.head(10).astype(str)
        return sample.str.contains(r'@', regex=False).any()
