"""Opt-in Devin Local hook setup and macOS launch agent generation."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile

BRIDGE = Path(__file__).resolve().parent / "bridge" / "micro.py"
CONFIG = Path.home() / ".config" / "devin" / "config.json"


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def update(enable):
    if CONFIG.is_symlink():
        raise ValueError("Refusing to overwrite a symlink")
    source = CONFIG.read_bytes() if CONFIG.exists() else None
    config = json.loads(source, object_pairs_hook=unique_keys) if source is not None else {}
    if not isinstance(config, dict) or not isinstance(config.get("hooks", {}), dict):
        raise ValueError("Expected a JSON object with an optional hooks object")
    hooks = config.setdefault("hooks", {})
    groups = json.loads(subprocess.check_output([sys.executable, str(BRIDGE), "hook-config"]))["hooks"]
    changed = False
    for name, entries in groups.items():
        existing = hooks.get(name, [])
        if not isinstance(existing, list):
            raise ValueError(f"Expected a list for {name}")
        if enable and entries[0] not in existing:
            hooks[name] = existing + entries
            changed = True
        elif not enable and entries[0] in existing:
            existing.remove(entries[0])
            if not existing:
                del hooks[name]
            changed = True
    if not changed:
        print("No hook changes needed.")
        return
    if not hooks:
        del config["hooks"]
    CONFIG.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=CONFIG.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write((json.dumps(config, indent=2, ensure_ascii=False) + "\n").encode())
            f.flush()
            if source != (CONFIG.read_bytes() if CONFIG.exists() else None):
                raise ValueError("Config changed during setup; retry")
            os.replace(tmp, CONFIG)
        finally:
            if tmp.exists():
                tmp.unlink()
    print("Updated Devin Micro hooks. Restart Devin Desktop.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["enable-hooks", "disable-hooks", "plist"])
    args = parser.parse_args()
    if args.action == "plist":
        plistlib.dump({
            "Label": "local.devin-micro",
            "ProgramArguments": [sys.executable, str(BRIDGE), "serve"],
            "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 10,
        }, sys.stdout.buffer)
    else:
        try:
            update(args.action == "enable-hooks")
        except (ValueError, OSError) as error:
            sys.exit(f"Could not update hooks: {error}")
