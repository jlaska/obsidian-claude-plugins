#!/usr/bin/env python3
"""Find interview meeting files and write prep/scorecard sections into them.

Commands (each prints one JSON object on stdout):

    list   --vault-root V [--date YYYY-MM-DD]
           Interview meetings on a date (default today), with prep state.
    find   --vault-root V --candidate "Name" [--date YYYY-MM-DD]
           The candidate's interview meeting: the one on --date if given, else the
           next upcoming one, else the most recent past one.
    write-agenda    --meeting-file F --content-file C
           Replace the ``## Agenda`` section with C, keep any text under the old
           agenda's ``### Notes`` heading, and set ``interview_prep: <date>`` in the
           frontmatter (the re-run marker).
    write-scorecard --meeting-file F --content-file C
           Insert or replace ``## Interview Scorecard (draft)``.

An interview meeting is a file in MEETINGS/ whose title (stem without the
``YYYY-MM-DD - `` prefix) matches the configured ``title_regex``.

Meeting info fields: ``path``, ``stem``, ``date``, ``start``, ``candidate``, ``role``,
``round`` (raw title text), ``round_type`` (``skip-level`` | ``hiring-manager`` |
``peer`` | ``bar-raiser`` | ``unknown``), ``prepped`` (date or ``null``),
``has_scorecard``, ``ashby_briefing`` (URL from the invite, if any), ``notion``,
``gmeet``.
"""

import argparse
import json
import re
import sys
from datetime import date as Date, datetime
from pathlib import Path
from typing import List, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'daily-planner'))

from prep_config import load_config  # noqa: E402
from vault_utils import parse_frontmatter, upsert_section  # noqa: E402

PREP_KEY = 'interview_prep'
SCORECARD_TITLE = 'Interview Scorecard (draft)'
_STEM_RE = re.compile(r'^(\d{4}-\d{2}-\d{2}) - (.+)$')
_ASHBY_RE = re.compile(r'https://app\.ashbyhq\.com/interview-briefings/[0-9a-f-]+', re.I)
_AGENDA_RE = re.compile(r'^#{1,2} Agenda[ \t]*$', re.M)
_NOTES_RE = re.compile(r'^### Notes[ \t]*$', re.M)

ROUND_TYPES = [
    ('skip-level', re.compile(r'skip', re.I)),
    ('hiring-manager', re.compile(r'hiring\s*manager|\bHM\b', re.I)),
    ('bar-raiser', re.compile(r'bar\s*raiser', re.I)),
    ('peer', re.compile(r'peer|cross[- ]functional', re.I)),
]


def round_type(text: str) -> str:
    for name, rx in ROUND_TYPES:
        if rx.search(text or ''):
            return name
    return 'unknown'


def meeting_info(path: Path, title_rx: re.Pattern) -> Optional[dict]:
    m = _STEM_RE.match(path.stem)
    if not m:
        return None
    t = title_rx.match(m.group(2).strip())
    if not t:
        return None
    groups = t.groupdict()
    content = path.read_text(encoding='utf-8')
    fm = parse_frontmatter(content)
    ashby = _ASHBY_RE.search(content)
    rnd = (groups.get('round') or '').strip()
    return {
        'path': str(path),
        'stem': path.stem,
        'date': m.group(1),
        'start': fm.get('start', ''),
        'candidate': (groups.get('candidate') or '').strip(),
        'role': (groups.get('role') or '').strip(),
        'round': rnd,
        'round_type': round_type(rnd or m.group(2)),
        'prepped': fm.get(PREP_KEY) or None,
        'has_scorecard': f'## {SCORECARD_TITLE}' in content,
        'ashby_briefing': ashby.group(0) if ashby else None,
        'notion': fm.get('notion') or None,
        'gmeet': fm.get('gmeet') or None,
    }


def interviews(vault_root: Path, cfg: dict) -> List[dict]:
    rx = re.compile(cfg['title_regex'])
    out = []
    for f in sorted((vault_root / 'MEETINGS').rglob('*.md')):
        info = meeting_info(f, rx)
        if info:
            out.append(info)
    return out


def _norm(name: str) -> str:
    return re.sub(r'\s+', ' ', name).strip().casefold()


def find(vault_root: Path, cfg: dict, candidate: str, on: Optional[str],
         today: Optional[str] = None) -> Optional[dict]:
    today = today or Date.today().isoformat()
    mine = [i for i in interviews(vault_root, cfg) if _norm(i['candidate']) == _norm(candidate)]
    if on:
        mine = [i for i in mine if i['date'] == on]
        return mine[0] if mine else None
    upcoming = sorted((i for i in mine if i['date'] >= today), key=lambda i: (i['date'], i['start']))
    if upcoming:
        return upcoming[0]
    past = sorted(mine, key=lambda i: (i['date'], i['start']))
    return past[-1] if past else None


# ---------------------------------------------------------------------------
# Writers
# ---------------------------------------------------------------------------

def _set_prep_marker(content: str, stamp: str) -> str:
    if not content.startswith('---'):
        return f'---\n{PREP_KEY}: {stamp}\n---\n\n' + content
    end = content.find('\n---', 3)
    head = content[:end]
    if re.search(rf'^{PREP_KEY}:', head, re.M):
        head = re.sub(rf'^{PREP_KEY}:.*$', f'{PREP_KEY}: {stamp}', head, flags=re.M)
    else:
        head = head + f'\n{PREP_KEY}: {stamp}'
    return head + content[end:]


def replace_agenda(content: str, new_agenda: str, stamp: str) -> str:
    """Swap the Agenda section for ``new_agenda`` (which must start with ``## Agenda``)."""
    new_agenda = new_agenda.strip()
    if not _AGENDA_RE.match(new_agenda):
        raise ValueError('content must start with a "## Agenda" heading')
    m = _AGENDA_RE.search(content)
    if m:
        nxt = re.search(r'^#{1,2} \S', content[m.end():], re.M)
        end = m.end() + nxt.start() if nxt else len(content)
        old = content[m.start():end]
        kept = ''
        n = _NOTES_RE.search(old)
        if n:
            kept = old[n.end():].strip()
        if kept:
            n2 = _NOTES_RE.search(new_agenda)
            new_agenda = (new_agenda[:n2.end()] + '\n\n' + kept if n2
                          else new_agenda + '\n\n### Notes\n\n' + kept)
        content = content[:m.start()] + new_agenda + '\n\n' + content[end:].lstrip('\n')
    else:
        actions = re.search(r'^#{1,2} Actions[ \t]*$', content, re.M)
        if actions:
            nxt = re.search(r'^#{1,2} \S', content[actions.end():], re.M)
            at = actions.end() + nxt.start() if nxt else len(content)
        else:
            end_fm = content.find('\n---', 3) + 4 if content.startswith('---') else 0
            at = end_fm
        content = content[:at].rstrip('\n') + '\n\n' + new_agenda + '\n\n' + content[at:].lstrip('\n')
    return _set_prep_marker(content, stamp)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description='Interview meeting files: find and write.')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('list')
    p.add_argument('--vault-root', required=True)
    p.add_argument('--date')
    p = sub.add_parser('find')
    p.add_argument('--vault-root', required=True)
    p.add_argument('--candidate', required=True)
    p.add_argument('--date')
    for name in ('write-agenda', 'write-scorecard'):
        p = sub.add_parser(name)
        p.add_argument('--meeting-file', required=True)
        p.add_argument('--content-file', required=True)
    args = ap.parse_args(argv)

    if args.cmd in ('list', 'find'):
        cfg = load_config()
        root = Path(args.vault_root)
        if args.cmd == 'list':
            day = args.date or Date.today().isoformat()
            out = {'date': day, 'interviews': [i for i in interviews(root, cfg) if i['date'] == day]}
        else:
            hit = find(root, cfg, args.candidate, args.date)
            out = {'found': hit is not None, 'interview': hit}
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    path = Path(args.meeting_file)
    content = path.read_text(encoding='utf-8')
    body = Path(args.content_file).read_text(encoding='utf-8')
    if args.cmd == 'write-agenda':
        stamp = datetime.now().strftime('%Y-%m-%d %H:%M')
        try:
            new = replace_agenda(content, body, stamp)
        except ValueError as exc:
            print(json.dumps({'status': 'error', 'reason': str(exc)}))
            return 1
    else:
        text = re.sub(r'^#{1,2} ' + re.escape(SCORECARD_TITLE) + r'[ \t]*\n', '', body.strip())
        new = upsert_section(content, SCORECARD_TITLE, text.strip())
    path.write_text(new, encoding='utf-8')
    print(json.dumps({'status': 'written', 'file': str(path)}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
