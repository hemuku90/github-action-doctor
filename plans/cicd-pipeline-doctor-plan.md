# CI/CD Pipeline Doctor - Implementation Plan

## Project Overview
An AI-powered agent that analyzes GitHub Actions workflow failures, diagnoses root causes, and provides actionable recommendations using Langgraph and free LLMs (OpenRouter).

## User Requirements
- **Language**: Python
- **LLM**: OpenRouter (free tier) - prefer open-source models
- **Data Source**: GitHub Actions workflow logs/errors
- **Polling**: Long polling for workflow status (simple start)
- **Approach**: Build incrementally, MVP first

---

## Architecture

```mermaid
flowchart TD
    A[GitHub Actions] -->|Webhooks/Polling| B[Workflow Monitor]
    B --> C[Langgraph Agent]
    C --> D[OpenRouter LLM]
    D --> E[Diagnosis & Recommendations]
    E --> F[User/Action]
```

---

## Step-by-Step Implementation Plan

### Step 1: GitHub Actions Polling Service (MVP)
**Goal**: Fetch workflow runs and their failure logs

**Tasks**:
- [ ] Set up GitHub API client using `PyGithub` or raw `requests`
- [ ] Implement polling mechanism to check workflow status
- [ ] Fetch job logs for failed workflows
- [ ] Store logs locally (JSON files for simplicity)

**Key Files**:
```
src/
  github_client.py      # GitHub API interactions
  poller.py            # Long polling service
  models.py            # Data models for workflow runs
```

**GitHub API Endpoints**:
- `GET /repos/{owner}/{repo}/actions/runs` - List workflow runs
- `GET /repos/{owner}/{repo}/actions/runs/{run_id}/logs` - Get logs
- `GET /repos/{owner}/{repo}/actions/runs/{run_id}/jobs` - Get jobs

---

### Step 2: OpenRouter Integration (MVP)
**Goal**: Connect to free LLMs via OpenRouter

**Tasks**:
- [ ] Create OpenRouter API client
- [ ] Set up configuration for selecting models
- [ ] Implement chat completion wrapper
- [ ] Test with free models (Qwen, Llama, etc.)

**Recommended Free Models on OpenRouter**:
| Model | Context | Best For |
|-------|---------|----------|
| Qwen/Qwen2.5-72B-Instruct | 32K | Code analysis |
| meta-llama/Llama-3.1-8B-Instruct | 128K | General reasoning |
| anthropic/claude-3-haiku | 200K | Fast, cheap |
| google/gemma-2-27b-it | 8K | Code understanding |

**Key Files**:
```
src/
  llm_client.py        # OpenRouter wrapper
  config.py            # API keys, model settings
```

---

### Step 3: Langgraph Workflow (MVP)
**Goal**: Build agentic pipeline for log analysis

**Tasks**:
- [ ] Define state schema for workflow
- [ ] Create nodes: fetch_logs → analyze → diagnose → recommend
- [ ] Set up Langgraph compiled graph
- [ ] Implement human-in-the-loop for approval

**Langgraph State**:
```python
class PipelineState(TypedDict):
    workflow_url: str
    workflow_name: str
    failure_logs: str
    error_summary: str
    diagnosis: str
    recommendations: List[str]
    approved_actions: List[str]
```

**Key Files**:
```
src/
  agent/
    __init__.py
    state.py          # State definition
    nodes.py          # Graph nodes
    graph.py          # Compiled Langgraph
```

---

### Step 4: Full Pipeline Integration (MVP)
**Goal**: Connect all components into working system

**Tasks**:
- [ ] Create main entry point
- [ ] Add environment variable configuration
- [ ] Implement error handling
- [ ] Add basic CLI interface

---

## Project Structure

```
cicd-pipeline-doctor/
├── .env.example              # Environment template
├── requirements.txt          # Dependencies
├── README.md                 # Documentation
├── src/
│   ├── __init__.py
│   ├── config.py             # Configuration
│   ├── github_client.py      # GitHub API client
│   ├── poller.py             # Workflow polling
│   ├── llm_client.py         # OpenRouter LLM client
│   ├── agent/
│   │   ├── __init__.py
│   │   ├── state.py          # Langgraph state
│   │   ├── nodes.py         # Graph nodes
│   │   └── graph.py         # Compiled graph
│   └── main.py              # Entry point
└── tests/
    ├── test_github_client.py
    └── test_agent.py
```

---

## Dependencies

```txt
langgraph>=0.0.20
langchain-core>=0.1.0
openrouter>=0.3.0
PyGithub>=2.1.0
python-dotenv>=1.0.0
httpx>=0.25.0
pydantic>=2.0.0
typer>=0.9.0
rich>=13.0.0
```

---

## Implementation Sequence

### Phase 1: Foundation (Week 1)
1. Set up project structure
2. Implement GitHub client to fetch workflow runs
3. Add basic polling with time intervals

### Phase 2: Intelligence (Week 2)
1. Integrate OpenRouter for LLM calls
2. Build prompt templates for log analysis
3. Test with sample failure logs

### Phase 3: Agentic (Week 3)
1. Create Langgraph state and nodes
2. Implement multi-step diagnosis workflow
3. Add recommendations generation

### Phase 4: Polish (Week 4)
1. Add CLI interface
2. Error handling and logging
3. Unit tests

---

## Sample Prompts for LLM

### Error Classification
```
You are a CI/CD expert. Analyze this GitHub Actions workflow failure:

Workflow: {workflow_name}
Job: {job_name}
Error Log:
{error_logs}

Classify the failure into one of these categories:
- test_failure
- build_failure
- dependency_issue
- permission_error
- network_error
- timeout
- configuration_error
- unknown

Respond with just the category name.
```

### Root Cause Analysis
```
You are a DevOps engineer. Analyze this GitHub Actions failure and identify the root cause:

Error: {error_message}
Logs:
{relevant_logs}

Provide:
1. Root cause (1-2 sentences)
2. Suggested fix
3. Prevention tips
```

---

## Next Steps

1. **Approve this plan** → I'll switch to Code mode and start implementing
2. **First deliverable**: Basic GitHub client + polling that fetches failed workflow logs

Which phase would you like to start with?