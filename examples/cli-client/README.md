# CLI Client Example

A command-line interface for interacting with the RAG Factory Template API.

## Features

- Interactive chat with RAG system
- Document upload and management
- Project listing
- Document search
- Beautiful terminal output with Rich
- Progress indicators
- Markdown rendering

## Installation

```bash
pip install -r requirements.txt
```

## Configuration

```bash
cp .env.example .env
```

Edit `.env`:

```bash
API_BASE_URL=http://localhost:8000
API_KEY=your-api-key-here
PROJECT_ID=your-project-id
```

## Usage

### Chat

Send a message and get a response:

```bash
python rag_cli.py chat "What is the refund policy?"
```

With conversation context:

```bash
python rag_cli.py chat "Tell me more" --conversation-id <uuid>
```

### Upload Documents

Upload a document to your project:

```bash
python rag_cli.py upload document.pdf
```

Upload to a specific project:

```bash
python rag_cli.py upload document.pdf --project-id 2
```

### List Projects

View all your projects:

```bash
python rag_cli.py projects list
```

### List Documents

View documents in your project:

```bash
python rag_cli.py documents list
```

### Search

Search for relevant content:

```bash
python rag_cli.py search "refund policy"
```

Limit results:

```bash
python rag_cli.py search "refund policy" --top-k 3
```

## Examples

### Interactive Chat Session

```bash
$ python rag_cli.py chat "What payment methods do you accept?"

Thinking... ⠋

╭─ 🤖 Assistant ─────────────────────────────────────╮
│ We accept the following payment methods:           │
│                                                     │
│ 1. Credit/Debit Cards (Visa, Mastercard, Amex)    │
│ 2. PayPal                                          │
│ 3. Bank Transfer                                   │
│ 4. Cryptocurrency (Bitcoin, Ethereum)              │
╰────────────────────────────────────────────────────╯

📚 Sources:
  1. payment-methods.pdf (95% match)
  2. faq.pdf (87% match)

Conversation ID: 550e8400-e29b-41d4-a716-446655440000
```

### Upload Document

```bash
$ python rag_cli.py upload ~/Documents/policy.pdf

Uploading policy.pdf... ⠋

✓ Document uploaded successfully!
Document ID: 42
Status: PENDING
```

### List Projects

```bash
$ python rag_cli.py projects list

                Projects
┏━━━━┳━━━━━━━━━━━━━┳━━━━━━━━━━━━┳━━━━━━━━┓
┃ ID ┃ Name        ┃ Slug       ┃ Active ┃
┡━━━━╇━━━━━━━━━━━━━╇━━━━━━━━━━━━╇━━━━━━━━┩
│ 1  │ My Project  │ my-project │ ✓      │
│ 2  │ Test        │ test       │ ✓      │
└────┴─────────────┴────────────┴────────┘
```

### Search Documents

```bash
$ python rag_cli.py search "refund" --top-k 2

Searching... ⠋

Found 2 results:

╭─ 1. refund-policy.pdf (95% match) ─────────────────╮
│ Our refund policy allows customers to request a    │
│ full refund within 30 days of purchase. To         │
│ initiate a refund, please contact our support...   │
╰────────────────────────────────────────────────────╯

╭─ 2. terms-of-service.pdf (82% match) ──────────────╮
│ Refunds are processed within 5-7 business days     │
│ after approval. The refund will be credited to...  │
╰────────────────────────────────────────────────────╯
```

## Advanced Usage

### Scripting

Use the CLI in shell scripts:

```bash
#!/bin/bash

# Upload all PDFs in a directory
for file in documents/*.pdf; do
    python rag_cli.py upload "$file"
    sleep 2  # Rate limiting
done

# Query the system
python rag_cli.py chat "Summarize all uploaded documents"
```

### Batch Queries

Process multiple queries:

```bash
# queries.txt
What is the refund policy?
How do I contact support?
What are the shipping options?

# Process each query
while IFS= read -r query; do
    echo "Query: $query"
    python rag_cli.py chat "$query"
    echo "---"
done < queries.txt
```

### JSON Output

For programmatic use, capture JSON output:

```python
import subprocess
import json

result = subprocess.run(
    ["python", "rag_cli.py", "chat", "What is the refund policy?"],
    capture_output=True,
    text=True
)

# Parse output (you'd need to modify the CLI to output JSON)
```

## Customization

### Add New Commands

```python
@cli.command()
@click.argument("document_id", type=int)
def delete(document_id: int):
    """Delete a document."""
    client = get_client()
    # Implement delete logic
    console.print(f"[green]✓[/green] Document {document_id} deleted")

# Usage: python rag_cli.py delete 42
```

### Custom Output Formatting

```python
from rich.syntax import Syntax

# Display code with syntax highlighting
code = response["response"]
syntax = Syntax(code, "python", theme="monokai")
console.print(syntax)
```

### Add Configuration File

```python
import yaml

def load_config():
    with open("config.yaml") as f:
        return yaml.safe_load(f)

config = load_config()
API_KEY = config["api_key"]
```

## Troubleshooting

### Command not found

Make the script executable:

```bash
chmod +x rag_cli.py
```

Add shebang to the top of the file (already included):

```python
#!/usr/bin/env python3
```

### Import errors

Ensure all dependencies are installed:

```bash
pip install -r requirements.txt
```

### API errors

Check your configuration:

```bash
python -c "from dotenv import load_dotenv; import os; load_dotenv(); print(os.getenv('API_KEY'))"
```

Test API connectivity:

```bash
curl -H "X-API-Key: your-key" http://localhost:8000/api/v1/health
```

## Tips

1. **Use aliases**: Add to your `.bashrc` or `.zshrc`:
   ```bash
   alias rag="python /path/to/rag_cli.py"
   ```

2. **Tab completion**: Enable shell completion for Click:
   ```bash
   eval "$(_RAG_CLI_COMPLETE=bash_source rag_cli.py)"
   ```

3. **Environment variables**: Override config per command:
   ```bash
   API_KEY=different-key python rag_cli.py chat "Hello"
   ```

4. **Pipe output**: Use with other tools:
   ```bash
   python rag_cli.py search "refund" | grep "policy"
   ```

## Next Steps

- Add interactive mode with prompt_toolkit
- Implement conversation history browsing
- Add document preview functionality
- Create configuration wizard
- Add export functionality (JSON, CSV, Markdown)
- Implement batch operations
- Add progress bars for long operations

## License

MIT License - feel free to use and modify.
