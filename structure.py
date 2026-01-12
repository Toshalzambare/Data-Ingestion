import os
from pathlib import Path
import pathspec  # pip install pathspec


# ----------------------------
# Hardcoded ignore patterns
# ----------------------------
DEFAULT_IGNORE_PATTERNS = [
    "node_modules/",
    "build/",
    "dist/",
    "__pycache__/",
    ".venv/",
    "venv/",
    ".git/",
    ".DS_Store",
    "*.pyc",
    "*.pyo",
    "*.log",
    "*.lock",
]


def load_ignore_spec(project_dir):
    """
    Load .gitignore + default ignore patterns.
    """
    patterns = list(DEFAULT_IGNORE_PATTERNS)

    gitignore_path = Path(project_dir) / ".gitignore"
    if gitignore_path.exists():
        with open(gitignore_path, "r", encoding="utf-8") as f:
            patterns.extend(f.read().splitlines())

    return pathspec.PathSpec.from_lines("gitwildmatch", patterns)


def is_ignored(path, project_dir, ignore_spec):
    """
    Check if a path should be ignored (relative matching).
    """
    rel_path = os.path.relpath(path, project_dir)
    return ignore_spec.match_file(rel_path)


def generate_tree(root_dir, project_dir, prefix="", ignore_spec=None):
    """
    Generate directory structure like `tree`, respecting ignores.
    """
    entries = sorted(os.listdir(root_dir))
    tree_str = ""

    visible_entries = [
        e for e in entries
        if not is_ignored(os.path.join(root_dir, e), project_dir, ignore_spec)
    ]

    for idx, entry in enumerate(visible_entries):
        path = os.path.join(root_dir, entry)
        connector = "├── " if idx < len(visible_entries) - 1 else "└── "
        tree_str += f"{prefix}{connector}{entry}\n"

        if os.path.isdir(path):
            extension = "│   " if idx < len(visible_entries) - 1 else "    "
            tree_str += generate_tree(
                path, project_dir, prefix + extension, ignore_spec
            )

    return tree_str


def get_codeblock_language(filename: str) -> str:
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
    project_dir = os.path.abspath(project_dir)
    ignore_spec = load_ignore_spec(project_dir)

    with open(output_file, "w", encoding="utf-8") as md:
        md.write("# Complete Project Structure and Content\n\n")
        md.write("Auto-generated project dump (cleaned).\n\n")

        # Tree
        md.write("## Project Tree Structure\n\n")
        tree_str = generate_tree(project_dir, project_dir, ignore_spec=ignore_spec)
        md.write("```\n" + tree_str + "```\n\n")

        # Files
        md.write("## File Contents\n\n")

        for root, dirs, files in os.walk(project_dir):
            # Prune ignored directories
            dirs[:] = [
                d for d in dirs
                if not is_ignored(os.path.join(root, d), project_dir, ignore_spec)
            ]

            for file in sorted(files):
                file_path = os.path.join(root, file)

                if os.path.abspath(file_path) == os.path.abspath(output_file):
                    continue

                if is_ignored(file_path, project_dir, ignore_spec):
                    print(f"Skipping (ignored): {os.path.relpath(file_path, project_dir)}")
                    continue

                rel_path = os.path.relpath(file_path, project_dir)
                print(f"Processing: {rel_path}")

                md.write(f"### {rel_path}\n\n")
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
    save_project_to_md("./", "project_dump.md")
