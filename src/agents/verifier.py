"""
Verifier agent - Runs workflow and verifies the fix works
"""

import time
from typing import Dict, Any, Optional
from src.agents.base import BaseAgent
from src.github_client import GitHubClient
from src.llm_client import get_llm_client


class VerifierAgent(BaseAgent):
    """
    Agent that verifies the fix by checking workflow runs on the branch
    """
    
    def __init__(self, github_client: GitHubClient = None):
        super().__init__("Verifier")
        self.github_client = github_client
        self.llm_client = None
        self._repo_name = None
    
    def get_llm(self):
        if self.llm_client is None:
            self.llm_client = get_llm_client()
        return self.llm_client
    
    def get_github_client(self):
        if self.github_client is None:
            from src.config import config
            self.github_client = GitHubClient(config.GITHUB_TOKEN)
        return self.github_client
    
    def can_handle(self, context: Dict[str, Any]) -> bool:
        """This agent verifies fixes"""
        return True
    
    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Verify the fix by checking workflow runs on the branch
        
        Args:
            context: Must contain:
                - 'branch_name': The branch to verify
                
        Returns:
            Updated context with 'verification_passed', 'workflow_run_id'
        """
        self.log("Starting verification...")
        
        branch_name = context.get("branch_name")
        commit_sha = context.get("commit_sha")  # The commit we pushed
        
        if not branch_name:
            context["verification_skipped"] = True
            context["verification_passed"] = None
            return context
        
        # When a branch is pushed, GitHub Actions automatically runs workflows
        # We need to find and monitor that workflow run
        if commit_sha:
            self.log(f"Looking for workflow run on branch: {branch_name} for commit: {commit_sha[:7]}")
        else:
            self.log(f"Looking for workflow run on branch: {branch_name}")
        
        # Wait for workflow to start (it should start automatically on push/PR)
        self.log("Waiting for workflow to start...")
        time.sleep(15)
        
        # Find the workflow run for this branch and commit
        workflow_run_id = self._find_workflow_run(branch_name, commit_sha)
        
        if not workflow_run_id:
            self.log("No workflow run found yet, waiting longer...")
            time.sleep(25)
            workflow_run_id = self._find_workflow_run(branch_name, commit_sha)
        
        if not workflow_run_id:
            self.log("Still no workflow run found, trying one more time...")
            time.sleep(30)
            workflow_run_id = self._find_workflow_run(branch_name, commit_sha)
        
        if not workflow_run_id:
            self.log("Could not find workflow run")
            # Don't fail - just skip verification
            context["verification_skipped"] = True
            context["verification_passed"] = None
            return context
        
        context["workflow_run_id"] = workflow_run_id
        
        # Get workflow run URL
        repo_name = self._repo_name or context.get("repo_name")
        if not repo_name and context.get("repo_url"):
            # Extract repo name from URL like https://github.com/org/repo
            repo_name = context["repo_url"].replace("https://github.com/", "")
        
        if repo_name:
            workflow_url = f"https://github.com/{repo_name}/actions/runs/{workflow_run_id}"
            self.log(f"Found workflow run: {workflow_run_id}")
            self.log(f"Workflow URL: {workflow_url}")
            context["workflow_url"] = workflow_url
        else:
            self.log(f"Found workflow run: {workflow_run_id}")
        
        # Wait for workflow to complete
        self.log("Waiting for workflow to complete...")
        max_wait = 300  # 5 minutes
        elapsed = 0
        poll_interval = 15
        
        while elapsed < max_wait:
            status = self._check_workflow_status(workflow_run_id)
            
            self.log(f"Workflow status: {status}")
            
            if status == "completed":
                break
            elif status in ["failed", "cancelled"]:
                break
            
            time.sleep(poll_interval)
            elapsed += poll_interval
        
        # Check the result
        if status == "completed":
            conclusion = self._get_workflow_conclusion(workflow_run_id)
            
            if conclusion == "success":
                self.log("✅ Workflow passed!")
                context["verification_passed"] = True
                context["verification_result"] = "success"
            else:
                self.log(f"❌ Workflow failed: {conclusion}")
                context["verification_passed"] = False
                context["verification_result"] = conclusion
                
                # Get failure details for fixing
                try:
                    failure = self.github_client.get_workflow_failure(workflow_run_id)
                    if failure.failed_jobs:
                        job = failure.failed_jobs[0]
                        job_logs = failure.job_logs.get(job.id, "")
                        
                        context["failure_logs"] = job_logs
                        context["category"] = "verification_failure"
                except Exception as e:
                    self.log(f"Error getting failure details: {e}")
        else:
            self.log(f"Workflow status: {status}")
            context["verification_passed"] = False
            context["verification_result"] = status
        
        return context
    
    def _find_workflow_run(self, branch_name: str, expected_sha: str = None) -> Optional[int]:
        """Find the workflow run for a branch, optionally matching a specific commit SHA"""
        try:
            client = self.get_github_client()
            repo = client.get_repository()
            repo_full_name = repo.full_name
            
            # First, try to find by commit SHA if provided
            if expected_sha:
                self.log(f"Looking for workflow run with commit SHA: {expected_sha}")
                # Get recent runs for the branch
                runs = repo.get_workflow_runs(branch=branch_name)
                
                for run in runs:
                    # Match by commit SHA
                    if run.head_sha == expected_sha:
                        self.log(f"Found workflow run {run.id} for commit {expected_sha}")
                        # Store repo name for URL construction
                        self._repo_name = repo_full_name
                        return run.id
                
                self.log(f"No workflow run found for commit {expected_sha}, falling back to branch search")
            
            # Fall back to finding by branch name - check all statuses
            self.log(f"Looking for workflow run on branch: {branch_name}")
            
            # Try in_progress first
            for status in ["in_progress", "queued", "waiting", "pending"]:
                runs = repo.get_workflow_runs(branch=branch_name, status=status)
                for run in runs:
                    self.log(f"Found {status} workflow run {run.id} on branch {branch_name}")
                    self._repo_name = repo_full_name
                    return run.id
            
            # Check completed runs - extend to 30 minutes
            from datetime import datetime, timedelta
            runs = repo.get_workflow_runs(branch=branch_name, status="completed")
            
            for run in runs:
                if run.created_at > datetime.now() - timedelta(minutes=30):
                    # If we have an expected SHA, verify it matches
                    if expected_sha and run.head_sha != expected_sha:
                        self.log(f"Skipping run {run.id} - commit mismatch: {run.head_sha[:7]} != {expected_sha[:7]}")
                        continue
                    self.log(f"Found completed workflow run {run.id} on branch {branch_name}")
                    self._repo_name = repo_full_name
                    return run.id
            
            self.log(f"No workflow run found for branch {branch_name}")
            return None
            
        except Exception as e:
            self.log(f"Error finding workflow run: {e}")
            return None
    
    def _check_workflow_status(self, run_id: int) -> str:
        """Check workflow status"""
        try:
            client = self.get_github_client()
            repo = client.get_repository()
            run = repo.get_workflow_run(run_id)
            return run.status
        except:
            return "unknown"
    
    def _get_workflow_conclusion(self, run_id: int) -> str:
        """Get workflow conclusion"""
        try:
            client = self.get_github_client()
            repo = client.get_repository()
            run = repo.get_workflow_run(run_id)
            return run.conclusion or "unknown"
        except:
            return "unknown"
