"""Stage 2 (§1.1): backup before any writes. Cross-platform (shutil)."""
import os
import shutil

from . import util


def run(folder: str, backup: str | None = None, **_) -> int:
    if not backup:
        base = os.path.basename(os.path.normpath(folder))
        backup = os.path.join(os.path.dirname(os.path.normpath(folder)),
                              f"{base}_backup")
    os.makedirs(backup, exist_ok=True)
    files = util.list_mp3s(folder)
    copied = 0
    for f in files:
        rel = os.path.relpath(f, folder)  # preserve subfolder structure
        dest = os.path.join(backup, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if os.path.exists(dest) and os.path.getsize(dest) == os.path.getsize(f):
            continue
        shutil.copy2(f, dest)
        copied += 1
    print(f"Backup: {copied} copied, {len(files) - copied} already present -> {backup}")
    marker = os.path.join(util.pipe_dir(folder), "backup_path.txt")
    with open(marker, "w", encoding="utf-8") as fh:
        fh.write(backup)
    return 0


def backup_exists(folder: str) -> bool:
    marker = os.path.join(folder, util.PIPE_DIR, "backup_path.txt")
    if not os.path.exists(marker):
        return False
    with open(marker, encoding="utf-8") as fh:
        return os.path.isdir(fh.read().strip())
