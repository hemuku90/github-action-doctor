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
        """Get workflow fix suggestions - checks for common issues first"""
        logs_lower = logs.lower()
        
        # Check for rate limiting / 403 Forbidden
        if "rate limit" in logs_lower or "403" in logs or "forbidden" in logs_lower:
            return [{
                "path": ".github/workflows/ci.yml",
                "type": "modify",
                "description": "Add GitHub token to avoid API rate limiting",
                "new_code": '''name: CI
on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.x'
      - name: Install dependencies
        run: |
          pip install -r requirements.txt
      - name: Run tests
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: |
          pip install pytest pytest-cov
          pytest --cov=. --cov-report=xml
'''
            }]
        
        # Check for timeout issues
        if "timeout" in logs_lower:
            return [{
                "path": ".github/workflows/ci.yml",
                "type": "modify", 
                "description": "Increase timeout for long-running tests",
                "new_code": '''name: CI
on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.x'
      - name: Install dependencies
        run: |
          pip install -r requirements.txt
      - name: Run tests
        run: |
          pip install pytest pytest-cov
          pytest --timeout=300
'''
            }]
        
        # Check for permission issues
        if "permission" in logs_lower or "denied" in logs_lower:
            return [{
                "path": ".github/workflows/ci.yml",
                "type": "modify",
                "description": "Add required permissions for workflow",
                "new_code": '''name: CI
on: [push, pull_request]

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      pull-requests: write
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.x'
      - name: Run tests
        run: |
          pip install pytest
          pytest
'''
            }]
        
        # Check for pytest not found
        if "pytest" in logs_lower and "command not found" in logs_lower:
            return [{
                "path": ".github/workflows/ci.yml",
                "type": "modify",
                "description": "Install pytest before running tests",
                "new_code": '''name: CI
on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.x'
      - name: Install dependencies
        run: |
          pip install -r requirements.txt
          pip install pytest pytest-cov
      - name: Run tests
        run: pytest -v
'''
            }]
        
        # Check for coverage threshold
        if "coverage" in logs_lower and ("below" in logs_lower or "failed" in logs_lower):
            return [{
                "path": ".github/workflows/ci.yml",
                "type": "modify",
                "description": "Lower coverage threshold or remove it temporarily",
                "new_code": '''name: CI
on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.x'
      - name: Install dependencies
        run: |
          pip install -r requirements.txt
      - name: Run tests
        run: |
          pip install pytest pytest-cov
          pytest --cov=. --cov-report=xml --cov-fail-under=0
'''
            }]
        
        # Default: use LLM for analysis
        return self._get_llm_suggestions(logs)
    
    def _get_llm_suggestions(self, logs: str) -> List[Dict]:
        """Get suggestions from LLM"""
        try:
            llm = self.get_llm()
            
            prompt = """You are a GitHub Actions expert. This workflow failed. 
Provide a complete working CI workflow YAML file that would fix the issues.

Error logs:
""" + logs + """

Return ONLY a JSON array with one object:
[{"path": ".github/workflows/ci.yml", "type": "modify", "description": "fix description", "new_code": "complete yaml content"}]

Only return JSON, no other text."""
            
            response = llm.chat([
                {"role": "user", "content": prompt}
            ], max_tokens=3000)
            
            import json
            try:
                start = response.find('[')
                end = response.rfind(']') + 1
                if start >= 0 and end > start:
                    return json.loads(response[start:end])
            except:
                pass
            
            return []
            
        except Exception as e:
            self.log(f"Error getting LLM suggestions: {e}")
            return []
