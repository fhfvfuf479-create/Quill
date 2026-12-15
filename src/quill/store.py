"""
Obsidian Store
Writes notes directly to Obsidian Vault
"""

from pathlib import Path
from typing import Optional

from quill.models import ExtractedNote
from quill.templates.renderer import NoteRenderer, generate_filename


class ObsidianStore:
    """
    Writes notes to Obsidian Vault as Markdown files
    No plugins required - directly writes to the vault directory
    """

    def __init__(self, vault_path: str | Path):
        """
        Initialize Obsidian store

        Args:
            vault_path: Path to Obsidian vault root
        """
        self.vault_path = Path(vault_path)
        self.renderer = NoteRenderer()

    def write_note(
        self,
        note: ExtractedNote,
        subfolder: Optional[str] = None,
        filename: Optional[str] = None
    ) -> Path:
        """
        Write a note to the vault

        Args:
            note: The extracted note to write
            subfolder: Optional subfolder within vault (e.g., "Inbox")
            filename: Optional custom filename (without .md extension)

        Returns:
            Path to the created file
        """
        # Determine target directory
        target_dir = self.vault_path
        if subfolder:
            target_dir = target_dir / subfolder

        # Ensure directory exists
        target_dir.mkdir(parents=True, exist_ok=True)

        # Generate filename
        if not filename:
            filename = generate_filename(note)

        # Add .md extension
        filename = filename if filename.endswith(".md") else f"{filename}.md"
        file_path = target_dir / filename

        # Render markdown
        content = self.renderer.render(note)

        # Write file
        file_path.write_text(content, encoding="utf-8")

        return file_path

    def check_vault_exists(self) -> bool:
        """Check if the vault directory exists"""
        return self.vault_path.exists() and self.vault_path.is_dir()

    def create_subfolder(self, name: str) -> Path:
        """Create a subfolder in the vault"""
        path = self.vault_path / name
        path.mkdir(parents=True, exist_ok=True)
        return path

    def list_notes(self, subfolder: Optional[str] = None) -> list[Path]:
        """List all markdown notes in vault/subfolder"""
        target_dir = self.vault_path / subfolder if subfolder else self.vault_path

        if not target_dir.exists():
            return []

        return list(target_dir.glob("*.md"))