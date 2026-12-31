import json

from datetime import datetime, timedelta
from pathlib import Path
import briefing.constants as c


def is_stale(path: Path, days: int = c.STALE) -> bool:
    age = datetime.now() - datetime.fromtimestamp(path.stat().st_mtime)
    return age > timedelta(days=days)


def _save_file(file: Path, data: dict, mode="x") -> None:
    path = Path(file)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, mode, encoding="utf-8") as f:
        if path.suffix.lower() in {".htm", ".html"}:
            f.write(str(data))
        else:
            json.dump(data, f, indent=4)


def open_file(file: Path) -> dict:
    with open(file, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data


def write_file(file: Path, data: dict, overwrite=False) -> None:
    try:
        _save_file(file, data, mode="x")
    except FileExistsError:
        target_json = Path(file)
        stale = is_stale(target_json)
        if overwrite or stale:
            _save_file(file, data, mode="w")
