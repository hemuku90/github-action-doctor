"""
Workflow fixer agent - Analyzes and fixes GitHub Actions workflow errors
"""

import os
import re
from typing import Dict, Any, List
from src.agents.base import BaseAgent
from src.llm_client import get_llm_client


class WorkflowFixerAgent(BaseAgent):
    """
    Agent that analyzes GitHub Actions workflow errors and suggests fixes
    """
    
    def __init__(self):
        super().__init__("WorkflowFixer")
        self.llm_client = None
    
    def get_llm(self):
        if self.llm_client is None:
            self.llm_client = get_llm_client()
        return self.llm_client
    
    def can_handle(self, context: Dict[str, Any]) -> bool:
        """Check if this is a workflow-related error"""
        category = context.get("category", "").lower()
        
        workflow_categories = [
            "workflow", "github actions", "ci", "yaml",
            "github_token", "permission", "action"
        ]
        
        logs = context.get("failure_logs", "").lower()
        
        return any(cat in category for cat in workflow_categories) or \
               any(cat in logs for cat in ["workflow", ".yml", ".yaml", "actions"])
    
    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Analyze workflow error and determine fix
        
        Args:
            context: Must contain 'failure_logs', 'workflow_name'
            
        Returns:
            Updated context with 'workflow_fix_suggestions', 'workflow_files_to_modify'
        """
        self.log("Analyzing GitHub Actions workflow error...")
        
        logs = context.get("failure_logs", "")
        
        # Get the workflow file content
        workflow_files = self._identify_workflow_files(logs)
        
        # Ask LLM for fix suggestions
        fix_suggestions = self._get_workflow_fix_suggestions(logs, workflow_files)
        
        context["workflow_fix_suggestions"] = fix_suggestions
        context["workflow_files_to_modify"] = fix_suggestions
        context["workflow_fix_needed"] = len(fix_suggestions) > 0
        
        self.log(f"Identified {len(fix_suggestions)} workflow fixes needed")
        
        return context
    
    def _identify_workflow_files(self, logs: str) -> List[Dict[str, str]]:
        """Identify workflow files from logs"""
        files = []
        
        # Look for .yml/.yaml files in workflow paths
        patterns = [
            r"\.github/workflows/([^\s\)]+\.ya?ml)",
            r"workflow[s]?\s+([^\s]+\.ya?ml)",
            r"File:\s+\.github/workflows/([^\s]+)",
        ]
        
        for pattern in patterns:
            matches = re.finditer(pattern, logs)
            for match in matches:
                if match.lastindex >= 1:
                    file_path = f".github/workflows/{match.group(1)}"
                    if file_path not in [f.get("path") for f in files]:
                        files.append({
                            "path": file_path,
                            "type": "workflow"
                        })
        
        return files
    
    def _get_workflow_fix_suggestions(self, logs: str, workflow_files: List[Dict]) -> List[Dict]:
        """Get workflow fix suggestions from LLM"""
        llm = self.get_llm()
        
        system_prompt = """You are a GitHub Actions expert. Analyze the workflow error and provide specific fixes.
Return a JSON array of fix objects with this structure:
[{
    "file": ".github/workflows/filename.yml",
    "type": "modify",
    "description": "What to fix",
    "original_yaml": "original yaml section",
    "new_yaml": "new yaml section",
    "job": "job name if applicable"
}]"""

        user_message = f"""GitHub Actions workflow error:
```
{logs[:5000]}
```

Provide specific YAML fixes for the workflow file."""

        try:
            response = llm.chat([
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message}
            ], max_tokens=3000)
            
            # Parse JSON response
            import json
            try:
                start = response.find('[')
                end = response.rfind(']') + 1
                if start >= 0 and end > start:
                    return json.loads(response[start:end])
            except (json.JSONDecodeError, ValueError):
                pass
            
            return [{"type": "text", "suggestion": response}]
            
        except Exception as e:
            self.log(f"Error getting workflow fix suggestions: {e}")
            return []
