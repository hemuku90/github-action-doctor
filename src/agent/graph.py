"""
Langgraph workflow for CI/CD Pipeline Doctor
"""

from typing import Dict, Any
from langgraph.graph import StateGraph, END
from src.agent.state import PipelineState
from src.agent.nodes import (
    extract_errors,
    classify_failure,
    analyze_root_cause,
    generate_recommendations,
    format_report,
    should_approve
)


def create_pipeline() -> StateGraph:
    """
    Create the Langgraph pipeline for workflow failure analysis
    
    Returns:
        Compiled StateGraph
    """
    # Create the graph
    workflow = StateGraph(PipelineState)
    
    # Add nodes
    workflow.add_node("extract_errors", extract_errors)
    workflow.add_node("classify", classify_failure)
    workflow.add_node("analyze", analyze_root_cause)
    workflow.add_node("recommend", generate_recommendations)
    workflow.add_node("format", format_report)
    
    # Define edges
    workflow.set_entry_point("extract_errors")
    workflow.add_edge("extract_errors", "classify")
    workflow.add_edge("classify", "analyze")
    workflow.add_edge("analyze", "recommend")
    workflow.add_edge("recommend", "format")
    workflow.add_edge("format", END)
    
    return workflow


# Global compiled graph
_compiled_graph = None


def get_compiled_graph() -> StateGraph:
    """
    Get the compiled graph (singleton)
    
    Returns:
        Compiled StateGraph
    """
    global _compiled_graph
    if _compiled_graph is None:
        graph = create_pipeline()
        _compiled_graph = graph.compile()
    return _compiled_graph


def run_analysis(
    workflow_name: str,
    job_name: str,
    workflow_run_id: int,
    job_id: int,
    workflow_url: str,
    failure_logs: str
) -> Dict[str, Any]:
    """
    Run the full analysis pipeline on a workflow failure
    
    Args:
        workflow_name: Name of the workflow
        job_name: Name of the failed job
        workflow_run_id: ID of the workflow run
        job_id: ID of the job
        workflow_url: URL of the workflow run
        failure_logs: The failure logs
        
    Returns:
        Final state with analysis results
    """
    # Initial state
    initial_state: PipelineState = {
        "workflow_url": workflow_url,
        "workflow_name": workflow_name,
        "workflow_run_id": workflow_run_id,
        "job_name": job_name,
        "job_id": job_id,
        "failure_logs": failure_logs,
        "error_summary": "",
        "category": "",
        "diagnosis": "",
        "recommendations": [],
        "approved_actions": [],
        "user_feedback": None,
        "final_report": ""
    }
    
    # Run the graph
    graph = get_compiled_graph()
    result = graph.invoke(initial_state)
    
    return result
