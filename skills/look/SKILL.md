---
name: look
description: "Find work that agents redo a different way in every session and that nobody has noticed. Reads transcripts across sessions and repos, counts repeated one-off scripts and repeated errors, and reports what to prune. Changes nothing. Use for /zanshin:look."
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_SKILL_DIR}/scripts/look.py" *)
---

# Look

Find what no single session can see. An agent fixes an error and moves on. Only the count across sessions shows that it happened a hundred times.

This skill reports. It never edits the harness.

## 1. Choose the projects

Use the projects the user named. If they named none, run `projects` and ask which to read. Transcripts can mix employers and private work, so pass `--all-projects` only when the user asks for all of them.

```bash
"${CLAUDE_SKILL_DIR}/scripts/look.py" projects
```

## 2. Scan

```bash
"${CLAUDE_SKILL_DIR}/scripts/look.py" scan --project <part of the folder name>
```

- `variants` close to `calls` means the script was written again each time.
- `silent` counts errors that the tool result did not mark as a failure. The agent may have read the empty output as an answer.

## 3. Open the candidates

Pick up to five rows. Take repeated errors first, silent ones before the rest. For each, read real commands:

```bash
"${CLAUDE_SKILL_DIR}/scripts/look.py" match '<regex>' --project <part of the folder name> --samples 8
```

Drop a row when the samples share a file name but do different jobs. A high count alone is not a finding.

Then look for a tool that already does the job, in the repo's scripts and skills. Say which case it is:

- **Missing.** No tool does this.
- **Bypassed.** A tool exists and agents skip it.
- **Incomplete.** A tool exists and lacks the case agents need.

## 4. Judge

Give each candidate one verdict:

- **Remove.** The work does not need to happen.
- **Fix in place.** Move it out of the agent's hands. Take the highest level that works: code or data shape, then types, lint, or shell and tool settings, then a test, then a script. Write instructions last.
- **Leave.** It needs judgment each time.
- **Watch.** The evidence is thin.

## Reply

Report at most three candidates, worst harm first. For each, give the counts, one real sample, the case, the verdict, and the smallest change you suggest. Give the `match` command that will show whether the change worked. List what you left alone in one line each.

Quote no secrets, customer data, or names from the transcripts. Then stop and let the user choose.
