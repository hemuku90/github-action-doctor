"""
Langgraph state definition for the pipeline
"""

from typing import TypedDict, List, Optional


class PipelineState(TypedDict):
    """
    State schema for the pipeline analysis workflow
    """
    # Input fields
    workflow_url: str
    workflow_name: str
    workflow_run_id: int
    job_name: str
    job_id: int
    failure_logs: str
    
    # Analysis fields
    error_summary: str
    category: str
    diagnosis: str
    recommendations: List[str]
    
    # Approval fields
    approved_actions: List[str]
    user_feedback: Optional[str]
    
    # Output fields
    final_report: str
