"""
Git operations agent - Handles branch creation, commits, and push
"""

import os
import subprocess
import datetime
from typing import Dict, Any, List, Optional
from src.agents.base import BaseAgent, AgentResult


class GitAgent(BaseAgent):
    """
    Agent that handles Git operations: branch creation, commits, push
    """
    
    def __init__(self, repo_path: str = None):
        super().__init__("GitAgent")
        self.repo_path = repo_path or os.getcwd()
    
    def can_handle(self, context: Dict[str, Any]) -> bool:
        """This agent handles git operations"""
        return True
    
    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute git operations
        
        Args:
            context: Must contain:
                - 'files_to_modify': List of files with changes
                - 'commit_message': Commit message
                - 'branch_name': Name for the hotfix branch
                
        Returns:
            Updated context with 'branch_created', 'commit_done', 'push_done'
        """
        self.log("Starting Git operations...")
        
        files_to_modify = context.get("files_to_modify", [])
        workflow_files = context.get("workflow_files_to_modify", [])
        
        all_files = files_to_modify + workflow_files
        
        if not all_files:
            self.log("No files to modify")
            context["git_operations_done"] = False
            return context
        
        # Generate branch name
        branch_name = context.get("branch_name") or self._generate_branch_name(context)
        
        # Create branch
        branch_result = self._create_branch(branch_name)
        if not branch_result.success:
            context["git_error"] = branch_result.error
            return context
        
        context["branch_name"] = branch_name
        context["branch_created"] = True
        self.log(f"Created branch: {branch_name}")
        
        # Apply file changes
        apply_result = self._apply_changes(all_files)
        if not apply_result.success:
            context["git_error"] = apply_result.error
            return context
        
        # Commit changes
        commit_message = context.get("commit_message") or self._generate_commit_message(context)
        commit_result = self._commit_changes(commit_message)
        if not commit_result.success:
            context["git_error"] = commit_result.error
            return context
        
        context["commit_done"] = True
        context["commit_message"] = commit_message
        self.log(f"Committed changes: {commit_message}")
        
        # Push to remote
        push_result = self._push_branch(branch_name)
        if not push_result.success:
            context["git_error"] = push_result.error
            return context
        
        context["push_done"] = True
        self.log(f"Pushed branch to remote: {branch_name}")
        
        context["git_operations_done"] = True
        
        return context
    
    def _generate_branch_name(self, context: Dict[str, Any]) -> str:
        """Generate a branch name for the hotfix"""
        workflow_name = context.get("workflow_name", "fix")
        category = context.get("category", "error")
        
        # Clean up the name
        workflow_name = workflow_name.lower().replace(" ", "-")[:20]
        category = category.lower().replace("_", "-")[:15]
        
        timestamp = datetime.datetime.now().strftime("%Y%m%d%H%M")
        
        return f"hotfix/{workflow_name}-{category}-{timestamp}"
    
    def _generate_commit_message(self, context: Dict[str, Any]) -> str:
        """Generate a commit message"""
        category = context.get("category", "fix")
        workflow_name = context.get("workflow_name", "workflow")
        
        return f"fix: Resolve {category} in {workflow_name}\n\nAuto-generated fix for CI failure"
    
    def _run_git(self, args: List[str]) -> AgentResult:
        """Run a git command"""
        try:
            result = subprocess.run(
                ["git"] + args,
                cwd=self.repo_path,
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode == 0:
                return AgentResult(
                    success=True,
                    message=result.stdout.strip()
                )
            else:
                return AgentResult(
                    success=False,
                    error=f"Git error: {result.stderr.strip()}"
                )
        except Exception as e:
            return AgentResult(success=False, error=str(e))
    
    def _create_branch(self, branch_name: str) -> AgentResult:
        """Create a new branch"""
        # Check if branch exists
        check = self._run_git(["rev-parse", "--verify", branch_name])
        if check.success:
            # Branch exists, delete it first
            self._run_git(["branch", "-D", branch_name])
        
        # Create and checkout new branch
        return self._run_git(["checkout", "-b", branch_name])
    
    def _apply_changes(self, files: List[Dict]) -> AgentResult:
        """Apply file changes"""
        for file_info in files:
            file_path = file_info.get("path")
            new_code = file_info.get("new_code")
            
            if not file_path or not new_code:
                continue
            
            try:
                full_path = os.path.join(self.repo_path, file_path)
                
                # Ensure directory exists
                os.makedirs(os.path.dirname(full_path), exist_ok=True)
                
                # Write the new code
                with open(full_path, 'w') as f:
                    f.write(new_code)
                
                self.log(f"Applied changes to: {file_path}")
                
            except Exception as e:
                return AgentResult(
                    success=False,
                    error=f"Failed to write {file_path}: {str(e)}"
                )
        
        return AgentResult(success=True)
    
    def _commit_changes(self, message: str) -> AgentResult:
        """Commit the changes"""
        # Add all files
        add_result = self._run_git(["add", "-A"])
        if not add_result.success:
            return add_result
        
        # Check if there are changes to commit
        status = self._run_git(["status", "--porcelain"])
        if not status.message:
            return AgentResult(success=False, error="No changes to commit")
        
        # Commit
        return self._run_git(["commit", "-m", message])
    
    def _push_branch(self, branch_name: str) -> AgentResult:
        """Push the branch to remote"""
        return self._run_git(["push", "-u", "origin", branch_name])
