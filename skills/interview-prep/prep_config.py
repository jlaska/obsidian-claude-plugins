#!/usr/bin/env python3
"""User configuration for the interview-prep skill.

Company-specific paths live in a config file, not in the skill:

    $XDG_CONFIG_HOME/obsidian-productivity/interview-prep/config.yaml
    (default: ~/.config/obsidian-productivity/interview-prep/config.yaml)

Override the location with the ``INTERVIEW_PREP_CONFIG`` environment variable.
A missing file means defaults. Values in the file are merged over ``DEFAULTS``.

Keys (paths are relative to the vault root):

    docs_dir: INTERVIEWING/Notion          # mirrored Notion interview docs
    guide: INTERVIEWING/Interview Guide.md # your own interview guide (source of truth)
    title_regex: '^Interview (?P<candidate>.+?) for (?P<role>.+?)(?: - (?P<round>[^-]+))?$'

``title_regex`` is matched against the meeting title (the file stem without the
``YYYY-MM-DD - `` prefix). It must define ``candidate``; ``role`` and ``round`` are
optional groups.

Run directly to print the effective config as JSON.
"""

import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'daily-planner'))

PLUGIN_NAME = 'obsidian-productivity'
SKILL_NAME = 'interview-prep'

DEFAULTS: Dict[str, Any] = {
    'docs_dir': 'INTERVIEWING/Notion',
    'guide': 'INTERVIEWING/Interview Guide.md',
    'title_regex': r'^Interview (?P<candidate>.+?) for (?P<role>.+?)(?: - (?P<round>[^-]+))?$',
}


def config_path() -> Path:
    override = os.environ.get('INTERVIEW_PREP_CONFIG')
    if override:
        return Path(override).expanduser()
    base = os.environ.get('XDG_CONFIG_HOME') or str(Path.home() / '.config')
    return Path(base) / PLUGIN_NAME / SKILL_NAME / 'config.yaml'


def _parse(text: str) -> Any:
    try:
        import yaml  # type: ignore
        return yaml.safe_load(text)
    except ImportError:
        from skill_config import parse_simple_yaml
        return parse_simple_yaml(text)


def load_config(path: Optional[Path] = None) -> Dict[str, Any]:
    cfg = dict(DEFAULTS)
    p = path or config_path()
    if not p.exists():
        return cfg
    try:
        data = _parse(p.read_text(encoding='utf-8')) or {}
    except Exception as exc:
        print(f'⚠️  interview-prep config {p} ignored: {exc}', file=sys.stderr)
        return cfg
    if not isinstance(data, dict):
        print(f'⚠️  interview-prep config {p} ignored: not a mapping', file=sys.stderr)
        return cfg
    for key in DEFAULTS:
        if isinstance(data.get(key), str) and data[key].strip():
            cfg[key] = data[key].strip()
    try:
        rx = re.compile(cfg['title_regex'])
        if 'candidate' not in rx.groupindex:
            raise re.error('title_regex must define a (?P<candidate>...) group')
    except re.error as exc:
        print(f'⚠️  interview-prep title_regex ignored: {exc}', file=sys.stderr)
        cfg['title_regex'] = DEFAULTS['title_regex']
    return cfg


if __name__ == '__main__':
    out = load_config()
    out['config_file'] = str(config_path())
    print(json.dumps(out, indent=2))
