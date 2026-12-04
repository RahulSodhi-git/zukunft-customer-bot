"""Remove expired Demo data only within the configured customer-state directory."""
from pathlib import Path
from uuid import UUID
import shutil


def remove_demo_state(state_dir: Path, user_id: str) -> None:
    user = str(UUID(user_id))
    root = state_dir.resolve()
    folder = root / 'customers' / user
    # Refuse symlinks/out-of-root targets. Never use an unvalidated path in rmtree.
    if folder.is_symlink() or not folder.resolve().is_relative_to(root):
        raise ValueError('Unsafe cleanup target')
    for path in (root / f'{user}.json', root / f'{user}.tmp'):
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError('Unsafe cleanup target')
        path.unlink(missing_ok=True)
    if folder.exists():
        shutil.rmtree(folder)
