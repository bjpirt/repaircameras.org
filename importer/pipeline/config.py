"""
Local settings for `process`, in config.json beside library.json (gitignored —
the values are per machine).

    {"repo_path": "../repaircameras.org"}

repo_path is the repaircameras.org checkout. A relative path is relative to this
folder, not to wherever the command was run from, so the app and the CLI agree.
`--repo` on the command line wins over it.
"""

import json
import os

import process_library as pl

CONFIG_PATH = os.path.join(pl.MANUALS_ROOT, "config.json")


class ConfigError(Exception):
    pass


def load() -> dict:
    try:
        with open(CONFIG_PATH, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return {}
    except ValueError as exc:
        raise ConfigError(f"{CONFIG_PATH} is not valid JSON: {exc}")
    if not isinstance(data, dict):
        raise ConfigError(f"{CONFIG_PATH} must hold a JSON object")
    return data


def repo_root(cli_value: str = None) -> str:
    """The checkout's absolute path, or "" when neither --repo nor config sets it."""
    if cli_value:
        return os.path.abspath(os.path.expanduser(cli_value))
    value = (load().get("repo_path") or "").strip()
    if not value:
        return ""
    return os.path.abspath(os.path.join(pl.MANUALS_ROOT, os.path.expanduser(value)))
