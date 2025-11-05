import os
from pathlib import Path
import pathspec  # pip install pathspec

def load_gitignore(project_dir):
    """Load .gitignore patterns if available."""
    gitignore_path = Path(project_dir) / ".gitignore"
    if gitignore_path.exists():
        with open(gitignore_path, "r", encoding="utf-8") as f:
            return pathspec.PathSpec.from_lines("gitwildmatch", f)
    return pathspec.PathSpec.from_lines("gitwildmatch", [])

def generate_tree(root_dir, prefix="", ignore_spec=None):
    """Generate directory structure like the `tree` command."""
    entries = sorted(os.listdir(root_dir))
    tree_str = ""
    for idx, entry in enumerate(entries):
        path = os.path.join(root_dir, entry)
        rel_path = os.path.relpath(path, root_dir)

        connector = "├── " if idx < len(entries) - 1 else "└── "
        tree_str += f"{prefix}{connector}{entry}\n"

        if os.path.isdir(path):
            # Skip traversing ignored directories
            if ignore_spec and ignore_spec.match_file(path):
                continue
            extension = "│   " if idx < len(entries) - 1 else "    "
            tree_str += generate_tree(path, prefix + extension, ignore_spec)
    return tree_str


def get_codeblock_language(filename: str) -> str:
    """Guess language for code fences based on file extension."""
    ext = os.path.splitext(filename)[1].lower()
    mapping = {
        ".py": "python",
        ".js": "javascript",
        ".ts": "typescript",
        ".java": "java",
        ".cpp": "cpp",
        ".c": "c",
        ".cs": "csharp",
        ".html": "html",
        ".css": "css",
        ".json": "json",
        ".yml": "yaml",
        ".yaml": "yaml",
        ".md": "markdown",
        ".sh": "bash",
        ".txt": "text",
    }
    return mapping.get(ext, "text")


def save_project_to_md(project_dir, output_file="project_dump.md"):
    ignore_spec = load_gitignore(project_dir)

    with open(output_file, "w", encoding="utf-8") as md:
        # Header
        md.write("# Complete Project Structure and Content\n\n")
        md.write("This document contains the complete structure and content of all project files.\n\n")

        # Project Tree
        md.write("## Project Tree Structure\n\n")
        tree_str = generate_tree(project_dir, ignore_spec=ignore_spec)
        md.write("```\n" + tree_str + "```\n\n")

        # File Contents
        md.write("## File Contents\n\n")

        for root, dirs, files in os.walk(project_dir):
            rel_root = os.path.relpath(root, project_dir)

            # If directory is ignored, don't descend into it
            if ignore_spec.match_file(root) and rel_root != ".":
                continue

            for file in sorted(files):
                file_path = os.path.join(root, file)
                rel_path = os.path.relpath(file_path, project_dir)

                if file_path == os.path.abspath(output_file):
                    continue  # skip output file itself

                # Always print heading
                md.write(f"### {rel_path}\n\n")

                if ignore_spec.match_file(file_path):
                    md.write("*(Ignored by .gitignore — contents not included)*\n\n")
                    print(f"Skipping (ignored): {rel_path}")
                    continue

                # Print progress
                print(f"Processing: {rel_path}")

                lang = get_codeblock_language(file)
                md.write(f"```{lang}\n")
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        md.write(f.read())
                except Exception as e:
                    md.write(f"[Could not read file: {e}]")
                md.write("\n```\n\n")

    print(f"\n✅ Project exported to {output_file}")


if __name__ == "__main__":
    project_dir = "./"  # change to your project root
    save_project_to_md(project_dir, "project_dump.md")
