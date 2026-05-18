#!/usr/bin/env python3
"""
Render Mermaid diagrams from markdown files to PNG/SVG images.

This script scans markdown files for mermaid code blocks, renders them to images,
and embeds the rendered images back into the markdown files.

Usage:
    python scripts/render_mermaid_diagrams.py --format svg --output-dir docs/diagrams
    python scripts/render_mermaid_diagrams.py --format png --output-dir docs/diagrams
"""

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple, Optional
import argparse


def extract_mermaid_blocks(content: str) -> List[Tuple[str, str]]:
    """Extract mermaid code blocks from markdown content.
    
    Returns:
        List of tuples (mermaid_code, unique_id)
    """
    pattern = r'```mermaid\n(.*?)\n```'
    matches = re.findall(pattern, content, re.DOTALL)
    
    blocks = []
    for i, code in enumerate(matches):
        # Generate a unique ID based on content hash
        import hashlib
        code_hash = hashlib.md5(code.strip().encode()).hexdigest()[:8]
        unique_id = f"mermaid_{code_hash}"
        blocks.append((code.strip(), unique_id))
    
    return blocks


def render_mermaid_with_mmdc(
    mermaid_code: str,
    output_path: Path,
    format: str = "svg"
) -> bool:
    """Render mermaid code using mmdc CLI (mermaid-cli).
    
    Args:
        mermaid_code: The mermaid diagram code
        output_path: Path to save the rendered image
        format: Output format (svg or png)
    
    Returns:
        True if successful, False otherwise
    """
    try:
        # Create temporary file with mermaid code
        temp_input = output_path.with_suffix('.mmd')
        temp_input.write_text(mermaid_code)
        
        # Run mmdc command
        cmd = [
            "mmdc",
            "-i", str(temp_input),
            "-o", str(output_path),
            "-t", "default",
            "-w", "1200",
            "-H", "800"
        ]
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30
        )
        
        # Clean up temp file
        temp_input.unlink()
        
        if result.returncode == 0 and output_path.exists():
            return True
        else:
            print(f"Warning: mmdc failed for {output_path.name}: {result.stderr}")
            return False
            
    except FileNotFoundError:
        print("Warning: mmdc (mermaid-cli) not found. Install with: npm install -g @mermaid-js/mermaid-cli")
        return False
    except subprocess.TimeoutExpired:
        print(f"Warning: mmdc timed out for {output_path.name}")
        return False
    except Exception as e:
        print(f"Warning: Failed to render {output_path.name}: {e}")
        return False


def render_mermaid_with_kroki(
    mermaid_code: str,
    output_path: Path,
    format: str = "svg"
) -> bool:
    """Render mermaid code using Kroki API (online service).
    
    Args:
        mermaid_code: The mermaid diagram code
        output_path: Path to save the rendered image
        format: Output format (svg or png)
    
    Returns:
        True if successful, False otherwise
    """
    try:
        import requests
        
        kroki_url = f"https://kroki.io/mermaid/{format}"
        response = requests.post(kroki_url, data=mermaid_code.encode(), timeout=30)
        
        if response.status_code == 200:
            output_path.write_bytes(response.content)
            return True
        else:
            print(f"Warning: Kroki API failed for {output_path.name}: {response.status_code}")
            return False
            
    except ImportError:
        print("Warning: requests library not available for Kroki rendering")
        return False
    except Exception as e:
        print(f"Warning: Failed to render {output_path.name} with Kroki: {e}")
        return False


def embed_images_in_markdown(
    content: str,
    blocks: List[Tuple[str, str]],
    output_dir: Path,
    format: str,
    relative_path: str
) -> str:
    """Replace mermaid code blocks with image references.
    
    Args:
        content: Original markdown content
        blocks: List of (mermaid_code, unique_id) tuples
        output_dir: Directory where images are saved
        format: Image format (svg or png)
        relative_path: Relative path from markdown file to output directory
    
    Returns:
        Updated markdown content with embedded images
    """
    updated_content = content
    
    for mermaid_code, unique_id in blocks:
        image_path = output_dir / f"{unique_id}.{format}"
        relative_image_path = f"{relative_path}/{unique_id}.{format}"
        
        if image_path.exists():
            # Replace the mermaid block with an image reference
            # Keep the original mermaid code in a collapsible detail section
            replacement = f"""![{unique_id}]({relative_image_path})

<details>
<summary>View Mermaid Source</summary>

```mermaid
{mermaid_code}
```

</details>
"""
            updated_content = updated_content.replace(
                f"```mermaid\n{mermaid_code}\n```",
                replacement,
                1
            )
    
    return updated_content


def process_markdown_file(
    file_path: Path,
    output_dir: Path,
    format: str,
    renderer: str = "mmdc"
) -> int:
    """Process a single markdown file.
    
    Args:
        file_path: Path to the markdown file
        output_dir: Directory to save rendered images
        format: Output format (svg or png)
        renderer: Rendering method (mmdc or kroki)
    
    Returns:
        Number of diagrams rendered
    """
    print(f"Processing: {file_path}")
    
    content = file_path.read_text()
    blocks = extract_mermaid_blocks(content)
    
    if not blocks:
        print(f"  No mermaid diagrams found")
        return 0
    
    print(f"  Found {len(blocks)} mermaid diagram(s)")
    
    # Create output subdirectory for this file
    file_output_dir = output_dir / file_path.stem
    file_output_dir.mkdir(parents=True, exist_ok=True)
    
    # Calculate relative path from markdown file to output directory
    relative_path = os.path.relpath(file_output_dir, file_path.parent)
    
    rendered_count = 0
    
    # Render each diagram
    for mermaid_code, unique_id in blocks:
        output_path = file_output_dir / f"{unique_id}.{format}"
        
        if output_path.exists():
            print(f"  Skipping {unique_id}.{format} (already exists)")
            rendered_count += 1
            continue
        
        success = False
        if renderer == "mmdc":
            success = render_mermaid_with_mmdc(mermaid_code, output_path, format)
        elif renderer == "kroki":
            success = render_mermaid_with_kroki(mermaid_code, output_path, format)
        
        if success:
            print(f"  Rendered: {unique_id}.{format}")
            rendered_count += 1
        else:
            print(f"  Failed to render: {unique_id}.{format}")
    
    # Embed images in markdown
    if rendered_count > 0:
        updated_content = embed_images_in_markdown(
            content, blocks, file_output_dir, format, relative_path
        )
        file_path.write_text(updated_content)
        print(f"  Updated markdown with {rendered_count} image reference(s)")
    
    return rendered_count


def main():
    parser = argparse.ArgumentParser(
        description="Render Mermaid diagrams from markdown files to PNG/SVG"
    )
    parser.add_argument(
        "--format",
        choices=["svg", "png"],
        default="svg",
        help="Output format (default: svg)"
    )
    parser.add_argument(
        "--output-dir",
        default="docs/diagrams",
        help="Directory to save rendered images (default: docs/diagrams)"
    )
    parser.add_argument(
        "--renderer",
        choices=["mmdc", "kroki"],
        default="mmdc",
        help="Rendering method: mmdc (local) or kroki (online) (default: mmdc)"
    )
    parser.add_argument(
        "--path",
        default="docs",
        help="Path to scan for markdown files (default: docs)"
    )
    
    args = parser.parse_args()
    
    # Find all markdown files
    docs_path = Path(args.path)
    if not docs_path.exists():
        print(f"Error: Path '{docs_path}' does not exist")
        sys.exit(1)
    
    markdown_files = list(docs_path.rglob("*.md"))
    print(f"Found {len(markdown_files)} markdown file(s) in {docs_path}")
    
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    total_rendered = 0
    total_files = 0
    
    for md_file in markdown_files:
        count = process_markdown_file(
            md_file,
            output_dir,
            args.format,
            args.renderer
        )
        if count > 0:
            total_rendered += count
            total_files += 1
    
    print(f"\nSummary:")
    print(f"  Processed {total_files} file(s) with diagrams")
    print(f"  Rendered {total_rendered} diagram(s) total")
    print(f"  Images saved to: {output_dir}")
    print(f"  Format: {args.format}")
    print(f"  Renderer: {args.renderer}")


if __name__ == "__main__":
    main()
