"""
Coordinator agent - Orchestrates all sub-agents for automatic fixing with verification
"""

from typing import Dict, Any, List
from src.agents.base import BaseAgent
from src.agents.code_fixer import CodeFixerAgent
from src.agents.workflow_fixer import WorkflowFixerAgent
from src.agents.git_agent import GitAgent
from src.agents.pr_agent import PRAgent
from src.agents.verifier import VerifierAgent
from src.github_client import GitHubClient


class CoordinatorAgent(BaseAgent):
    """
    Coordinator that orchestrates multiple agents to:
    1. Trigger workflow to see original error
    2. Analyze the failure
    3. Generate fixes
    4. Create hotfix branch
    5. Apply changes and push
    6. Verify the fix works (run workflow)
    7. If failed, fix again on same branch
    8. Create PR after verification passes
    """
    
    def __init__(self, github_client: GitHubClient = None, max_retries: int = 3):
        super().__init__("Coordinator")
        
        # Initialize sub-agents
        self.code_fixer = CodeFixerAgent()
        self.workflow_fixer = WorkflowFixerAgent()
        self.git_agent = GitAgent()
        self.pr_agent = PRAgent(github_client)
        self.verifier = VerifierAgent(github_client)
        
        self.github_client = github_client
        self.max_retries = max_retries
    
    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute the full agentic flow with verification loop
        
        The flow is:
        1. Trigger workflow first to capture original error
        2. Analyze and fix
        3. Push to branch
        4. Verify (run workflow)
        5. Create PR only after verification passes
        """
        self.log("Starting coordinator flow...")
        
        # Track retry count
        retry_count = context.get("retry_count", 0)
        
        # Step 1: If this is first attempt, trigger workflow to capture error
        if retry_count == 0:
            self.log("Step 1: Triggering workflow to capture original error...")
            workflow_run_id = context.get("workflow_run_id")
            
            if workflow_run_id:
                # Get the failure details
                failure = self._get_failure_details(workflow_run_id)
                if failure:
                    context["failure_logs"] = failure.get("logs", "")
        
        # Step 2: Analyze and generate fixes
        self.log("Step 2: Analyzing failure and generating fixes...")
        
        if self.code_fixer.can_handle(context):
            context = self.code_fixer.execute(context)
        
        if self.workflow_fixer.can_handle(context):
            context = self.workflow_fixer.execute(context)
        
        has_fixes = context.get("code_fix_needed") or context.get("workflow_fix_needed")
        
        if not has_fixes:
            self.log("No automatic fixes identified")
            context["fix_applied"] = False
            context["status"] = "No automatic fixes available"
            return context
        
        # Step 3: Git operations (create branch, apply fixes, push)
        self.log("Step 3: Applying fixes and pushing to branch...")
        
        if retry_count > 0:
            # Retry: update existing branch
            context = self._retry_git_fix(context)
        else:
            # First attempt: create new branch
            context = self._run_git_agent(context)
        
        if not context.get("git_operations_done"):
            self.log(f"Git operations failed: {context.get('git_error')}")
            return context
        
        # Step 4: Verify the fix by running workflow
        self.log("Step 4: Verifying fix by running workflow...")
        context = self.verifier.execute(context)
        
        # Step 5: Check verification result
        # If verification was skipped, consider it passed (no failures to check)
        if context.get("verification_skipped"):
            self.log("Verification skipped - creating PR for manual review...")
            context = self.pr_agent.execute(context)
            context["fix_applied"] = True
            context["status"] = "FIX APPLIED - Please review manually"
            return context
        
        if not context.get("verification_passed"):
            if retry_count < self.max_retries:
                self.log(f"Verification failed! Retrying (attempt {retry_count + 2})...")
                context["retry_count"] = retry_count + 1
                # Don't create PR yet - will retry
                context["fix_applied"] = False
                return self.execute(context)
            else:
                self.log("Max retries reached!")
                context["status"] = "Max retries reached - fix not verified"
                # Create PR anyway for manual review
                context = self.pr_agent.execute(context)
                return context
        
        # Step 6: Verification passed - create PR
        self.log("Step 6: Verification passed! Creating PR...")
        context = self.pr_agent.execute(context)
        
        context["fix_applied"] = True
        context["status"] = "SUCCESS - All issues resolved!"
        
        self.log("✅ Coordinator flow complete!")
        
        return context
    
    def _get_failure_details(self, run_id: int) -> Dict[str, Any]:
        """Get failure details from a workflow run"""
        try:
            client = self.github_client
            if not client:
                from src.config import config
                client = GitHubClient(config.GITHUB_TOKEN)
                self.github_client = client
            
            failure = client.get_workflow_failure(run_id)
            
            if failure.failed_jobs:
                job = failure.failed_jobs[0]
                logs = failure.job_logs.get(job.id, "No logs available")
                return {
                    "logs": logs,
                    "job_name": job.name,
                    "workflow_name": failure.workflow_run.name
                }
        except Exception as e:
            self.log(f"Error getting failure details: {e}")
        
        return None
    
    def _run_git_agent(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Run git agent with repo info"""
        self.git_agent.repo_url = context.get("repo_url")
        self.git_agent.github_token = context.get("github_token")
        return self.git_agent.execute(context)
    
    def _retry_git_fix(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Retry git operations on existing branch"""
        branch_name = context.get("branch_name")
        
        if not branch_name:
            return self._run_git_agent(context)
        
        # Get the repo path
        repo_path = self.git_agent._get_repo_path()
        
        # Checkout existing branch
        self.git_agent._run_git(["checkout", branch_name], cwd=repo_path)
        
        # Apply new fixes
        files_to_modify = context.get("files_to_modify", [])
        workflow_files = context.get("workflow_files_to_modify", [])
        all_files = files_to_modify + workflow_files
        
        apply_result = self.git_agent._apply_changes(all_files, repo_path)
        if not apply_result.success:
            context["git_error"] = apply_result.error
            return context
        
        # Commit with retry message
        retry_num = context.get("retry_count", 1)
        commit_msg = f"fix: Retry fix (attempt {retry_num})\n\nAuto-generated fix after verification failure"
        commit_result = self.git_agent._commit_changes(commit_msg, repo_path)
        
        if not commit_result.success:
            context["git_error"] = commit_result.error
            return context
        
        # Force push to update the branch
        push_result = self.git_agent._run_git(["push", "-f", "origin", branch_name], cwd=repo_path)
        
        if not push_result.success:
            context["git_error"] = push_result.error
            return context
        
        context["git_operations_done"] = True
        self.log(f"Updated branch {branch_name} with new fixes")
        
        return context
