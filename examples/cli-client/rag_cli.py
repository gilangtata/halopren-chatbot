#!/usr/bin/env python3
"""
RAG Factory CLI Client

A command-line interface for interacting with the RAG Factory Template API.

Requirements:
    pip install click requests rich python-dotenv

Usage:
    python rag_cli.py chat "What is the refund policy?"
    python rag_cli.py upload document.pdf
    python rag_cli.py projects list

Configuration:
    Uses root .env file for API_BASE_URL, API_KEY, PROJECT_ID
"""

import os
import sys
from typing import Optional
from pathlib import Path

import click
import requests
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.markdown import Markdown
from rich.progress import Progress, SpinnerColumn, TextColumn
from dotenv import load_dotenv

# Load environment variables from local .env (not root!)
# This ensures clean separation between backend and client configs
local_dir = Path(__file__).parent
env_path = local_dir / ".env"
load_dotenv(dotenv_path=env_path)

# Fallback: try root .env if local not found (for backward compatibility)
if not env_path.exists():
    project_root = Path(__file__).parent.parent.parent
    env_path = project_root / ".env"
    load_dotenv(dotenv_path=env_path)
    console.print(
        f"[yellow]Warning:[/yellow] Using root .env file. "
        f"Please create {local_dir}/.env for clean separation. "
        f"See {local_dir}/.env.example for template.",
        style="yellow"
    )

# Configuration
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
API_KEY = os.getenv("API_KEY")
PROJECT_ID = os.getenv("PROJECT_ID")

# Rich console for pretty output
console = Console()


class RAGClient:
    """Client for RAG Factory API."""
    
    def __init__(self, base_url: str, api_key: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers.update({
            "X-API-Key": api_key
        })
    
    def chat(
        self,
        project_id: str,
        message: str,
        conversation_id: Optional[str] = None
    ) -> dict:
        """Send a chat message."""
        url = f"{self.base_url}/api/v1/projects/{project_id}/chat"
        
        payload = {
            "message": message,
            "stream": False
        }
        
        if conversation_id:
            payload["conversation_id"] = conversation_id
        
        response = self.session.post(url, json=payload, timeout=30)
        response.raise_for_status()
        return response.json()
    
    def upload_document(
        self,
        project_id: str,
        file_path: str
    ) -> dict:
        """Upload a document."""
        url = f"{self.base_url}/api/v1/projects/{project_id}/documents/upload"
        
        with open(file_path, 'rb') as f:
            files = {"file": f}
            # Remove Content-Type header for multipart
            headers = {"X-API-Key": self.api_key}
            response = requests.post(url, files=files, headers=headers, timeout=60)
        
        response.raise_for_status()
        return response.json()
    
    def list_projects(self) -> dict:
        """List all projects."""
        url = f"{self.base_url}/api/v1/projects"
        response = self.session.get(url)
        response.raise_for_status()
        return response.json()
    
    def list_documents(self, project_id: str) -> dict:
        """List documents in a project."""
        url = f"{self.base_url}/api/v1/projects/{project_id}/documents"
        response = self.session.get(url)
        response.raise_for_status()
        return response.json()
    
    def search(
        self,
        project_id: str,
        query: str,
        top_k: int = 5
    ) -> dict:
        """Search documents."""
        url = f"{self.base_url}/api/v1/projects/{project_id}/search"
        
        payload = {
            "query": query,
            "top_k": top_k
        }
        
        response = self.session.post(url, json=payload)
        response.raise_for_status()
        return response.json()


def get_client() -> RAGClient:
    """Get configured RAG client."""
    if not API_KEY:
        console.print("[red]Error: API_KEY not set in environment[/red]")
        console.print("Set it in .env file or export API_KEY=your-key")
        sys.exit(1)
    
    return RAGClient(API_BASE_URL, API_KEY)


@click.group()
@click.version_option(version="1.0.0")
def cli():
    """RAG Factory CLI - Interact with your RAG system from the command line."""
    pass


@cli.command()
@click.argument("message")
@click.option("--project-id", default=None, help="Project ID (or set PROJECT_ID env var)")
@click.option("--conversation-id", default=None, help="Conversation ID for context")
def chat(message: str, project_id: Optional[str], conversation_id: Optional[str]):
    """
    Send a chat message and get a response.
    
    Example:
        rag_cli.py chat "What is the refund policy?"
    """
    project_id = project_id or PROJECT_ID
    if not project_id:
        console.print("[red]Error: PROJECT_ID not set[/red]")
        sys.exit(1)
    
    client = get_client()
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console
    ) as progress:
        progress.add_task(description="Thinking...", total=None)
        
        try:
            response = client.chat(project_id, message, conversation_id)
        except requests.exceptions.RequestException as e:
            console.print(f"[red]Error: {e}[/red]")
            sys.exit(1)
    
    # Display response
    console.print()
    console.print(Panel(
        Markdown(response["response"]),
        title="🤖 Assistant",
        border_style="blue"
    ))
    
    # Display sources
    sources = response.get("sources", [])
    if sources:
        console.print()
        console.print("[bold]📚 Sources:[/bold]")
        for idx, source in enumerate(sources, 1):
            doc_name = source.get("document_name", "Unknown")
            similarity = source.get("similarity", 0)
            console.print(f"  {idx}. {doc_name} ({similarity:.0%} match)")
    
    # Display conversation ID
    if response.get("conversation_id"):
        console.print()
        console.print(f"[dim]Conversation ID: {response['conversation_id']}[/dim]")


@cli.command()
@click.argument("file_path", type=click.Path(exists=True))
@click.option("--project-id", default=None, help="Project ID (or set PROJECT_ID env var)")
def upload(file_path: str, project_id: Optional[str]):
    """
    Upload a document to your project.
    
    Example:
        rag_cli.py upload document.pdf
    """
    project_id = project_id or PROJECT_ID
    if not project_id:
        console.print("[red]Error: PROJECT_ID not set[/red]")
        sys.exit(1)
    
    client = get_client()
    file_path = Path(file_path)
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console
    ) as progress:
        progress.add_task(description=f"Uploading {file_path.name}...", total=None)
        
        try:
            response = client.upload_document(project_id, str(file_path))
        except requests.exceptions.RequestException as e:
            console.print(f"[red]Error: {e}[/red]")
            sys.exit(1)
    
    console.print()
    console.print(f"[green]✓[/green] Document uploaded successfully!")
    console.print(f"Document ID: {response['id']}")
    console.print(f"Status: {response['status']}")


@cli.group()
def projects():
    """Manage projects."""
    pass


@projects.command("list")
def list_projects():
    """
    List all projects.
    
    Example:
        rag_cli.py projects list
    """
    client = get_client()
    
    try:
        response = client.list_projects()
    except requests.exceptions.RequestException as e:
        console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)
    
    projects_data = response.get("projects", [])
    
    if not projects_data:
        console.print("[yellow]No projects found[/yellow]")
        return
    
    table = Table(title="Projects")
    table.add_column("ID", style="cyan")
    table.add_column("Name", style="green")
    table.add_column("Slug", style="blue")
    table.add_column("Active", style="yellow")
    
    for project in projects_data:
        table.add_row(
            str(project["id"]),
            project["name"],
            project["slug"],
            "✓" if project["is_active"] else "✗"
        )
    
    console.print(table)


@cli.group()
def documents():
    """Manage documents."""
    pass


@documents.command("list")
@click.option("--project-id", default=None, help="Project ID (or set PROJECT_ID env var)")
def list_documents(project_id: Optional[str]):
    """
    List documents in a project.
    
    Example:
        rag_cli.py documents list
    """
    project_id = project_id or PROJECT_ID
    if not project_id:
        console.print("[red]Error: PROJECT_ID not set[/red]")
        sys.exit(1)
    
    client = get_client()
    
    try:
        response = client.list_documents(project_id)
    except requests.exceptions.RequestException as e:
        console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)
    
    docs = response.get("documents", [])
    
    if not docs:
        console.print("[yellow]No documents found[/yellow]")
        return
    
    table = Table(title="Documents")
    table.add_column("ID", style="cyan")
    table.add_column("Filename", style="green")
    table.add_column("Status", style="yellow")
    table.add_column("Size", style="blue")
    
    for doc in docs:
        size_mb = doc.get("file_size", 0) / (1024 * 1024)
        table.add_row(
            str(doc["id"]),
            doc["filename"],
            doc["status"],
            f"{size_mb:.2f} MB"
        )
    
    console.print(table)


@cli.command()
@click.argument("query")
@click.option("--project-id", default=None, help="Project ID (or set PROJECT_ID env var)")
@click.option("--top-k", default=5, help="Number of results to return")
def search(query: str, project_id: Optional[str], top_k: int):
    """
    Search documents for relevant content.
    
    Example:
        rag_cli.py search "refund policy" --top-k 3
    """
    project_id = project_id or PROJECT_ID
    if not project_id:
        console.print("[red]Error: PROJECT_ID not set[/red]")
        sys.exit(1)
    
    client = get_client()
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console
    ) as progress:
        progress.add_task(description="Searching...", total=None)
        
        try:
            response = client.search(project_id, query, top_k)
        except requests.exceptions.RequestException as e:
            console.print(f"[red]Error: {e}[/red]")
            sys.exit(1)
    
    results = response.get("results", [])
    
    if not results:
        console.print("[yellow]No results found[/yellow]")
        return
    
    console.print()
    console.print(f"[bold]Found {len(results)} results:[/bold]")
    console.print()
    
    for idx, result in enumerate(results, 1):
        doc_name = result.get("document_name", "Unknown")
        similarity = result.get("similarity", 0)
        content = result.get("content", "")[:200] + "..."
        
        console.print(Panel(
            f"[dim]{content}[/dim]",
            title=f"{idx}. {doc_name} ({similarity:.0%} match)",
            border_style="blue"
        ))


if __name__ == "__main__":
    cli()
