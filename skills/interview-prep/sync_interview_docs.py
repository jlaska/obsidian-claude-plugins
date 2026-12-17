#!/usr/bin/env python3
"""Mirror Notion interview docs into the vault and detect when they change.

Each mirrored page is one markdown file in the docs directory. Its frontmatter is
the manifest: there is no separate list of pages.

    ---
    title: "Skip-Level Manager Interview (Engineering - IC)"
    source: https://app.notion.com/p/...
    notion_page_id: 0123abcd-0000-4000-8000-00000000abcd
    notion_last_edited: 2026-09-23T13:35:00.000Z
    content_sha256: <sha256 of the page markdown as fetched>
    captured: 2026-12-17
    tags:
      - Interviewing
      - notion-mirror
    ---

Commands (all print one JSON object on stdout):

    check  Compare every mirrored page against Notion. A page whose
           last_edited_time moved is fetched and hashed, so a touched-but-unchanged
           page is reported as ``touched``, not ``changed``.
    sync   Like check, then rewrite ``changed`` pages and bump the frontmatter of
           ``touched`` ones. ``--only ID`` limits it to some pages.
    add    Capture new pages (Notion URLs or IDs). Re-adding a mirrored page syncs it.

Per-page ``status``: ``current`` | ``touched`` | ``changed`` | ``updated`` |
``added`` | ``error`` (with ``reason``). Fetching uses the ``ntn`` CLI
(``ntn api v1/pages/<id>`` for metadata, ``ntn pages get <id>`` for content).

The mirror is overwritten on every refresh: put your own notes in your guide, not here.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import date as Date
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'daily-planner'))

import notion_convert  # noqa: E402
from prep_config import load_config  # noqa: E402
from vault_utils import parse_frontmatter, sanitize_title  # noqa: E402

MetaGetter = Callable[[str], dict]
PageGetter = Callable[[str], str]

_ID_RE = re.compile(r'([0-9a-f]{32})(?:[^0-9a-f]|$)|'
                    r'([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})', re.I)

MIRROR_NOTE = ('> [!info] Mirror of a Notion page, refreshed by the interview-prep skill. '
               'Edits here are overwritten.')


# ---------------------------------------------------------------------------
# ntn access
# ---------------------------------------------------------------------------

def _ntn(args: List[str], timeout: int = 60) -> str:
    try:
        # stdin=DEVNULL: `ntn api` reads a request body from a non-tty stdin and
        # would block forever when run from a non-interactive shell.
        proc = subprocess.run(['ntn', *args], capture_output=True, text=True, timeout=timeout,
                              stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise RuntimeError('ntn not installed')
    except subprocess.TimeoutExpired:
        raise RuntimeError(f'ntn timed out: {" ".join(args)}')
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout).strip().splitlines()
        raise RuntimeError(f'ntn {args[0]} failed: {msg[0] if msg else proc.returncode}')
    return proc.stdout


def ntn_meta(page_id: str) -> dict:
    data = json.loads(_ntn(['api', f'v1/pages/{page_id}']))
    if data.get('object') == 'error':
        raise RuntimeError(f'{data.get("code")}: {data.get("message")}')
    title = ''
    for prop in (data.get('properties') or {}).values():
        if prop.get('type') == 'title':
            title = ''.join(t.get('plain_text', '') for t in prop.get('title', []))
    return {'last_edited_time': data.get('last_edited_time', ''),
            'url': data.get('url', ''), 'title': title,
            'in_trash': bool(data.get('in_trash') or data.get('archived'))}


def ntn_page(page_id: str) -> str:
    return _ntn(['pages', 'get', page_id])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def normalize_id(ref: str) -> Optional[str]:
    """Notion URL or ID -> dashed lowercase UUID."""
    m = _ID_RE.search(ref.strip())
    if not m:
        return None
    raw = (m.group(1) or m.group(2)).replace('-', '').lower()
    return f'{raw[:8]}-{raw[8:12]}-{raw[12:16]}-{raw[16:20]}-{raw[20:]}'


def content_hash(markdown: str) -> str:
    text = markdown.replace('\r\n', '\n').strip() + '\n'
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def file_name(title: str) -> str:
    # Drop emoji and other symbols outside the BMP, then make it wikilink-safe.
    clean = ''.join(ch for ch in title if ord(ch) < 0x10000 and ch not in '️')
    clean = re.sub(r'[☀-➿]', '', clean)
    return sanitize_title(clean) or 'Untitled'


def _yaml_str(s: str) -> str:
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'


def render(page_id: str, meta: dict, raw: str, today: str) -> Tuple[str, str]:
    """Return (title, file content) for a fetched page."""
    warnings: List[str] = []
    norm = notion_convert._normalize_ntn(raw)
    if norm is None:
        raise RuntimeError('unrecognised ntn output')
    body, ntn_title = norm
    title = (meta.get('title') or ntn_title or 'Untitled').strip()
    md = notion_convert._convert_markup(body.replace('\x01', ''), None, warnings)
    md = notion_convert._scrub_images(md).strip()
    url = meta.get('url') or f'https://app.notion.com/p/{page_id.replace("-", "")}'
    fm = '\n'.join([
        '---',
        f'title: {_yaml_str(title)}',
        f'source: {url}',
        f'notion_page_id: {page_id}',
        f'notion_last_edited: {meta.get("last_edited_time", "")}',
        f'content_sha256: {content_hash(raw)}',
        f'captured: {today}',
        'tags:',
        '  - Interviewing',
        '  - notion-mirror',
        '---',
    ])
    doc = f'{fm}\n\n{MIRROR_NOTE}\n> Source: [{title}]({url})\n\n# {title}\n\n{md}\n'
    return title, doc


def mirrored(docs_dir: Path) -> Dict[str, Path]:
    """notion_page_id -> file, for every mirrored page in docs_dir."""
    out: Dict[str, Path] = {}
    if not docs_dir.is_dir():
        return out
    for f in sorted(docs_dir.glob('*.md')):
        fm = parse_frontmatter(f.read_text(encoding='utf-8'))
        pid = normalize_id(fm.get('notion_page_id', ''))
        if pid:
            out[pid] = f
    return out


def _set_fm(path: Path, updates: Dict[str, str]) -> None:
    text = path.read_text(encoding='utf-8')
    end = text.find('\n---', 3)
    head, rest = text[:end], text[end:]
    for k, v in updates.items():
        head = re.sub(rf'^{re.escape(k)}:.*$', f'{k}: {v}', head, flags=re.M)
    path.write_text(head + rest, encoding='utf-8')


def _write(docs_dir: Path, existing: Optional[Path], title: str, doc: str) -> Path:
    target = docs_dir / f'{file_name(title)}.md'
    if existing and existing != target and target.exists():
        target = existing  # never clobber another page's file on a rename collision
    docs_dir.mkdir(parents=True, exist_ok=True)
    target.write_text(doc, encoding='utf-8')
    if existing and existing != target and existing.exists():
        existing.unlink()  # the page was renamed in Notion
    return target


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def check_one(pid: str, path: Path, get_meta: MetaGetter, get_page: PageGetter,
              apply: bool, today: str, docs_dir: Path) -> dict:
    fm = parse_frontmatter(path.read_text(encoding='utf-8'))
    item = {'page_id': pid, 'file': str(path), 'title': fm.get('title', '').strip('"'),
            'captured': fm.get('captured', ''), 'notion_last_edited': fm.get('notion_last_edited', '')}
    try:
        meta = get_meta(pid)
        if meta.get('in_trash'):
            return {**item, 'status': 'error', 'reason': 'page is in the Notion trash'}
        if meta.get('last_edited_time') == fm.get('notion_last_edited'):
            return {**item, 'status': 'current'}
        raw = get_page(pid)
        item['remote_last_edited'] = meta.get('last_edited_time', '')
        if content_hash(raw) == fm.get('content_sha256'):
            if apply:
                _set_fm(path, {'notion_last_edited': meta.get('last_edited_time', '')})
            return {**item, 'status': 'touched'}
        if not apply:
            return {**item, 'status': 'changed'}
        title, doc = render(pid, meta, raw, today)
        new_path = _write(docs_dir, path, title, doc)
        return {**item, 'file': str(new_path), 'title': title, 'status': 'updated'}
    except Exception as exc:
        return {**item, 'status': 'error', 'reason': str(exc)}


def run_check(docs_dir: Path, apply: bool, only: Optional[List[str]] = None,
              get_meta: MetaGetter = ntn_meta, get_page: PageGetter = ntn_page,
              today: Optional[str] = None) -> dict:
    today = today or Date.today().isoformat()
    pages = mirrored(docs_dir)
    wanted = {normalize_id(o) for o in only} if only else None
    results = [check_one(pid, p, get_meta, get_page, apply, today, docs_dir)
               for pid, p in pages.items() if wanted is None or pid in wanted]
    return _summary(docs_dir, results)


def run_add(docs_dir: Path, refs: List[str], get_meta: MetaGetter = ntn_meta,
            get_page: PageGetter = ntn_page, today: Optional[str] = None) -> dict:
    today = today or Date.today().isoformat()
    pages = mirrored(docs_dir)
    results = []
    for ref in refs:
        pid = normalize_id(ref)
        if not pid:
            results.append({'ref': ref, 'status': 'error', 'reason': 'not a Notion URL or page ID'})
            continue
        if pid in pages:
            results.append(check_one(pid, pages[pid], get_meta, get_page, True, today, docs_dir))
            continue
        try:
            meta = get_meta(pid)
            title, doc = render(pid, meta, get_page(pid), today)
            path = _write(docs_dir, None, title, doc)
            pages[pid] = path
            results.append({'page_id': pid, 'file': str(path), 'title': title, 'status': 'added'})
        except Exception as exc:
            results.append({'page_id': pid, 'status': 'error', 'reason': str(exc)})
    return _summary(docs_dir, results)


def _summary(docs_dir: Path, results: List[dict]) -> dict:
    counts: Dict[str, int] = {}
    for r in results:
        counts[r['status']] = counts.get(r['status'], 0) + 1
    return {'docs_dir': str(docs_dir), 'counts': counts, 'pages': results}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('command', choices=['check', 'sync', 'add'])
    ap.add_argument('refs', nargs='*', help='add: Notion URLs or page IDs')
    ap.add_argument('--vault-root', required=True)
    ap.add_argument('--docs-dir', help='override config docs_dir (relative to the vault)')
    ap.add_argument('--only', action='append', help='sync/check: limit to this page (repeatable)')
    args = ap.parse_args(argv)

    docs_dir = Path(args.vault_root) / (args.docs_dir or load_config()['docs_dir'])
    if args.command == 'add':
        if not args.refs:
            ap.error('add needs at least one Notion URL or page ID')
        out = run_add(docs_dir, args.refs)
    else:
        out = run_check(docs_dir, apply=args.command == 'sync', only=args.only)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 1 if out['counts'].get('error') else 0


if __name__ == '__main__':
    sys.exit(main())
