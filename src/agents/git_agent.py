"""
Git operations agent - Handles branch creation, commits, and push
"""

import os
import subprocess
import datetime
import shutil
import tempfile
from typing import Dict, Any, List, Optional
from src.agents.base import BaseAgent, AgentResult


class GitAgent(BaseAgent):
    """
    Agent that handles Git operations: branch creation, commits, push
    Operates on the target repository where the workflow failed
    """
    
    def __init__(self, repo_path: str = None, repo_url: str = None, github_token: str = None):
        super().__init__("GitAgent")
        self.repo_path = repo_path  # Path to local repo (if already cloned)
        self.repo_url = repo_url    # URL to clone from
        self.github_token = github_token
        self.temp_dir = None
    
    def _get_repo_path(self) -> str:
        """Get the repository path, cloning if necessary"""
        if self.repo_path:
            self.log(f"Using existing repo path: {self.repo_path}")
            return self.repo_path
        
        if self.temp_dir:
            self.log(f"Using temp directory: {self.temp_dir}")
            return self.temp_dir
        
        # Clone the repo to a temp directory
        if self.repo_url and self.github_token:
            self.temp_dir = tempfile.mkdtemp(prefix="cicd_fix_")
            self.log(f"Cloning repository to temp directory: {self.temp_dir}")
            clone_url = self.repo_url.replace("https://", f"https://oauth2:{self.github_token}@")
            result = self._run_git(["clone", clone_url, self.temp_dir])
            if not result.success:
                self.log("Clone with token failed, trying without token (public repo)...")
                # Try without token (public repo)
                result = self._run_git(["clone", self.repo_url, self.temp_dir])
            if result.success:
                self.log(f"✓ Repository cloned successfully")
                return self.temp_dir
            else:
                self.log(f"✗ Clone failed: {result.error}")
        
        # Fall back to current directory
        self.log("Falling back to current directory")
        return os.getcwd()
    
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
                - 'repo_url': URL of the target repository
                - 'github_token': GitHub token for cloning/pushing
                
        Returns:
            Updated context with 'branch_created', 'commit_done', 'push_done'
        """
        self.log("Starting Git operations...")
        
        # Get repo info from context
        repo_url = context.get("repo_url")
        github_token = context.get("github_token") or context.get("GITHUB_TOKEN")
        
        if repo_url:
            self.repo_url = repo_url
        if github_token:
            self.github_token = github_token
        
        files_to_modify = context.get("files_to_modify", [])
        workflow_files = context.get("workflow_files_to_modify", [])
        
        all_files = files_to_modify + workflow_files
        
        if not all_files:
            self.log("No files to modify")
            context["git_operations_done"] = False
            return context
        
        # Get repo path (clone if needed)
        repo_path = self._get_repo_path()
        self.log(f"Working in: {repo_path}")
        
        # Generate branch name
        branch_name = context.get("branch_name") or self._generate_branch_name(context)
        
        # Show files that will be modified
        self.log(f"Files to modify: {len(all_files)} file(s)")
        for f in all_files:
            self.log(f"  - {f.get('path', 'unknown')}")
        
        # Create branch
        self.log(f"Creating branch: {branch_name}")
        branch_result = self._create_branch(branch_name, repo_path)
        if not branch_result.success:
            context["git_error"] = branch_result.error
            return context
        
        context["branch_name"] = branch_name
        context["branch_created"] = True
        self.log(f"✓ Created branch: {branch_name}")
        
        # Apply file changes
        self.log("Applying file changes...")
        apply_result = self._apply_changes(all_files, repo_path)
        if not apply_result.success:
            context["git_error"] = apply_result.error
            return context
        
        # Show the diff
        self.log("Showing changes:")
        diff_result = self._run_git(["diff"], cwd=repo_path)
        if diff_result.success and diff_result.message:
            # Show first 50 lines of diff
            diff_lines = diff_result.message.split('\n')[:50]
            for line in diff_lines:
                self.log(f"  {line}")
            total_lines = len(diff_result.message.split('\n'))
            if total_lines > 50:
                self.log(f"  ... ({total_lines - 50} more lines)")
        
        # Commit changes
        commit_message = context.get("commit_message") or self._generate_commit_message(context)
        self.log(f"Committing with message: {commit_message}")
        commit_result = self._commit_changes(commit_message, repo_path)
        if not commit_result.success:
            context["git_error"] = commit_result.error
            return context
        
        context["commit_done"] = True
        context["commit_message"] = commit_message
        self.log(f"✓ Committed changes")
        
        # Show commit info
        show_result = self._run_git(["show", "--stat"], cwd=repo_path)
        if show_result.success:
            self.log(f"Commit details:\n{show_result.message}")
        
        # Push to remote
        self.log(f"Pushing to origin/{branch_name}...")
        push_result = self._push_branch(branch_name, repo_path)
        if not push_result.success:
            context["git_error"] = push_result.error
            return context
        
        # Store commit SHA for verification
        if hasattr(push_result, 'commit_sha') and push_result.commit_sha:
            context["commit_sha"] = push_result.commit_sha
            self.log(f"✓ Pushed commit: {push_result.commit_sha}")
        
        context["push_done"] = True
        self.log(f"✓ Pushed branch to remote: {branch_name}")
        
        context["git_operations_done"] = True
        
        # Cleanup temp directory
        self._cleanup()
        
        return context
    
    def _cleanup(self):
        """Clean up temp directory"""
        if self.temp_dir and os.path.exists(self.temp_dir):
            try:
                shutil.rmtree(self.temp_dir)
            except:
                pass
    
    def __del__(self):
        """Cleanup on deletion"""
        self._cleanup()
    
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
    
    def _run_git(self, args: List[str], cwd: str = None) -> AgentResult:
        """Run a git command"""
        working_dir = cwd or self.repo_path or os.getcwd()
        try:
            result = subprocess.run(
                ["git"] + args,
                cwd=working_dir,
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
    
    def _create_branch(self, branch_name: str, cwd: str = None) -> AgentResult:
        """Create a new branch"""
        working_dir = cwd or self.repo_path or os.getcwd()
        # Check if branch exists
        check = self._run_git(["rev-parse", "--verify", branch_name], cwd=working_dir)
        if check.success:
            # Branch exists, delete it first
            self._run_git(["branch", "-D", branch_name], cwd=working_dir)
        
        # Create and checkout new branch
        return self._run_git(["checkout", "-b", branch_name], cwd=working_dir)
    
    def _apply_changes(self, files: List[Dict], cwd: str = None) -> AgentResult:
        """Apply file changes"""
        working_dir = cwd or self.repo_path or os.getcwd()
        for file_info in files:
            file_path = file_info.get("path")
            new_code = file_info.get("new_code")
            
            if not file_path or not new_code:
                continue
            
            try:
                full_path = os.path.join(working_dir, file_path)
                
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
    
    def _commit_changes(self, message: str, cwd: str = None) -> AgentResult:
        """Commit the changes"""
        working_dir = cwd or self.repo_path or os.getcwd()
        # Add all files
        add_result = self._run_git(["add", "-A"], cwd=working_dir)
        if not add_result.success:
            return add_result
        
        # Check if there are changes to commit
        status = self._run_git(["status", "--porcelain"], cwd=working_dir)
        if not status.message:
            return AgentResult(success=False, error="No changes to commit")
        
        # Commit
        return self._run_git(["commit", "-m", message], cwd=working_dir)
    
    def _push_branch(self, branch_name: str, cwd: str = None) -> AgentResult:
        """Push the branch to remote and return commit SHA"""
        working_dir = cwd or self.repo_path or os.getcwd()
        push_result = self._run_git(["push", "-u", "origin", branch_name], cwd=working_dir)
        
        if not push_result.success:
            return push_result
        
        # Get the commit SHA that was pushed
        sha_result = self._run_git(["rev-parse", "HEAD"], cwd=working_dir)
        if sha_result.success:
            push_result.commit_sha = sha_result.message.strip()
        
        return push_result
