"""
apps/api/middleware/storage.py
Local disk storage for PropAI generated files.
Reports saved to /app/data/reports/ inside the propai-backend container,
which is volume-mounted to /opt/propai/data/reports/ on the VM.
"""

import logging
from pathlib import Path
from config.settings import settings

log = logging.getLogger(__name__)


class PropAIStorage:
    """
    Saves and retrieves PropAI generated files from local disk.
    All paths are inside /app/data/ which is volume-mounted to the VM.
    """

    def save_report(self, content: bytes, filename: str, season: str) -> Path:
        """Save a PDF report to disk. Returns the full path."""
        folder = settings.reports_path / season
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / filename
        with open(path, "wb") as f:
            f.write(content)
        log.info(f"Report saved: {path}")
        return path

    def get_report_path(self, filename: str, season: str) -> Path | None:
        """Return path if report exists, else None."""
        path = settings.reports_path / season / filename
        return path if path.exists() else None

    def list_reports(self, season: str) -> list[dict]:
        """List all PDF reports for a season."""
        folder = settings.reports_path / season
        if not folder.exists():
            return []
        return [
            {
                "filename": f.name,
                "size_kb":  round(f.stat().st_size / 1024, 1),
                "created":  f.stat().st_mtime,
                "path":     str(f),
            }
            for f in sorted(folder.glob("*.pdf"))
        ]

    def delete_report(self, filename: str, season: str) -> bool:
        """Delete a report file. Returns True if deleted."""
        path = settings.reports_path / season / filename
        if path.exists():
            path.unlink()
            return True
        return False


storage = PropAIStorage()
