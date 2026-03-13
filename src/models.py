"""
Data models for GitHub Actions workflow and job data
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class WorkflowRun(BaseModel):
    """Represents a GitHub Actions workflow run"""
    id: int
    name: str
    head_branch: str
    head_sha: str
    status: str
    conclusion: Optional[str] = None
    workflow_id: int
    html_url: str
    created_at: datetime
    updated_at: datetime
    run_number: int
    run_attempt: int


class Job(BaseModel):
    """Represents a GitHub Actions job within a workflow run"""
    id: int
    run_id: int
    name: str
    status: str
    conclusion: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    html_url: str


class JobStep(BaseModel):
    """Represents a step within a job"""
    name: str
    status: str
    conclusion: Optional[str] = None
    number: int
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class WorkflowFailure(BaseModel):
    """Complete failure data for a workflow run"""
    workflow_run: WorkflowRun
    failed_jobs: List[Job]
    job_logs: Dict[int, str] = Field(default_factory=dict)

    @property
    def failure_summary(self) -> str:
        """Generate a summary of the failure"""
        job_names = [job.name for job in self.failed_jobs]
        return f"Workflow '{self.workflow_run.name}' failed on branch '{self.workflow_run.head_branch}'. Failed jobs: {', '.join(job_names)}"


class AnalysisRequest(BaseModel):
    """Request for analyzing a workflow failure"""
    workflow_run_id: int
    workflow_name: str
    branch: str
    commit_sha: str
    failure_logs: str
    error_messages: List[str] = Field(default_factory=list)


class AnalysisResult(BaseModel):
    """Result of workflow failure analysis"""
    failure_category: str
    root_cause: str
    suggested_fix: str
    prevention_tips: List[str] = Field(default_factory=list)
    confidence: float = 0.0
