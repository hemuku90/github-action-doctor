"""
Code fixer agent - Analyzes and fixes code errors
"""

import os
import re
from typing import Dict, Any, List, Optional
from src.agents.base import BaseAgent, AgentResult
from src.llm_client import get_llm_client


class CodeFixerAgent(BaseAgent):
    """
    Agent that analyzes code errors and suggests fixes
    """
    
    def __init__(self):
        super().__init__("CodeFixer")
        self.llm_client = None
    
    def get_llm(self):
        if self.llm_client is None:
            self.llm_client = get_llm_client()
        return self.llm_client
    
    def can_handle(self, context: Dict[str, Any]) -> bool:
        """Check if this is a code-related error"""
        error_type = context.get("error_type", "").lower()
        category = context.get("category", "").lower()
        
        code_categories = [
            "test_failure", "build_failure", "dependency_issue",
            "configuration_error", "syntax_error", "import_error"
        ]
        
        return any(cat in category for cat in code_categories)
    
    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Analyze code error and determine fix
        
        Args:
            context: Must contain 'failure_logs', 'error_type', 'category'
            
        Returns:
            Updated context with 'fix_suggestions', 'files_to_modify'
        """
        self.log("Analyzing code error...")
        
        logs = context.get("failure_logs", "")
        category = context.get("category", "unknown")
        
        # Get relevant code context from logs
        error_files = self._extract_error_files(logs)
        
        # Ask LLM for fix suggestions
        fix_suggestions = self._get_fix_suggestions(logs, category, error_files)
        
        # Determine which files need modification
        files_to_modify = self._determine_files_to_modify(fix_suggestions, error_files)
        
        context["fix_suggestions"] = fix_suggestions
        context["files_to_modify"] = files_to_modify
        context["code_fix_needed"] = len(files_to_modify) > 0
        
        self.log(f"Identified {len(files_to_modify)} files to modify")
        
        return context
    
    def _extract_error_files(self, logs: str) -> List[Dict[str, str]]:
        """Extract file paths from error logs"""
        files = []
        
        # Common patterns for file:line in errors
        patterns = [
            r"File\s+\"([^\"]+)\",\s+line\s+(\d+)",
            r"([^\s]+\.py):(\d+):",
            r"Error in\s+([^\s]+\.py)",
            r"module\s+'([^']+)'",
        ]
        
        for pattern in patterns:
            matches = re.finditer(pattern, logs)
            for match in matches:
                if match.lastindex >= 1:
                    file_path = match.group(1)
                    line = match.group(2) if match.lastindex >= 2 else None
                    
                    # Filter to relevant source files
                    if file_path and not any(x in file_path for x in ["/usr/", ".venv/", "site-packages"]):
                        files.append({
                            "path": file_path,
                            "line": line,
                            "context": self._extract_context_around_error(logs, file_path, line)
                        })
        
        return files[:5]  # Limit to 5 files
    
    def _extract_context_around_error(self, logs: str, file_path: str, line: str) -> str:
        """Extract lines around the error from logs"""
        lines = logs.split('\n')
        context_lines = []
        
        for line in lines:
            if file_path in line:
                context_lines.append(line)
        
        return '\n'.join(context_lines[:10])
    
    def _get_fix_suggestions(self, logs: str, category: str, error_files: List[Dict]) -> List[Dict]:
        """Get fix suggestions from LLM"""
        llm = self.get_llm()
        
        system_prompt = """You are a code expert. Analyze the error and provide specific fix suggestions.
Return a JSON array of fix objects with this structure:
[{
    "file": "path/to/file.py",
    "type": "create|modify|delete",
    "description": "What to do",
    "original_code": "code to replace (if modify)",
    "new_code": "new code (if modify or create)",
    "line": "approximate line number"
}]"""

        user_message = f"""Error category: {category}
Error logs:
```
{logs[:5000]}
```

Identify the files that need changes and provide specific code fixes."""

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
            
            # Return as text suggestion if JSON parsing fails
            return [{"type": "text", "suggestion": response}]
            
        except Exception as e:
            self.log(f"Error getting fix suggestions: {e}")
            return []
    
    def _determine_files_to_modify(self, fix_suggestions: List[Dict], error_files: List[Dict]) -> List[Dict]:
        """Determine which files need to be modified"""
        files = []
        
        for suggestion in fix_suggestions:
            if isinstance(suggestion, dict):
                file_path = suggestion.get("file")
                if file_path:
                    files.append({
                        "path": file_path,
                        "type": suggestion.get("type", "modify"),
                        "description": suggestion.get("description", ""),
                        "original_code": suggestion.get("original_code", ""),
                        "new_code": suggestion.get("new_code", "")
                    })
        
        # Also add files from error analysis
        for ef in error_files:
            path = ef.get("path")
            if path and not any(f["path"] == path for f in files):
                files.append({
                    "path": path,
                    "type": "analyze",
                    "description": "Error detected in this file"
                })
        
        return files
