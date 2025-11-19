"""
Slug generation utilities for projects.

Provides functions to generate URL-safe slugs from project names.
"""

import re
from typing import Optional


def generate_slug(name: str, max_length: int = 255) -> str:
    """
    Generate a URL-safe slug from a project name.
    
    Rules:
    - Convert to lowercase
    - Replace spaces and underscores with hyphens
    - Remove all non-alphanumeric characters except hyphens
    - Remove leading/trailing hyphens
    - Collapse multiple consecutive hyphens into one
    - Truncate to max_length
    
    Args:
        name: Project name to convert to slug
        max_length: Maximum slug length (default: 255)
    
    Returns:
        str: URL-safe slug
    
    Examples:
        >>> generate_slug("My Project")
        'my-project'
        >>> generate_slug("Project #1 (Test)")
        'project-1-test'
        >>> generate_slug("Multiple   Spaces")
        'multiple-spaces'
    """
    # Convert to lowercase
    slug = name.lower()
    
    # Replace spaces and underscores with hyphens
    slug = re.sub(r'[\s_]+', '-', slug)
    
    # Remove all non-alphanumeric characters except hyphens
    slug = re.sub(r'[^a-z0-9-]', '', slug)
    
    # Collapse multiple consecutive hyphens
    slug = re.sub(r'-+', '-', slug)
    
    # Remove leading/trailing hyphens
    slug = slug.strip('-')
    
    # Truncate to max length
    if len(slug) > max_length:
        slug = slug[:max_length].rstrip('-')
    
    return slug


def generate_unique_slug(
    name: str,
    existing_slugs: list[str],
    max_length: int = 255
) -> str:
    """
    Generate a unique slug by appending a number if necessary.
    
    If the generated slug already exists, appends -2, -3, etc.
    until a unique slug is found.
    
    Args:
        name: Project name to convert to slug
        existing_slugs: List of existing slugs to check against
        max_length: Maximum slug length (default: 255)
    
    Returns:
        str: Unique URL-safe slug
    
    Examples:
        >>> generate_unique_slug("My Project", ["my-project"])
        'my-project-2'
        >>> generate_unique_slug("My Project", ["my-project", "my-project-2"])
        'my-project-3'
    """
    base_slug = generate_slug(name, max_length)
    
    # If slug doesn't exist, return it
    if base_slug not in existing_slugs:
        return base_slug
    
    # Try appending numbers until we find a unique slug
    counter = 2
    while True:
        # Reserve space for the suffix (-N)
        suffix = f"-{counter}"
        max_base_length = max_length - len(suffix)
        
        # Truncate base slug if needed
        truncated_base = base_slug[:max_base_length].rstrip('-')
        unique_slug = f"{truncated_base}{suffix}"
        
        if unique_slug not in existing_slugs:
            return unique_slug
        
        counter += 1
        
        # Safety check to prevent infinite loop
        if counter > 10000:
            raise ValueError(f"Could not generate unique slug for '{name}' after 10000 attempts")
