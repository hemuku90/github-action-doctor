"""
CLI interface for CI/CD Pipeline Doctor
"""

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from typing import Optional
from src.config import config
from src.github_client import GitHubClient
from src.poller import WorkflowPoller, display_failure
from src.models import WorkflowFailure
from src.llm_client import get_llm_client
from src.agents.coordinator import CoordinatorAgent

app = typer.Typer(
    name="cicd-doctor",
    help="CI/CD Pipeline Doctor - AI-powered GitHub Actions failure analyzer"
)
console = Console()


@app.command()
def check(
    limit: int = typer.Option(5, help="Number of recent runs to check"),
    branch: Optional[str] = typer.Option(None, help="Filter by branch")
):
    """
    Check recent workflow failures
    """
    if not config.validate():
        raise typer.Exit(1)

    console.print("[cyan]Connecting to GitHub...[/cyan]")

    client = GitHubClient(config.GITHUB_TOKEN)
    poller = WorkflowPoller(client)

    console.print(f"[green]Fetching {limit} recent workflow runs...[/green]\n")

    try:
        failures = poller.get_recent_failures(limit=limit)

        if not failures:
            console.print("[green]✓ No recent workflow failures found![/green]")
            raise typer.Exit(0)

        console.print(f"[yellow]Found {len(failures)} failed workflows[/yellow]\n")

        for i, failure in enumerate(failures, 1):
            console.print(f"\n{'='*60}")
            console.print(f"[bold]Failure #{i}[/bold]")
            display_failure(failure)

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(1)


@app.command()
def monitor(
    interval: int = typer.Option(30, help="Polling interval in seconds"),
    branch: Optional[str] = typer.Option(None, help="Filter by branch"),
    once: bool = typer.Option(False, help="Check once and exit (for testing)")
):
    """
    Start continuous monitoring for workflow failures
    """
    if not config.validate():
        raise typer.Exit(1)

    client = GitHubClient(config.GITHUB_TOKEN)

    def on_failure(failure: WorkflowFailure):
        """Callback when a failure is detected"""
        display_failure(failure)

    poller = WorkflowPoller(
        client,
        poll_interval=interval,
        on_failure=on_failure
    )

    if once:
        # Run once and exit (useful for testing)
        console.print("[cyan]Checking for failures...[/cyan]\n")
        failed_runs = poller.get_failed_runs_since(since_minutes=60, show_all=True)
        
        if not failed_runs:
            console.print("[green]✓ No failures found![/green]")
        else:
            console.print(f"[yellow]Found {len(failed_runs)} failures[/yellow]\n")
            for run in failed_runs:
                failure = client.get_workflow_failure(run.id)
                display_failure(failure)
        return

    try:
        poller.start_polling(branch=branch)
    except KeyboardInterrupt:
        console.print("\n[green]Monitoring stopped.[/green]")
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(1)


@app.command()
def run(
    run_id: int = typer.Argument(..., help="Workflow run ID to analyze")
):
    """
    Analyze a specific workflow run by ID
    """
    if not config.validate():
        raise typer.Exit(1)

    client = GitHubClient(config.GITHUB_TOKEN)

    console.print(f"[cyan]Fetching workflow run #{run_id}...[/cyan]\n")

    try:
        failure = client.get_workflow_failure(run_id)
        display_failure(failure)
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(1)


@app.command()
def analyze(
    run_id: int = typer.Argument(..., help="Workflow run ID to analyze with AI"),
    job_index: int = typer.Option(0, help="Which failed job to analyze (0-indexed)")
):
    """
    Analyze a workflow failure using AI (requires OpenRouter API key)
    """
    if not config.validate():
        raise typer.Exit(1)

    # Check for OpenRouter API key
    if not config.OPENROUTER_API_KEY:
        console.print("[red]OpenRouter API key required for AI analysis![/red]")
        console.print("[yellow]Set OPENROUTER_API_KEY in .env file[/yellow]")
        raise typer.Exit(1)

    client = GitHubClient(config.GITHUB_TOKEN)

    console.print(f"[cyan]Fetching workflow run #{run_id}...[/cyan]\n")

    try:
        failure = client.get_workflow_failure(run_id)
        
        if not failure.failed_jobs:
            console.print("[yellow]No failed jobs found in this run[/yellow]")
            raise typer.Exit(0)

        # Get the job to analyze
        if job_index >= len(failure.failed_jobs):
            console.print(f"[red]Job index {job_index} out of range. Valid: 0-{len(failure.failed_jobs)-1}[/red]")
            raise typer.Exit(1)
        
        job = failure.failed_jobs[job_index]
        job_logs = failure.job_logs.get(job.id, "No logs available")

        console.print(Panel.fit(
            f"[bold cyan]AI Analysis[/bold cyan]\n"
            f"Workflow: {failure.workflow_run.name}\n"
            f"Job: {job.name}",
            border_style="cyan"
        ))

        console.print("\n[yellow]Analyzing with AI...[/yellow]\n")

        # Use the LLM client directly for analysis
        llm = get_llm_client()
        result = llm.analyze_failure(
            failure.workflow_run.name,
            job.name,
            job_logs
        )

        # Display results
        console.print(Panel.fit(
            f"[bold]Category:[/bold] {result.get('category', 'unknown')}\n\n"
            f"[bold]Root Cause:[/bold]\n{result.get('root_cause', 'N/A')}\n\n"
            f"[bold]Suggested Fix:[/bold]\n{result.get('suggested_fix', 'N/A')}\n\n"
            f"[bold]Prevention:[/bold]\n{result.get('prevention', 'N/A')}",
            title="AI Diagnosis",
            border_style="green"
        ))

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(1)


@app.command()
def fix(
    run_id: int = typer.Argument(..., help="Workflow run ID to fix"),
    dry_run: bool = typer.Option(True, help="Dry run - don't push changes"),
    job_index: int = typer.Option(0, help="Which failed job to fix (0-indexed)")
):
    """
    Automatically fix a workflow failure by creating a hotfix branch and PR
    """
    if not config.validate():
        raise typer.Exit(1)

    # Check for required configurations
    if not config.OPENROUTER_API_KEY:
        console.print("[red]OpenRouter API key required for AI analysis![/red]")
        raise typer.Exit(1)

    client = GitHubClient(config.GITHUB_TOKEN)

    console.print(Panel.fit(
        f"[bold cyan]Auto-Fix Mode[/bold cyan]\n"
        f"Workflow Run: #{run_id}\n"
        f"Dry Run: {dry_run}",
        border_style="cyan"
    ))

    try:
        # Get failure details
        failure = client.get_workflow_failure(run_id)
        
        if not failure.failed_jobs:
            console.print("[yellow]No failed jobs found in this run[/yellow]")
            raise typer.Exit(0)

        # Get the job to fix
        if job_index >= len(failure.failed_jobs):
            console.print(f"[red]Job index {job_index} out of range[/red]")
            raise typer.Exit(1)
        
        job = failure.failed_jobs[job_index]
        job_logs = failure.job_logs.get(job.id, "No logs available")

        # Analyze with LLM first
        console.print("\n[yellow]Analyzing failure...[/yellow]")
        llm = get_llm_client()
        result = llm.analyze_failure(
            failure.workflow_run.name,
            job.name,
            job_logs
        )

        console.print(f"[green]Category: {result.get('category', 'unknown')}[/green]")
        console.print(f"[dim]{result.get('root_cause', '')[:100]}...[/dim]")

        # Build context for coordinator
        # Get the repo URL from the workflow run
        repo_url = f"https://github.com/{config.github_repo_full_name}"
        
        context = {
            "workflow_run_id": run_id,
            "workflow_name": failure.workflow_run.name,
            "job_name": job.name,
            "job_id": job.id,
            "failure_logs": job_logs,
            "category": result.get("category", "unknown"),
            "diagnosis": result.get("root_cause", ""),
            "recommendations": [result.get("suggested_fix", "")],
            "dry_run": dry_run,
            "base_branch": "main",
            "repo_url": repo_url,
            "github_token": config.GITHUB_TOKEN
        }

        if dry_run:
            console.print("\n[yellow]Running in dry-run mode - no changes will be made[/yellow]")
            
            # Just analyze without making changes
            from src.agents import CodeFixerAgent, WorkflowFixerAgent
            
            code_fixer = CodeFixerAgent()
            workflow_fixer = WorkflowFixerAgent()
            
            if code_fixer.can_handle(context):
                context = code_fixer.execute(context)
            
            if workflow_fixer.can_handle(context):
                context = workflow_fixer.execute(context)
            
            # Show proposed changes
            console.print("\n[bold]Proposed Changes:[/bold]")
            
            files_to_modify = context.get("files_to_modify", [])
            workflow_files = context.get("workflow_files_to_modify", [])
            
            for f in files_to_modify + workflow_files:
                console.print(f"  - {f.get('path', 'unknown')}: {f.get('description', '')}")
            
            if not files_to_modify and not workflow_files:
                console.print("  No automatic fixes available for this error type")
        else:
            # Run full coordinator
            console.print("\n[yellow]Running agentic flow...[/yellow]")
            
            coordinator = CoordinatorAgent(github_client=client)
            context = coordinator.execute(context)
            
            if context.get("fix_applied"):
                console.print(Panel.fit(
                    f"[bold green]✓ Fix Applied Successfully![/bold green]\n\n"
                    f"Branch: {context.get('branch_name', 'N/A')}\n"
                    f"PR: {context.get('pr_url', 'N/A')}",
                    border_style="green"
                ))
            else:
                console.print(f"[red]Failed to apply fix: {context.get('git_error') or context.get('pr_error')}[/red]")

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(1)


@app.command()
def status():
    """
    Show current configuration status
    """
    console.print("[bold cyan]CI/CD Pipeline Doctor - Configuration[/bold cyan]\n")

    console.print(f"GitHub Repository: {config.github_repo_full_name}")
    console.print(f"GitHub Token: {'✓ Set' if config.GITHUB_TOKEN else '✗ Not set'}")
    console.print(f"OpenRouter API: {'✓ Set' if config.OPENROUTER_API_KEY else '✗ Not set'}")
    console.print(f"Default Model: {config.OPENROUTER_MODEL}")
    console.print(f"Poll Interval: {config.POLL_INTERVAL}s")

    if not config.validate():
        console.print("\n[red]✗ Configuration is incomplete![/red]")
        raise typer.Exit(1)

    console.print("\n[green]✓ Configuration is valid![/green]")


@app.command()
def list_runs(
    limit: int = typer.Option(10, help="Number of runs to show"),
    status: Optional[str] = typer.Option(None, help="Filter by status: completed, in_progress, queued"),
    branch: Optional[str] = typer.Option(None, help="Filter by branch")
):
    """
    List all workflow runs (useful for debugging)
    """
    if not config.validate():
        raise typer.Exit(1)

    client = GitHubClient(config.GITHUB_TOKEN)

    console.print(f"[cyan]Fetching workflow runs from {config.github_repo_full_name}...[/cyan]\n")

    try:
        from src.models import WorkflowRun

        runs = client.get_workflow_runs(status=status, limit=limit)

        if not runs:
            console.print("[yellow]No workflow runs found![/yellow]")
            raise typer.Exit(0)

        # Create a table
        table = Table(title=f"Workflow Runs (showing {len(runs)})", show_lines=True)
        table.add_column("ID", style="dim", width=12)
        table.add_column("Name", style="cyan")
        table.add_column("Branch", style="magenta")
        table.add_column("Status", style="yellow")
        table.add_column("Conclusion", style="red")
        table.add_column("Run #", justify="right")
        table.add_column("Created", style="dim")

        for run in runs:
            # Determine status color
            status_style = "green" if run.status == "completed" else "yellow"
            conclusion_style = "green" if run.conclusion == "success" else "red"

            table.add_row(
                str(run.id),
                run.name,
                run.head_branch,
                f"[{status_style}]{run.status}[/{status_style}]",
                f"[{conclusion_style}]{run.conclusion or 'N/A'}[/{conclusion_style}]",
                str(run.run_number),
                run.created_at.strftime("%Y-%m-%d %H:%M")
            )

        console.print(table)

        # Show URL for more details
        console.print(f"\n[dim]View all runs at: https://github.com/{config.github_repo_full_name}/actions[/dim]")

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(1)


@app.command()
def list_workflows():
    """
    List all workflow definitions in the repository
    """
    if not config.validate():
        raise typer.Exit(1)

    client = GitHubClient(config.GITHUB_TOKEN)

    console.print(f"[cyan]Fetching workflows from {config.github_repo_full_name}...[/cyan]\n")

    try:
        workflows = client.get_workflows()

        if not workflows:
            console.print("[yellow]No workflows found![/yellow]")
            raise typer.Exit(0)

        # Create a table
        table = Table(title=f"Workflow Definitions ({len(workflows)} found)", show_lines=True)
        table.add_column("ID", style="dim", width=8)
        table.add_column("Name", style="cyan")
        table.add_column("Path", style="magenta")
        table.add_column("State", style="yellow")
        table.add_column("Updated", style="dim")

        for workflow in workflows:
            state_style = "green" if workflow["state"] == "active" else "red"
            updated = workflow["updated_at"][:10] if workflow["updated_at"] else "N/A"

            table.add_row(
                str(workflow["id"]),
                workflow["name"],
                workflow["path"],
                f"[{state_style}]{workflow['state']}[/{state_style}]",
                updated
            )

        console.print(table)

        # Show URL for more details
        console.print(f"\n[dim]View all workflows at: https://github.com/{config.github_repo_full_name}/actions[/dim]")

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
