#!/usr/bin/env python3
"""
Validate configuration consistency across the project.

This script ensures:
1. All variables in .env.example are documented
2. All variables in config.py have defaults matching .env.example
3. No undocumented variables exist

Run: python scripts/validate-config.py
"""

import re
import sys
from pathlib import Path
from typing import Dict, Set, List, Tuple


def parse_env_example(file_path: Path) -> Dict[str, str]:
    """Parse .env.example and extract variable names with their default values."""
    variables = {}

    with open(file_path, 'r') as f:
        for line in f:
            line = line.strip()
            # Skip comments and empty lines
            if not line or line.startswith('#'):
                continue

            # Extract variable name and value
            if '=' in line:
                var_name, var_value = line.split('=', 1)
                var_name = var_name.strip()
                var_value = var_value.strip()
                variables[var_name] = var_value

    return variables


def parse_config_py(file_path: Path) -> Dict[str, str]:
    """Parse config.py and extract Field definitions with defaults."""
    variables = {}

    with open(file_path, 'r') as f:
        content = f.read()

    # Match patterns like: variable_name: type = Field(default="value", ...)
    # Also match: variable_name: type = Field(default=value, ...)
    pattern = r'(\w+):\s*\w+.*?=\s*Field\(default=([^,)]+)'

    for match in re.finditer(pattern, content):
        var_name = match.group(1)
        default_value = match.group(2).strip()
        # Remove quotes if present
        default_value = default_value.strip('"\'')
        variables[var_name] = default_value

    return variables


def snake_to_upper(snake_str: str) -> str:
    """Convert snake_case to UPPER_CASE."""
    return snake_str.upper()


def upper_to_snake(upper_str: str) -> str:
    """Convert UPPER_CASE to snake_case."""
    return upper_str.lower()


def validate_consistency() -> Tuple[bool, List[str]]:
    """
    Validate consistency between .env.example and config.py.

    Returns:
        Tuple of (is_valid, list_of_issues)
    """
    project_root = Path(__file__).parent.parent
    env_example_path = project_root / '.env.example'
    config_py_path = project_root / 'app' / 'core' / 'config.py'

    issues = []

    # Check files exist
    if not env_example_path.exists():
        issues.append(f"ERROR: {env_example_path} not found")
        return False, issues

    if not config_py_path.exists():
        issues.append(f"ERROR: {config_py_path} not found")
        return False, issues

    # Parse both files
    env_vars = parse_env_example(env_example_path)
    config_vars = parse_config_py(config_py_path)

    print(f"✓ Found {len(env_vars)} variables in .env.example")
    print(f"✓ Found {len(config_vars)} variables in config.py\n")

    # Convert config.py snake_case to UPPER_CASE for comparison
    config_vars_upper = {snake_to_upper(k): v for k, v in config_vars.items()}

    # Check for missing variables in config.py
    env_only = set(env_vars.keys()) - set(config_vars_upper.keys())
    if env_only:
        issues.append("\n⚠ Variables in .env.example but NOT in config.py:")
        for var in sorted(env_only):
            issues.append(f"  - {var} = {env_vars[var]}")

    # Check for missing variables in .env.example
    config_only = set(config_vars_upper.keys()) - set(env_vars.keys())
    # Filter out computed properties
    computed_props = {
        'DATABASE_URL', 'ASYNC_DATABASE_URL', 'REDIS_URL',
        'CELERY_BROKER', 'CELERY_BACKEND', 'CHUNK_SIZE', 'CHUNK_OVERLAP'
    }
    config_only = config_only - computed_props

    if config_only:
        issues.append("\n⚠ Variables in config.py but NOT in .env.example:")
        for var in sorted(config_only):
            snake_var = upper_to_snake(var)
            default_val = config_vars.get(snake_var, 'N/A')
            issues.append(f"  - {var} (default: {default_val})")

    # Check for default value mismatches (informational)
    print("\nℹ Checking default values consistency...")
    mismatches = []
    for env_var, env_val in env_vars.items():
        snake_var = upper_to_snake(env_var)
        if snake_var in config_vars:
            config_val = config_vars[snake_var]
            # Normalize values for comparison
            env_val_norm = env_val.strip('"\'').lower()
            config_val_norm = config_val.strip('"\'').lower()

            # Skip placeholder values
            if 'your' in env_val_norm or 'changeme' in env_val_norm:
                continue

            if env_val_norm != config_val_norm:
                mismatches.append(f"  - {env_var}: .env='{env_val}' vs config.py='{config_val}'")

    if mismatches:
        issues.append("\nℹ Default value differences (informational):")
        issues.extend(mismatches)

    # Summary
    is_valid = len(env_only) == 0 and len(config_only) == 0

    return is_valid, issues


def main():
    """Main validation function."""
    print("=" * 60)
    print("RAG Factory - Configuration Consistency Validator")
    print("=" * 60)
    print()

    is_valid, issues = validate_consistency()

    if issues:
        print("\n" + "\n".join(issues))

    print("\n" + "=" * 60)
    if is_valid:
        print("✓ Configuration is CONSISTENT")
        print("=" * 60)
        return 0
    else:
        print("✗ Configuration has ISSUES - please fix")
        print("=" * 60)
        print("\nREMEMBER:")
        print("  1. .env.example is the single source of truth")
        print("  2. config.py defaults should match .env.example")
        print("  3. Every config field needs both files in sync")
        return 1


if __name__ == "__main__":
    sys.exit(main())
