"""
Coordinator agent - Orchestrates all sub-agents for automatic fixing
"""

from typing import Dict, Any, List
from src.agents.base import BaseAgent
from src.agents.code_fixer import CodeFixerAgent
from src.agents.workflow_fixer import WorkflowFixerAgent
from src.agents.git_agent import GitAgent
from src.agents.pr_agent import PRAgent
from src.github_client import GitHubClient


class CoordinatorAgent(BaseAgent):
    """
    Coordinator that orchestrates multiple agents to:
    1. Analyze the failure
    2. Generate fixes
    3. Create hotfix branch
    4. Apply changes
    5. Push and create PR
    """
    
    def __init__(self, github_client: GitHubClient = None):
        super().__init__("Coordinator")
        
        # Initialize sub-agents
        self.code_fixer = CodeFixerAgent()
        self.workflow_fixer = WorkflowFixerAgent()
        self.git_agent = GitAgent()
        self.pr_agent = PRAgent(github_client)
        
        self.github_client = github_client
    
    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute the full agentic flow
        
        Args:
            context: Initial context with failure information
            
        Returns:
            Updated context with results from all agents
        """
        self.log("Starting coordinator flow...")
        
        # Step 1: Run code fixer agent if applicable
        if self.code_fixer.can_handle(context):
            self.log("Running CodeFixer agent...")
            context = self.code_fixer.execute(context)
        else:
            self.log("CodeFixer not needed for this error type")
        
        # Step 2: Run workflow fixer agent if applicable
        if self.workflow_fixer.can_handle(context):
            self.log("Running WorkflowFixer agent...")
            context = self.workflow_fixer.execute(context)
        else:
            self.log("WorkflowFixer not needed for this error type")
        
        # Check if any fixes were identified
        has_fixes = context.get("code_fix_needed") or context.get("workflow_fix_needed")
        
        if not has_fixes:
            self.log("No automatic fixes identified")
            context["fix_applied"] = False
            return context
        
        # Step 3: Run Git agent to create branch and apply fixes
        self.log("Running GitAgent to apply fixes...")
        context = self.git_agent.execute(context)
        
        if not context.get("git_operations_done"):
            self.log(f"Git operations failed: {context.get('git_error')}")
            return context
        
        # Step 4: Run PR agent to create pull request
        self.log("Running PRAgent to create PR...")
        context = self.pr_agent.execute(context)
        
        context["fix_applied"] = context.get("pr_created", False)
        
        self.log("Coordinator flow complete!")
        
        return context
    
    def execute_with_approval(
        self,
        context: Dict[str, Any],
        approval_callback=None
    ) -> Dict[str, Any]:
        """
        Execute the flow with human approval at key steps
        
        Args:
            context: Initial context with failure information
            approval_callback: Function to get user approval
                Should return True/False or the user's response
                
        Returns:
            Updated context with results
        """
        self.log("Starting coordinator flow with approval...")
        
        # Analyze first (no approval needed)
        if self.code_fixer.can_handle(context):
            context = self.code_fixer.execute(context)
        
        if self.workflow_fixer.can_handle(context):
            context = self.workflow_fixer.execute(context)
        
        has_fixes = context.get("code_fix_needed") or context.get("workflow_fix_needed")
        
        if not has_fixes:
            context["fix_applied"] = False
            return context
        
        # Show proposed changes and ask for approval
        if approval_callback:
            approved = approval_callback(context)
            if not approved:
                self.log("User rejected the proposed changes")
                context["approval_rejected"] = True
                return context
        
        # Apply fixes
        context = self.git_agent.execute(context)
        
        if not context.get("git_operations_done"):
            return context
        
        # Ask for approval before creating PR
        if approval_callback:
            approved = approval_callback(context, stage="pr")
            if not approved:
                self.log("User rejected creating PR")
                context["pr_approval_rejected"] = True
                return context
        
        # Create PR
        context = self.pr_agent.execute(context)
        
        context["fix_applied"] = context.get("pr_created", False)
        
        return context
