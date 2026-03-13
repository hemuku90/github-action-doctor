"""
Langgraph nodes for the pipeline analysis workflow
"""

from typing import Dict, Any
from src.agent.state import PipelineState
from src.llm_client import get_llm_client


def extract_errors(state: PipelineState) -> PipelineState:
    """
    Extract key error information from the logs
    
    Args:
        state: Current pipeline state
        
    Returns:
        Updated state with error_summary
    """
    logs = state.get("failure_logs", "")
    
    # Extract relevant error lines
    error_lines = []
    for line in logs.split('\n'):
        if any(keyword in line.lower() for keyword in ['error', 'failed', 'exception', 'fatal']):
            error_lines.append(line.strip())
    
    # Take first 20 error lines as summary
    error_summary = '\n'.join(error_lines[:20])
    
    return {
        **state,
        "error_summary": error_summary or "No specific errors found in logs"
    }


def classify_failure(state: PipelineState) -> PipelineState:
    """
    Classify the failure type using LLM
    
    Args:
        state: Current pipeline state
        
    Returns:
        Updated state with category
    """
    try:
        llm = get_llm_client()
        logs = state.get("failure_logs", "")
        
        # Use last 3000 chars for classification (to fit in context)
        truncated_logs = logs[-3000:] if len(logs) > 3000 else logs
        
        category = llm.classify_error(truncated_logs)
        
        return {
            **state,
            "category": category
        }
    except Exception as e:
        return {
            **state,
            "category": f"error: {str(e)}"
        }


def analyze_root_cause(state: PipelineState) -> PipelineState:
    """
    Analyze the root cause of the failure
    
    Args:
        state: Current pipeline state
        
    Returns:
        Updated state with diagnosis
    """
    try:
        llm = get_llm_client()
        
        workflow_name = state.get("workflow_name", "Unknown")
        job_name = state.get("job_name", "Unknown")
        logs = state.get("failure_logs", "")
        
        # Use last 5000 chars for analysis
        truncated_logs = logs[-5000:] if len(logs) > 5000 else logs
        
        result = llm.analyze_failure(workflow_name, job_name, truncated_logs)
        
        return {
            **state,
            "diagnosis": result.get("root_cause", "Could not determine root cause"),
            "category": result.get("category", state.get("category", "unknown")),
            "recommendations": [
                result.get("suggested_fix", ""),
                result.get("prevention", "")
            ]
        }
    except Exception as e:
        return {
            **state,
            "diagnosis": f"Error during analysis: {str(e)}",
            "recommendations": ["Check logs manually"]
        }


def generate_recommendations(state: PipelineState) -> PipelineState:
    """
    Generate detailed recommendations for fixing the issue
    
    Args:
        state: Current pipeline state
        
    Returns:
        Updated state with recommendations
    """
    try:
        llm = get_llm_client()
        logs = state.get("failure_logs", "")
        category = state.get("category", "unknown")
        
        # Use last 4000 chars
        truncated_logs = logs[-4000:] if len(logs) > 4000 else logs
        
        recommendations = llm.get_recommendations(truncated_logs, category)
        
        return {
            **state,
            "recommendations": recommendations
        }
    except Exception as e:
        current_recs = state.get("recommendations", [])
        return {
            **state,
            "recommendations": current_recs + [f"Error getting recommendations: {str(e)}"]
        }


def format_report(state: PipelineState) -> PipelineState:
    """
    Format the final analysis report
    
    Args:
        state: Current pipeline state
        
    Returns:
        Updated state with final_report
    """
    workflow_name = state.get("workflow_name", "Unknown")
    job_name = state.get("job_name", "Unknown")
    category = state.get("category", "unknown")
    diagnosis = state.get("diagnosis", "No diagnosis available")
    recommendations = state.get("recommendations", [])
    
    report = f"""# CI/CD Pipeline Doctor - Failure Analysis

## Workflow: {workflow_name}
## Job: {job_name}
## Category: {category}

### Root Cause
{diagnosis}

### Recommendations
"""
    for i, rec in enumerate(recommendations, 1):
        report += f"{i}. {rec}\n"
    
    return {
        **state,
        "final_report": report
    }


def should_approve(state: PipelineState) -> str:
    """
    Determine if human approval is needed
    
    Args:
        state: Current pipeline state
        
    Returns:
        "approve" or "complete"
    """
    # For now, always complete without approval
    # Can be extended to ask for approval on certain categories
    return "complete"
