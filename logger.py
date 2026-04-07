import logging
import sys
from pathlib import Path
from datetime import datetime

_BASE_DIR = Path(__file__).resolve().parent
LOGS_DIR = _BASE_DIR / "logs"
LOGS_DIR.mkdir(exist_ok=True)

_LOG_FILE = LOGS_DIR / f"travelbuddy_{datetime.now():%Y-%m-%d}.log"

_formatter = logging.Formatter(
    fmt="%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

_file_handler = logging.FileHandler(_LOG_FILE, encoding="utf-8")
_file_handler.setLevel(logging.DEBUG)
_file_handler.setFormatter(_formatter)

_console_handler = logging.StreamHandler(sys.stdout)
_console_handler.setLevel(logging.INFO)
_console_handler.setFormatter(_formatter)

_root = logging.getLogger("travelbuddy")
_root.setLevel(logging.DEBUG)
if not _root.handlers:
    _root.addHandler(_file_handler)
    _root.addHandler(_console_handler)


def get_logger(name: str) -> logging.Logger:
    return _root.getChild(name)
