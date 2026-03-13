"""
Polling service for monitoring GitHub Actions workflows
"""

import time
import signal
from typing import List, Optional, Callable
from datetime import datetime, timezone
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from src.github_client import GitHubClient
from src.config import config
from src.models import WorkflowRun, WorkflowFailure

console = Console()


class WorkflowPoller:
    """
    Polls GitHub Actions for workflow status and detects failures
    """

    def __init__(
        self,
        github_client: GitHubClient,
        poll_interval: int = 30,
        on_failure: Optional[Callable[[WorkflowFailure], None]] = None
    ):
        self.client = github_client
        self.poll_interval = poll_interval
        self.on_failure = on_failure
        self.running = False
        self.seen_run_ids: set = set()
        self.console = Console()

        # Set up signal handler for graceful shutdown
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

    def _signal_handler(self, signum, frame):
        """Handle shutdown signals gracefully"""
        self.running = False
        self.console.print("\n[yellow]Shutting down...[/yellow]")

    def get_failed_runs_since(self, since_minutes: int = 60, show_all: bool = False) -> List[WorkflowRun]:
        """Get workflow runs that failed in the last N minutes"""
        # For simplicity, we'll get recent runs and filter
        runs = self.client.get_workflow_runs(status="completed", limit=20)

        failed_runs = []
        for run in runs:
            if run.conclusion == "failure":
                # Check if this is a new failure we haven't seen
                if run.id not in self.seen_run_ids:
                    # Also check if it's recent
                    if show_all:
                        # Show all failures without time filter
                        failed_runs.append(run)
                    else:
                        # Make both datetimes timezone-aware for comparison
                        now = datetime.now(timezone.utc)
                        run_time = run.updated_at
                        if run_time.tzinfo is None:
                            run_time = run_time.replace(tzinfo=timezone.utc)
                        age_minutes = (now - run_time).total_seconds() / 60
                        if age_minutes <= since_minutes:
                            failed_runs.append(run)

        return failed_runs

    def start_polling(self, branch: Optional[str] = None):
        """
        Start polling for workflow failures

        Args:
            branch: Optional branch to filter by
        """
        self.running = True
        self.console.print(Panel.fit(
            "[bold cyan]CI/CD Pipeline Doctor[/bold cyan]\n"
            f"Monitoring: {config.github_repo_full_name}\n"
            f"Poll interval: {self.poll_interval}s\n"
            f"Press Ctrl+C to stop",
            border_style="cyan"
        ))

        # First, show all current failures
        failed_runs = self.get_failed_runs_since(since_minutes=60, show_all=True)
        
        for run in failed_runs:
            self.console.print(f"\n[bold yellow]⚠ Existing failure detected![/bold yellow]")
            self.console.print(f"  Workflow: {run.name}")
            self.console.print(f"  Branch: {run.head_branch}")
            self.console.print(f"  Commit: {run.head_sha[:7]}")
            self.console.print(f"  URL: {run.html_url}")
            
            # Mark as seen
            self.seen_run_ids.add(run.id)
            
            # Get full failure details
            if self.on_failure:
                failure = self.client.get_workflow_failure(run.id)
                self.on_failure(failure)

        if not failed_runs:
            self.console.print("\n[green]✓ No existing failures found[/green]")

        self.console.print("\n[cyan]Now monitoring for new failures...[/cyan]\n")

        while self.running:
            try:
                # Check for new failures (only recent ones)
                failed_runs = self.get_failed_runs_since(since_minutes=5)

                for run in failed_runs:
                    self.console.print(f"\n[bold red]⚠ New failure detected![/bold red]")
                    self.console.print(f"  Workflow: {run.name}")
                    self.console.print(f"  Branch: {run.head_branch}")
                    self.console.print(f"  Commit: {run.head_sha[:7]}")
                    self.console.print(f"  URL: {run.html_url}")

                    # Mark as seen
                    self.seen_run_ids.add(run.id)

                    # Get full failure details
                    if self.on_failure:
                        failure = self.client.get_workflow_failure(run.id)
                        self.on_failure(failure)

            except Exception as e:
                self.console.print(f"[red]Error during polling: {e}[/red]")

            # Sleep until next poll
            for i in range(self.poll_interval):
                if not self.running:
                    break
                time.sleep(1)

    def get_recent_failures(self, limit: int = 5) -> List[WorkflowFailure]:
        """
        Get recent workflow failures without continuous polling

        Args:
            limit: Maximum number of failures to return

        Returns:
            List of WorkflowFailure objects
        """
        failures = []
        runs = self.client.get_workflow_runs(status="completed", limit=limit * 2)

        count = 0
        for run in runs:
            if count >= limit:
                break

            if run.conclusion == "failure":
                failure = self.client.get_workflow_failure(run.id)
                failures.append(failure)
                count += 1

        return failures


def display_failure(failure: WorkflowFailure):
    """Display a workflow failure in a formatted way"""
    console = Console()

    # Display summary
    console.print(Panel.fit(
        f"[bold red]Workflow Failed: {failure.workflow_run.name}[/bold red]\n"
        f"[dim]Branch: {failure.workflow_run.head_branch} | "
        f"Commit: {failure.workflow_run.head_sha[:7]}[/dim]",
        border_style="red"
    ))

    # Display failed jobs
    table = Table(title="Failed Jobs")
    table.add_column("Job Name", style="cyan")
    table.add_column("Status", style="red")

    for job in failure.failed_jobs:
        table.add_row(job.name, job.conclusion or "unknown")

    console.print(table)

    # Display job logs
    console.print("\n[bold yellow]Job Logs:[/bold yellow]")

    for job_id, logs in failure.job_logs.items():
        job_name = next((j.name for j in failure.failed_jobs if j.id == job_id), "Unknown")
        console.print(f"\n[cyan]--- {job_name} ---[/cyan]")
        # Show last 200 lines of logs
        log_lines = logs.split('\n')
        display_logs = log_lines[-200:] if len(log_lines) > 200 else log_lines

        for line in display_logs:
            # Highlight error lines
            if 'error' in line.lower() or 'failed' in line.lower():
                console.print(f"[red]{line}[/red]")
            else:
                console.print(f"[dim]{line}[/dim]")
