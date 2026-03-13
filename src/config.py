"""
Configuration management for CI/CD Pipeline Doctor
Loads environment variables and provides configuration to the app
"""

import os
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv

# Load .env file if exists
env_path = Path(__file__).parent.parent / ".env"
load_dotenv(env_path)


class Config:
    """Application configuration loaded from environment variables"""

    # GitHub Configuration
    GITHUB_TOKEN: Optional[str] = os.getenv("GITHUB_TOKEN")
    GITHUB_OWNER: Optional[str] = os.getenv("GITHUB_OWNER")
    GITHUB_REPO: Optional[str] = os.getenv("GITHUB_REPO")

    # OpenRouter Configuration
    OPENROUTER_API_KEY: Optional[str] = os.getenv("OPENROUTER_API_KEY")
    OPENROUTER_MODEL: str = os.getenv("OPENROUTER_MODEL", "openrouter/auto")

    # Polling Configuration
    POLL_INTERVAL: int = int(os.getenv("POLL_INTERVAL", "30"))

    def validate(self) -> bool:
        """Validate required configuration"""
        errors = []

        if not self.GITHUB_TOKEN:
            errors.append("GITHUB_TOKEN is required")
        if not self.GITHUB_OWNER:
            errors.append("GITHUB_OWNER is required")
        if not self.GITHUB_REPO:
            errors.append("GITHUB_REPO is required")

        if errors:
            print("Configuration errors:")
            for error in errors:
                print(f"  - {error}")
            print("\nPlease copy .env.example to .env and fill in the values")
            return False

        return True

    @property
    def github_repo_full_name(self) -> str:
        """Returns full repository name (owner/repo)"""
        return f"{self.GITHUB_OWNER}/{self.GITHUB_REPO}"


# Global config instance
config = Config()
