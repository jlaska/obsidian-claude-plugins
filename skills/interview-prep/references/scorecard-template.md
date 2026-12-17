# Scorecard template

The shape of a generated `## Interview Scorecard (draft)`. It is a draft for the interviewer to edit and paste into Ashby. Nothing here is submitted anywhere.

Do not use `---` lines inside the body: the section writer treats `---` as the end of the section.

```markdown
## Interview Scorecard (draft)

%% interview-prep: scorecard drafted <YYYY-MM-DD HH:MM> from <transcript source> %%
> [!warning] Draft. Check every claim against your own memory of the interview before submitting in Ashby.

#### Ashby form fields (proposed)

- **Overall Recommendation:** <4 - Strong Yes | 3 - Yes | 2 - No | 1 - Strong No>
- **🎯 Would you hire this person, and where do you think they'd fall in performance?:** <performance band, e.g. "Top 50%: …", worded as on the form>
- **💡 Values Alignment:** <values with clear evidence, from: Egoless, Truth Seeking, Kaizen Mindset, Batteries Included, Undeniable>

**Summary:** <2–3 sentences: what the candidate showed, against the round's scope>

### Round outcomes

<One line per outcome the round's doc defines, e.g. for a skip-level: honest picture landed, async/written, project hygiene, full-loop ownership, light technical check. Rate each Strong / Mixed / Weak / Not covered, with the evidence.>

- **<Outcome>:** <rating>. <Evidence: what they said, close to their words, with the question it answered>

### Values heard

<Only values with evidence in the transcript. An unheard value is listed as "Not heard", not as a weakness.>

- **<Value>:** <Strong | Mixed | Weak | Not heard>. <Evidence>

### Concerns / follow-ups for later rounds

- <Specific gap, with the question that exposed it>

### Growth area

<One named growth area (for a No: the main reason for it).>

### Questions they asked

- <Their questions, and whether they were strong or a yellow flag per the round's doc>
```

## Rules

- **Mirror the Ashby form.** The three form fields at the top match the scorecard as Ashby renders it (seen through `get_submitted_feedback`). If an earlier submission by the same user shows different field names or band wording, copy those instead.
- **Values Alignment lists only values with evidence.** The training says an unchecked value means "not heard", not "lacking".

- **Evidence only.** Each rating cites something the candidate said. Quote or closely paraphrase, and name the question it answered. Never infer a value from tone or how engaging they were.
- **Patterns over one-offs.** Say when the same behaviour showed up in more than one story.
- **Be honest about thin signal.** If the transcript is partial or a topic wasn't covered, say "Not covered" rather than guessing.
- **Use the rubrics.** Use the round's doc for good/okay/bad bands, and the values doc for the values.
