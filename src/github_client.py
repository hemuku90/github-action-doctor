"""
GitHub API client for fetching workflow runs, jobs, and logs
"""

import base64
import time
from typing import List, Optional, Dict
from github import Github
from github.GitRelease import GitRelease
from github.Workflow import Workflow
from github.WorkflowRun import WorkflowRun as GHWorkflowRun
from github.WorkflowJob import WorkflowJob

from src.config import config
from src.models import WorkflowRun, Job, WorkflowFailure


class GitHubClient:
    """Client for interacting with GitHub Actions API"""

    def __init__(self, token: str):
        self.client = Github(token)

    def get_repository(self):
        """Get the repository object"""
        return self.client.get_repo(config.github_repo_full_name)

    def get_workflow_runs(
        self,
        status: Optional[str] = None,
        branch: Optional[str] = None,
        limit: int = 10
    ) -> List[WorkflowRun]:
        """
        Get workflow runs from the repository

        Args:
            status: Filter by status (completed, in_progress, queued, waiting, requested, pending)
            branch: Filter by branch name
            limit: Maximum number of runs to return

        Returns:
            List of WorkflowRun objects
        """
        repo = self.get_repository()
        
        # Build kwargs - only include non-None values
        kwargs = {}
        if status is not None:
            kwargs['status'] = status
        if branch is not None:
            kwargs['branch'] = branch
        
        runs = repo.get_workflow_runs(**kwargs)

        workflow_runs = []
        for i, run in enumerate(runs):
            if i >= limit:
                break
            
            # Get workflow name - workflow attribute may not be available in all versions
            workflow_name = getattr(run, 'name', 'Unknown')
            workflow_id = getattr(run, 'workflow_id', 0)
            
            # Try to get workflow name from the workflow attribute if available
            try:
                if hasattr(run, 'workflow') and run.workflow:
                    workflow_name = run.workflow.name
                    workflow_id = run.workflow.id
            except Exception:
                pass
            
            workflow_runs.append(WorkflowRun(
                id=run.id,
                name=workflow_name,
                head_branch=run.head_branch,
                head_sha=run.head_sha,
                status=run.status,
                conclusion=run.conclusion,
                workflow_id=workflow_id,
                html_url=run.html_url,
                created_at=run.created_at,
                updated_at=run.updated_at,
                run_number=run.run_number,
                run_attempt=run.run_attempt
            ))

        return workflow_runs

    def get_failed_workflow_runs(
        self,
        branch: Optional[str] = None,
        limit: int = 5
    ) -> List[WorkflowRun]:
        """Get only failed workflow runs"""
        return self.get_workflow_runs(
            status="completed",
            branch=branch,
            limit=limit
        )

    def get_jobs_for_run(self, run_id: int) -> List[Job]:
        """
        Get all jobs for a specific workflow run

        Args:
            run_id: The workflow run ID

        Returns:
            List of Job objects
        """
        repo = self.get_repository()
        
        # Use direct API call via httpx
        import httpx
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {config.GITHUB_TOKEN}",
            "X-GitHub-Api-Version": "2022-11-28"
        }
        
        url = f"{repo.url}/actions/runs/{run_id}/jobs"
        response = httpx.get(url, headers=headers)
        
        if response.status_code != 200:
            return []
        
        data = response.json()
        jobs = []
        
        for job_data in data.get('jobs', []):
            jobs.append(Job(
                id=job_data['id'],
                run_id=run_id,
                name=job_data['name'],
                status=job_data['status'],
                conclusion=job_data.get('conclusion'),
                started_at=job_data.get('started_at'),
                completed_at=job_data.get('completed_at'),
                html_url=job_data.get('html_url', '')
            ))

        return jobs

    def get_workflows(self) -> List[Dict]:
        """
        Get all workflow definitions in the repository

        Returns:
            List of workflow definitions
        """
        repo = self.get_repository()
        workflows = repo.get_workflows()

        result = []
        for workflow in workflows:
            result.append({
                "id": workflow.id,
                "name": workflow.name,
                "path": workflow.path,
                "state": workflow.state,
                "html_url": workflow.html_url,
                "created_at": workflow.created_at.isoformat() if workflow.created_at else None,
                "updated_at": workflow.updated_at.isoformat() if workflow.updated_at else None
            })

        return result

    def get_failed_jobs(self, run_id: int) -> List[Job]:
        """Get only failed jobs for a workflow run"""
        jobs = self.get_jobs_for_run(run_id)
        return [job for job in jobs if job.conclusion == "failure"]

    def get_job_logs(self, job_id: int) -> str:
        """
        Get logs for a specific job

        Args:
            job_id: The job ID

        Returns:
            Log content as string
        """
        import httpx
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {config.GITHUB_TOKEN}",
            "X-GitHub-Api-Version": "2022-11-28"
        }
        
        repo = self.get_repository()
        url = f"{repo.url}/actions/jobs/{job_id}/logs"
        
        # First, get the redirect URL
        response = httpx.get(url, headers=headers, follow_redirects=False)
        
        if response.status_code == 302:
            # Follow the redirect to get the actual logs
            log_url = response.headers.get("Location")
            if log_url:
                # If relative URL, make it absolute
                if not log_url.startswith("http"):
                    log_url = f"https://pipelines.actions.githubusercontent.com{log_url}"
                
                # Follow redirects for the actual log download
                log_response = httpx.get(log_url, headers=headers, follow_redirects=True)
                if log_response.status_code == 200:
                    return log_response.text
                elif log_response.status_code == 302:
                    # Another redirect - try again
                    log_url_2 = log_response.headers.get("Location")
                    if log_url_2:
                        if not log_url_2.startswith("http"):
                            log_url_2 = f"https://pipelines.actions.githubusercontent.com{log_url_2}"
                        log_response_2 = httpx.get(log_response.headers.get("Location"), headers=headers, follow_redirects=True)
                        if log_response_2.status_code == 200:
                            return log_response_2.text
        elif response.status_code == 200:
            return response.text
        
        return f"Error fetching logs: {response.status_code}"

    def get_job_steps(self, job_id: int) -> List[Dict]:
        """
        Get steps for a specific job

        Args:
            job_id: The job ID

        Returns:
            List of step dictionaries
        """
        repo = self.get_repository()
        job = repo.get_workflow_job(job_id)

        steps = []
        for step in job.steps:
            steps.append({
                "name": step.name,
                "status": step.status,
                "conclusion": step.conclusion,
                "number": step.number,
                "started_at": step.started_at.isoformat() if step.started_at else None,
                "completed_at": step.completed_at.isoformat() if step.completed_at else None
            })

        return steps

    def get_workflow_failure(self, run_id: int) -> WorkflowFailure:
        """
        Get complete failure information for a workflow run

        Args:
            run_id: The workflow run ID

        Returns:
            WorkflowFailure object with all failure details
        """
        repo = self.get_repository()
        gh_run = repo.get_workflow_run(run_id)

        # Get workflow info safely
        try:
            workflow_id = gh_run.workflow.id if hasattr(gh_run, 'workflow') and gh_run.workflow else 0
        except Exception:
            workflow_id = 0

        # Create WorkflowRun object
        workflow_run = WorkflowRun(
            id=gh_run.id,
            name=gh_run.name,
            head_branch=gh_run.head_branch,
            head_sha=gh_run.head_sha,
            status=gh_run.status,
            conclusion=gh_run.conclusion,
            workflow_id=workflow_id,
            html_url=gh_run.html_url,
            created_at=gh_run.created_at,
            updated_at=gh_run.updated_at,
            run_number=gh_run.run_number,
            run_attempt=gh_run.run_attempt
        )

        # Get failed jobs
        failed_jobs = self.get_failed_jobs(run_id)

        # Get logs for each failed job
        job_logs = {}
        for job in failed_jobs:
            logs = self.get_job_logs(job.id)
            job_logs[job.id] = logs

        return WorkflowFailure(
            workflow_run=workflow_run,
            failed_jobs=failed_jobs,
            job_logs=job_logs
        )

    def wait_for_workflow_completion(
        self,
        run_id: int,
        timeout: int = 600,
        poll_interval: int = 10
    ) -> WorkflowRun:
        """
        Wait for a workflow run to complete

        Args:
            run_id: The workflow run ID
            timeout: Maximum time to wait in seconds
            poll_interval: Time between polls in seconds

        Returns:
            Completed WorkflowRun object
        """
        repo = self.get_repository()
        start_time = time.time()

        while time.time() - start_time < timeout:
            gh_run = repo.get_workflow_run(run_id)

            if gh_run.status != "in_progress" and gh_run.status != "queued":
                return WorkflowRun(
                    id=gh_run.id,
                    name=gh_run.name,
                    head_branch=gh_run.head_branch,
                    head_sha=gh_run.head_sha,
                    status=gh_run.status,
                    conclusion=gh_run.conclusion,
                    workflow_id=gh_run.workflow.id,
                    html_url=gh_run.html_url,
                    created_at=gh_run.created_at,
                    updated_at=gh_run.updated_at,
                    run_number=gh_run.run_number,
                    run_attempt=gh_run.run_attempt
                )

            time.sleep(poll_interval)

        raise TimeoutError(f"Workflow run {run_id} did not complete within {timeout} seconds")
