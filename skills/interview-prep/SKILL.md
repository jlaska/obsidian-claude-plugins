---
name: interview-prep
description: Prepare for a candidate interview (skip-level, hiring manager, IC or manager candidates) - writes a tailored interview plan and questions into the meeting note's Agenda from your interview guide, mirrored Notion interview docs, Ashby and the candidate's People note; after the interview, drafts a scorecard from the Ashby notetaker transcript
allowed-tools:
  - Read
  - Glob
  - Grep
  - Bash
  - Write
  - Edit
  - Skill
  - AskUserQuestion
  - ToolSearch
---

# Interview Prep

Builds an interview plan for one candidate interview and writes it into the meeting file's `## Agenda`. After the interview, it drafts a scorecard into the same file.

## When to Use

- `/interview-prep Jane Doe`: prep the candidate's next (or today's) interview
- `/interview-prep my 4:30 interview`: prep by meeting reference
- `/interview-prep scorecard Jane Doe`: after the interview, draft the scorecard
- Called by **daily-planner** (Step 8) for each interview meeting on the day being planned. It passes `--from-daily-planner <meeting file path>`.

## Sources

| Source | What it gives | Required |
|---|---|---|
| Interviewer's guide (config `guide`) | **Source of truth.** Interview flow, standard questions, closing line | Yes |
| Mirrored Notion docs (config `docs_dir`) | Round scope, good/okay/bad rubrics, values, hiring framework | Yes |
| Ashby (`mcp__claude_ai_Ashby__*`) | Résumé, job description, earlier interviewers' feedback, this interview's briefing, notetaker transcript | Best effort |
| People note (`PEOPLE/<Name>.md`) | Career arc and background, via the **people-research** skill | Yes |
| Meeting file | Time, Ashby briefing link, recruiter, round from the title | Yes |

Gmail and Slack are out of scope.

## Configuration

`~/.config/obsidian-productivity/interview-prep/config.yaml` (override with `INTERVIEW_PREP_CONFIG`). See `config.example.yaml`. Paths are relative to the vault root.

- `docs_dir`: folder of mirrored Notion interview docs
- `guide`: the interviewer's own interview guide
- `title_regex`: matches interview meeting titles; must define `candidate`, and may define `role` and `round`. The default matches `Interview <Name> for <Role> - <Round>`.

Print the effective config with `python3 "$SKILL_BASE/prep_config.py"`.

## Workflow: prep

### 1. Discover the vault

```bash
SKILL_BASE="<skill_base_dir>"
CACHE_DIR="$HOME/.cache/obsidian-claude-plugins/interview-prep"
mkdir -p "$CACHE_DIR"
VAULT_ROOT=$(python3 "$SKILL_BASE/../daily-planner/discover_vault.py" | python3 -c "import json,sys; print(json.load(sys.stdin)['vault_root'])")
python3 "$SKILL_BASE/prep_config.py"
```

Replace `<skill_base_dir>` with the base directory shown at the top of this skill's context.

### 2. Resolve the interview meeting

- **From daily-planner:** use the given meeting file path.
- **Candidate name:**

  ```bash
  python3 "$SKILL_BASE/interview_meetings.py" find --vault-root "$VAULT_ROOT" --candidate "<Name>"
  ```

  This returns today's or the next upcoming interview, else the most recent past one. If it is past, say so and ask whether to continue.
- **Meeting reference** (e.g. "my 4:30 interview"): run `interview_meetings.py list --vault-root "$VAULT_ROOT" --date <YYYY-MM-DD>` and match on `start` time or title. If more than one interview matches, ask which one.

If no meeting file is found, stop. Tell the user, and suggest running `/daily-planner` for that day first.

The result gives `candidate`, `role`, `round`, `round_type`, `prepped`, `ashby_briefing`, `start` and `path`.

### 3. Re-run check

If `prepped` is set:
- **From daily-planner:** skip silently. Report "{candidate}: already prepped ({prepped})" in daily-planner's summary.
- **Manual:** ask: "The {time} interview with {candidate} was prepped on {prepped}. Refresh it? Text under `### Notes` is kept." Stop if the answer is no.

### 4. Check the interview docs are current

```bash
python3 "$SKILL_BASE/sync_interview_docs.py" check --vault-root "$VAULT_ROOT"
```

Per page `status`:
- `current`: nothing to do.
- `touched`: Notion's edit time moved but the content didn't change. Fold it into the sync below silently.
- `changed`: tell the user which docs changed in Notion since `captured` and offer to refresh. If yes, run the same script with `sync`. Run `sync` silently too when the only statuses are `touched`.
- `error`: report the page and `reason` (e.g. `ntn` not logged in → `ntn login`). Continue with the mirrored copy and say it may be stale.

When called from daily-planner, don't ask. Run `sync` and mention the updated docs in the report.

To add a new Notion doc to the mirror: `sync_interview_docs.py add --vault-root "$VAULT_ROOT" <URL or ID> …`.

### 5. Read the guidance

Read the interviewer's guide (config `guide`) in full. List `docs_dir`, then read the mirrored docs relevant to the round, matching by title:

| Round | Read |
|---|---|
| Skip-level, IC candidate | Skip-level IC guide, hiring framework, values questions |
| Skip-level, manager candidate | Skip-level IC guide as the base, plus the manager job description and hiring packet if mirrored, and values questions. There may be no manager-specific skip-level doc: say so in the agenda's scope line |
| Hiring manager | Hiring manager interview guide, hiring framework, job description |
| Any | Bar-raiser and values docs, so you know what to **leave** to the bar raiser |

If the docs a round needs aren't mirrored, say which are missing. Offer to search Notion (`mcp__claude_ai_Notion__notion-search`) and `add` them, and show what you found before adding anything.

### 6. Candidate research

1. **People note.** If `PEOPLE/<Candidate>.md` is missing or has no `%% section:dossier %%` block, invoke the **people-research** skill. Pass the connection context so it doesn't ask: `"<Candidate> — candidate interviewing for <role> at <company>; <round> interview on <date>"`. An existing dossier is used as-is.
2. **Ashby.** Load the read-only tools:

   ```
   ToolSearch("select:mcp__claude_ai_Ashby__list_interviews,mcp__claude_ai_Ashby__get_interview_details,mcp__claude_ai_Ashby__search_records_by_name,mcp__claude_ai_Ashby__get_candidate,mcp__claude_ai_Ashby__filter_records,mcp__claude_ai_Ashby__get_record_details,mcp__claude_ai_Ashby__get_submitted_feedback")
   ```

   If they aren't found (or only `authenticate` / `complete_authentication` are), the connector isn't connected. Tell the user ("Ashby isn't connected: connect it in claude.ai connector settings or `/mcp`"), continue without it, and add the gaps to Step 7's questions. Otherwise:

   1. **This interview.** The ID at the end of the meeting file's `ashby_briefing` URL **is** Ashby's `interviewEventId`. Without a briefing link, call `list_interviews(candidateName=<Candidate>)` (its default window is ±7 days; pass `onOrAfterDate`/`onOrBeforeDate` for other dates). Match on `startTime` and `interviewTitle`, and keep `applicationId`.
   2. **Briefing.** Call `get_interview_details(interviewEventId, includeInstructions=true)`. It returns:
      - the hiring team, including the **hiring manager**: name them in the agenda;
      - a résumé summary (may be null), the source, and **custom fields such as referral notes**. A referrer's stated growth area or standout example is strong input for questions;
      - `instructions`, which usually link the **hiring packet** and the **round's interview doc** in Notion. Check those pages are mirrored in `docs_dir`. If one isn't, tell the user and offer to `add` it (hiring packets are per-job, so offer them for this prep only rather than as permanent mirrors).
   3. **Earlier rounds' feedback.** Resolve the candidate ID with `search_records_by_name(entityType="candidate", query=<Candidate>)`, then call `get_candidate(candidateIds=[id], sections=["interviewFeedback","resume"])`. Interviewers often can't see the candidate record: the name search returns other people, or `get_record_details(application)` says "not found". In that case don't keep trying. Note "earlier feedback not visible to you in Ashby", and ask about earlier flags in Step 7.

   **Never call Ashby write tools** (`add_note_to_candidate`, `change_application_stage`, `create_candidate`, `consider_candidate_for_job`, or any `create_*`/`update_*`). This skill only reads.

### 7. Ask one batch of clarifying questions

Gather everything first, then list what is still unknown or conflicting. Ask in **one** `AskUserQuestion` call (up to 4 questions; put the rest in a plain-text follow-up only if needed). Typical gaps:

- **IC vs manager role,** when the title and job description don't settle it, or the candidate's current role differs (e.g. an EM applying for an IC role).
- **Round type,** when `round_type` is `unknown` or conflicts with Ashby.
- **Earlier-round flags,** when Ashby is unavailable: "Did earlier interviewers flag anything to dig into?"
- **The team they'd join** and its current state, for the honest-picture segment.
- **Interview length,** when neither the invite nor Ashby gives it.

Don't guess on any of these. Never ask what the sources already answer. From daily-planner, ask in the same way: the planner runs interactively.

### 8. Write the agenda

Draft the agenda following `references/agenda-template.md`, using the interviewer's guide for the flow, standard questions and closing line, and the round doc's rubrics. Write it to a file and let the script place it:

```bash
cat > "$CACHE_DIR/agenda.md" <<'AGENDA_EOF'
## Agenda
…
AGENDA_EOF
python3 "$SKILL_BASE/interview_meetings.py" write-agenda --meeting-file "<path>" --content-file "$CACHE_DIR/agenda.md"
```

The script replaces the old `## Agenda` (calendar-invite boilerplate included). It keeps any text under the old `### Notes`, and stamps `interview_prep:` in the frontmatter. Put the invite's useful bits (Ashby briefing link, recruiter, coordinator, recording notice) on the agenda's second line, because the script drops the rest.

### 9. Report

- The meeting file (relative to the vault) and the interview time
- Sources used: guide ✓, Notion docs ✓ (with any refreshed or stale), Ashby ✓/✗, People note created/reused
- The questions, as a short numbered list of themes
- Every assumption made and every `_(Add: …)_` left for the user

## Workflow: scorecard

Run after the interview: `/interview-prep scorecard <Name or meeting reference>`.

1. Steps 1–2 above to resolve the meeting. Usually it's the most recent past interview.
2. **Transcript from the Ashby AI Notetaker.** Load the Ashby tools as in Step 6, and get `applicationId` from `list_interviews` (step 6.2.1). Then:
   - `filter_records(objectType="transcript", filter='{"operator":"equals","field":"application","value":"<applicationId>"}', resultMode="summary")`, and pick the transcript whose `interviewTitle` and `startTime` match this interview;
   - `get_record_details(entityType="transcript", entityIds=[<transcript id>])` returns `transcriptText`, with speaker names and timestamps.

   If Ashby is unavailable or has no transcript yet (it can lag the interview), stop and say so. Ask whether to use a transcript file the user names. Never draft a scorecard without a transcript.
3. **Already submitted?** Call `get_submitted_feedback(applicationId, interviewEventId)`. If the user has already submitted, say so and show their recommendation. Ask whether a draft is still wanted (e.g. for their own notes) before continuing.
4. Read the meeting file's `## Agenda`: the plan, the questions chosen, and the interviewer's own `### Notes`. Read the round doc and the values doc (Step 5).
5. Draft the scorecard following `references/scorecard-template.md`. Write it to `$CACHE_DIR/scorecard.md` and run:

   ```bash
   python3 "$SKILL_BASE/interview_meetings.py" write-scorecard --meeting-file "<path>" --content-file "$CACHE_DIR/scorecard.md"
   ```

6. Report the proposed recommendation and the weakest-evidence ratings. Remind the user that the scorecard is a draft, and is submitted in Ashby by them. Never submit or write anything to Ashby.

## Script Reference

| Script | Purpose |
|---|---|
| `prep_config.py` | Load the config; run directly to print it |
| `sync_interview_docs.py check\|sync\|add` | Mirror Notion pages into `docs_dir` via `ntn`. The frontmatter holds `notion_page_id`, `notion_last_edited`, `content_sha256` and `captured`. `check` reports `current`/`touched`/`changed`/`error` |
| `interview_meetings.py list\|find` | Interview meeting files with candidate, role, round, round type, prep state and Ashby briefing link |
| `interview_meetings.py write-agenda\|write-scorecard` | Write the generated section into the meeting file |

Scripts reuse `discover_vault.py`, `vault_utils.py`, `notion_convert.py` and `skill_config.py` from the sibling **daily-planner** skill.

## Related Skills

- **daily-planner**: creates the interview meeting files, and runs this skill for each one (Step 8)
- **people-research**: candidate dossier
- **meeting-summarizer**: general meeting notes; this skill's scorecard mode is the interview-specific counterpart
