"""Small persistent app settings in %APPDATA%\\G502 Hub\\settings.json."""

import json

from .winplat import config_dir

PATH = config_dir() / "settings.json"


def load():
    try:
        data = json.loads(PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def remove(*keys):
    data = load()
    if any(k in data for k in keys):
        for k in keys:
            data.pop(k, None)
        _write(data)


def update(**values):
    data = load()
    data.update(values)
    _write(data)


def _write(data):
    PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(PATH)
