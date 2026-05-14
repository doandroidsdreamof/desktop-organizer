import argparse
import fcntl
import logging
import sys
from src.extensions import FILE_EXTENSIONS
from pathlib import Path
import shutil
import time


print("""
       _____
      /     \_____
     |            |
     |   _________|__
     |  /           /
     | /           /
     |/___________/
     
Starting desktop-organizer
""")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

MIN_AGE_SECONDS = 30
LOCK_PATH = Path.home() / ".desktop-organizer.lock"


parser = argparse.ArgumentParser(description="Internal Utility to Organize desktop")
parser.add_argument(
    "--watch", action="store_true", help="Keep running and scan periodically"
)
parser.add_argument("--interval", type=int, default=30, help="Seconds between scans")
parser.add_argument(
    "--dry-run", action="store_true", help="Log moves without performing them"
)

desktop_files_set = set()


def acquire_singleton_lock(path: Path):
    fd = open(path, "w")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        fd.close()
        return None
    return fd


def create_folders(desktop) -> None:
    logging.info("Preparing destination folders in %s", desktop)
    for name in ("screenshots", "documents"):
        folder = desktop / name
        try:
            folder.mkdir(exist_ok=True)
            logging.info("Ready: %s", folder)
        except OSError as e:
            logging.error("Failed to create -> create_folders %s: %s", folder, e)


def get_files(desktop) -> None:
    logging.info("Scanning %s for files to organize", desktop)
    scanned = 0
    for entry in desktop.iterdir():
        if entry.is_file():
            scanned += 1
            ext = entry.suffix.lower()  # get last of .
            file = FILE_EXTENSIONS.get(ext)
            if file is None:
                logging.debug("Skipping %s (no rule for %s)", entry.name, ext)
                continue
            age = time.time() - entry.stat().st_mtime # meta data for last modification
            if age < MIN_AGE_SECONDS:
                logging.debug("Skipping %s (too new, age=%.1fs)", entry.name, age)
                continue
            logging.debug("Matched %s → %s", entry.name, file)
            desktop_files_set.add(entry)
    logging.info("Scanned %d files, %d matched rules", scanned, len(desktop_files_set))


def _resolve_collision(dst: Path) -> Path:
    if not dst.exists():
        return dst
    n = 1
    while True:
        candidate = dst.with_name(f"{dst.stem} ({n}){dst.suffix}")
        if not candidate.exists():
            return candidate
        n += 1


def move_files(desktop, args) -> None:
    if not desktop_files_set:
        logging.info("Nothing to move")
        return
    logging.info("Moving %d file(s)", len(desktop_files_set))
    moved = 0
    for file_name in desktop_files_set:
        ext = file_name.suffix.lower()
        file = FILE_EXTENSIONS.get(ext)
        destination_folder = desktop / file.lower()
        dst = _resolve_collision(destination_folder / file_name.name)
        try:
            if args.dry_run:
                logging.info("[dry-run] would move %s → %s", file_name.name, dst)
            else:
                shutil.move(file_name, dst)
                logging.info("Moved %s → %s", file_name.name, dst)
            moved += 1
        except OSError as e:
            logging.error("Failed to move %s: %s", file_name.name, e)
    logging.info("Move complete: %d/%d succeeded", moved, len(desktop_files_set))


def init_poll(desktop, args) -> None:
    if args.watch:
        try:
            while True:
                get_files(desktop)
                move_files(desktop, args)
                desktop_files_set.clear()
                time.sleep(args.interval)
        except KeyboardInterrupt:
            logging.info("Interrupted, exiting")
            return
    else:
        get_files(desktop)
        move_files(desktop, args)
    return


def main() -> int:
    # review lock part
    lock_fd = acquire_singleton_lock(LOCK_PATH) # simple singleton for preventing concurrent modification  
    if lock_fd is None:
        logging.error("Another instance is already running, exiting")
        return 1
    logging.info("Acquired singleton lock: %s", LOCK_PATH)

    desktop = Path.home() / "Desktop"
    if not desktop.exists():
        logging.error("Desktop folder not found -> main: %s", desktop)
        return 1
    args = parser.parse_args()
    logging.info("Target: %s (dry_run=%s)", desktop, args.dry_run)
    create_folders(desktop)
    init_poll(desktop, args)
    logging.info("Done")
    return 0


if __name__ == "__main__":
    sys.exit(main())