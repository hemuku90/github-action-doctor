# CI/CD Pipeline Doctor 🤖🩺

An AI-powered agent that analyzes GitHub Actions workflow failures, diagnoses root causes, and provides actionable recommendations.

## Features

- 🔍 **Fetch GitHub Actions workflow failures** via API
- 📊 **Long polling** for real-time failure detection
- 🤖 **AI-powered analysis** using OpenRouter LLMs
- 💬 **Rich CLI interface** with colorful output

## Quick Start

### 1. Clone and Install

```bash
# Install dependencies
pip install -r requirements.txt
```

### 2. Configure

```bash
# Copy the example environment file
cp .env.example .env

# Edit .env with your settings:
# - GITHUB_TOKEN: Your GitHub Personal Access Token
# - GITHUB_OWNER: Your GitHub username or organization
# - GITHUB_REPO: Your repository name
# - OPENROUTER_API_KEY: Your OpenRouter API key (free at openrouter.ai)
```

#### Getting a GitHub Token

1. Go to GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic)
2. Generate new token with `repo` and `workflow` scopes

#### Getting an OpenRouter API Key

1. Go to [OpenRouter](https://openrouter.ai/) and sign up
2. Copy your API key from the dashboard
3. Add it to your `.env` file

### 3. Run Commands

```bash
# Check configuration
python -m src.main status

# Check recent failures
python -m src.main check --limit 5

# Analyze a specific run with AI
python -m src.main analyze 123456789

# Start continuous monitoring
python -m src.main monitor --interval 30
```

## CLI Commands

| Command | Description |
|---------|-------------|
| `check` | Check recent workflow failures |
| `analyze` | Analyze a failure with AI |
| `monitor` | Start continuous monitoring |
| `run` | Analyze a specific workflow run |
| `status` | Show configuration status |

## Project Structure

```
src/
├── __init__.py       # Package init
├── config.py         # Configuration management
├── models.py         # Data models
├── github_client.py  # GitHub API client
├── poller.py         # Workflow polling service
├── llm_client.py     # OpenRouter LLM client
├── agent/            # Langgraph agent
│   ├── __init__.py
│   ├── state.py
│   ├── nodes.py
│   └── graph.py
└── main.py           # CLI entry point
```

---

Built with ❤️ using Python, PyGithub, and Rich
