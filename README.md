# Obsidian Claude Plugins

Obsidian vault integration skills for Claude Code.

## Overview

This repository contains Claude Code skills that integrate with Obsidian vaults to automate daily planning workflows and vault management.

## Skills

### 1. `daily-planner`

**User-invocable**: Yes (`/daily-planner`)

Automates daily planning by:
- Fetching today's Google Calendar events
- **Auto-filtering** meetings (skips broadcast events, declined meetings, personal time blocks)
- Creating daily note with meeting links
- Creating meeting files with enriched metadata (Google Meet links, descriptions, attachments, transcripts)
- Matching calendar attendees to People notes
- Supporting idempotent updates (safe to run multiple times)

**Usage**: `/daily-planner`

### 2. `obsidian-vault-discovery`

**User-invocable**: No (internal)

Discovers Obsidian vault configuration by reading:
- `.obsidian/` settings files
- `CLAUDE.md` conventions
- Returns vault paths, folder structure, and naming patterns

Used internally by other skills to determine vault configuration.

### 3. `obsidian-vault-setup`

**User-invocable**: Yes (`/obsidian-vault-setup`)

Bootstraps an Obsidian vault with standard productivity conventions:
- Checks for required folders (PEOPLE/, MEETINGS/, DAILY_NOTES/, TEMPLATES/)
- Verifies template files exist
- Creates missing items with sensible defaults
- Copies default templates (Daily Note, Meeting, People)
- Optionally creates CLAUDE.md with vault conventions

**Usage**: `/obsidian-vault-setup`

**When to use**:
- Setting up a new vault for Claude Code integration
- Ensuring vault has required conventions before using `/daily-planner`
- Verifying vault structure

### 4. `interview-prep`

**User-invocable**: Yes (`/interview-prep <candidate or meeting>`, `/interview-prep scorecard <candidate>`)

Prepares a candidate interview:
- Writes a tailored interview plan and questions into the meeting note's Agenda
- Draws on your own interview guide, Notion interview docs mirrored into the vault (with change detection), Ashby, and the candidate's People note
- After the interview, drafts a scorecard from the Ashby notetaker transcript
- `daily-planner` runs it for each of the day's interviews that hasn't been prepped yet

Configure in `~/.config/obsidian-productivity/interview-prep/config.yaml` (see `skills/interview-prep/config.example.yaml`).

## Installation

### 1. Add Marketplace

```bash
claude plugin marketplace add jlaska/obsidian-claude-plugins
```

### 2. Install Plugin

```bash
claude plugin install obsidian-productivity@obsidian-claude-plugins
```

The plugin is automatically enabled after installation.

### 3. Verify Installation

The `/daily-planner` skill should now be available in Claude Code.

## Requirements

- **Claude Code** with plugin support
- **Obsidian**
- **[gog](https://gogcli.sh)** - Google Calendar CLI tool
- Vault conventions documented in `CLAUDE.md`

## Vault Conventions

The skills expect an Obsidian vault with:
- ALL-CAPS directory names (`PEOPLE/`, `MEETINGS/`, `DAILY_NOTES/`)
- YAML frontmatter with quoted wikilinks
- Date-based folder structure for meetings and daily notes
- Templates in `TEMPLATES/` directory

See `skills/daily-planner/references/obsidian-conventions.md` for details.

## License

MIT

## Author

James Laska (jlaska@redhat.com)
