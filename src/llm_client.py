"""
OpenRouter LLM client for CI/CD Pipeline Doctor
Provides AI-powered analysis of workflow failures
"""

import json
from typing import List, Optional, Dict, Any
from openrouter import OpenRouter
from openrouter.components import usermessage, systemmessage

from src.config import config


class LLMClient:
    """
    Client for interacting with OpenRouter LLMs
    Provides chat completion and prompt management
    """

    # Recommended free models on OpenRouter
    AVAILABLE_MODELS = {
        "qwen": "openrouter/qwen/Qwen2.5-72B-Instruct",
        "llama": "openrouter/meta-llama/Llama-3.1-8B-Instruct",
        "haiku": "openrouter/anthropic/claude-3-haiku",
        "gemma": "openrouter/google/gemma-2-27b-it",
    }

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        """
        Initialize the LLM client
        
        Args:
            api_key: OpenRouter API key (defaults to config)
            model: Model to use (defaults to config)
        """
        self.api_key = api_key or config.OPENROUTER_API_KEY
        self.model = model or config.OPENROUTER_MODEL
        
        if not self.api_key:
            raise ValueError("OpenRouter API key is required. Set OPENROUTER_API_KEY in .env")
        
        # Initialize OpenRouter client
        self.client = OpenRouter(api_key=self.api_key)

    def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 2000
    ) -> str:
        """
        Send a chat completion request
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            model: Optional model override
            temperature: Sampling temperature (0-2)
            max_tokens: Maximum tokens in response
            
        Returns:
            Response content as string
        """
        model = model or self.model
        
        # Convert message dicts to OpenRouter message types
        openrouter_messages = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            
            if role == "system":
                openrouter_messages.append(systemmessage.SystemMessage(role="system", content=content))
            else:
                openrouter_messages.append(usermessage.UserMessage(role="user", content=content))
        
        try:
            response = self.client.chat.send(
                messages=openrouter_messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens
            )
            # Handle content, reasoning, or neither
            message = response.choices[0].message
            content = message.content
            
            # If content is None but reasoning exists, use reasoning
            if not content and message.reasoning:
                content = message.reasoning
            
            # If still None, return error
            if not content:
                return "Error: Empty response from LLM"
            
            return content
        except Exception as e:
            return f"Error: {str(e)}"

    def analyze_failure(
        self,
        workflow_name: str,
        job_name: str,
        error_logs: str
    ) -> Dict[str, Any]:
        """
        Analyze a workflow failure and provide diagnosis
        
        Args:
            workflow_name: Name of the workflow
            job_name: Name of the failed job
            error_logs: The error logs from the job
            
        Returns:
            Dictionary with diagnosis and recommendations
        """
        system_prompt = """You are a CI/CD expert and DevOps engineer. 
Analyze GitHub Actions workflow failures and provide clear, actionable recommendations.
Your response should be in JSON format with the following structure:
{
    "category": "one of: test_failure, build_failure, dependency_issue, permission_error, network_error, timeout, configuration_error, unknown",
    "root_cause": "1-2 sentence explanation of the root cause",
    "suggested_fix": "specific steps to fix the issue",
    "prevention": "tips to prevent this issue in the future"
}"""

        user_message = f"""Analyze this GitHub Actions workflow failure:

Workflow: {workflow_name}
Job: {job_name}
Error Logs:
```
{error_logs}
```

Provide your analysis in JSON format."""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message}
        ]

        response = self.chat(messages)
        
        # Debug: print what we got
        print(f"[DEBUG] LLM response: {response[:200] if response else 'EMPTY'}")
        
        # Check if response is an error or empty
        if not response or response.startswith("Error:"):
            return {
                "category": "unknown",
                "root_cause": response or "Empty response from LLM",
                "suggested_fix": "",
                "prevention": ""
            }
        
        # Try to parse JSON response
        try:
            # Find JSON in response (in case there's extra text)
            start = response.find('{')
            end = response.rfind('}') + 1
            if start >= 0 and end > start:
                json_str = response[start:end]
                return json.loads(json_str)
        except (json.JSONDecodeError, ValueError):
            pass
        
        # Return raw response if JSON parsing fails
        return {
            "category": "unknown",
            "root_cause": "Could not parse AI response",
            "suggested_fix": response,
            "prevention": ""
        }

    def classify_error(self, error_logs: str) -> str:
        """
        Classify an error into a category
        
        Args:
            error_logs: Error logs to classify
            
        Returns:
            Error category
        """
        system_prompt = """You are a CI/CD expert. Classify the following error into one of these categories:
- test_failure
- build_failure
- dependency_issue
- permission_error
- network_error
- timeout
- configuration_error
- unknown

Respond with just the category name, nothing else."""

        user_message = f"Error logs:\n```\n{error_logs}\n```"

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message}
        ]

        response = self.chat(messages, max_tokens=50)
        return response.strip()

    def get_recommendations(self, error_logs: str, category: str) -> List[str]:
        """
        Get recommendations for fixing an error
        
        Args:
            error_logs: Error logs
            category: Error category
            
        Returns:
            List of recommendation strings
        """
        system_prompt = """You are a DevOps engineer. Provide specific, actionable recommendations to fix this error.
Format your response as a JSON array of strings, e.g., ["recommendation 1", "recommendation 2"]"""

        user_message = f"""Error category: {category}
Error logs:
```
{error_logs}
```

Provide 3-5 specific recommendations to fix this issue."""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message}
        ]

        response = self.chat(messages)
        
        # Try to parse JSON array
        try:
            start = response.find('[')
            end = response.rfind(']') + 1
            if start >= 0 and end > start:
                json_str = response[start:end]
                return json.loads(json_str)
        except (json.JSONDecodeError, ValueError):
            pass
        
        # Return as single item if parsing fails
        return [response]


def get_llm_client() -> LLMClient:
    """Get a configured LLM client instance"""
    return LLMClient()
