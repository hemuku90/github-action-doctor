"""
Base agent class for the multi-agent system
"""

from typing import Dict, Any, List, Optional
from abc import ABC, abstractmethod


class BaseAgent(ABC):
    """
    Base class for all agents in the system
    """
    
    def __init__(self, name: str, llm_client=None):
        self.name = name
        self.llm_client = llm_client
    
    @abstractmethod
    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute the agent's task
        
        Args:
            context: Shared context with input data
            
        Returns:
            Updated context with results
        """
        pass
    
    def can_handle(self, context: Dict[str, Any]) -> bool:
        """
        Check if this agent can handle the given context
        
        Args:
            context: Context to check
            
        Returns:
            True if agent can handle, False otherwise
        """
        return True
    
    def log(self, message: str):
        """Log a message"""
        print(f"[{self.name}] {message}")


class AgentResult:
    """Result from an agent execution"""
    
    def __init__(
        self,
        success: bool,
        message: str = "",
        data: Dict[str, Any] = None,
        error: str = None
    ):
        self.success = success
        self.message = message
        self.data = data or {}
        self.error = error
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "message": self.message,
            "data": self.data,
            "error": self.error
        }
