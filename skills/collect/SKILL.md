---
name: collect
description: "Find problems that keep happening in past agent sessions, count them with a script, and suggest up to three to look at. Also shows what the sessions cost and on what. Changes and stores nothing. Use for /collect."
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_SKILL_DIR}/scripts/sessions.py" *), Bash("${CLAUDE_SKILL_DIR}/scripts/count.py" *), Bash("${CLAUDE_SKILL_DIR}/scripts/cost.py" *)
---

# Collect

Turn past work into a short list of measured problems. A person picks one. If the person asks only about cost, do the section Cost and stop. The scripts count. You read and judge, and you never write a number that a script didn't print.

## 1. Count

Read the folder the person named, or the current one. If the repo keeps its worktrees side by side, read their shared parent, so that deleted worktrees count too.

```bash
"${CLAUDE_SKILL_DIR}/scripts/sessions.py" FOLDER --since YYYY-MM-DD --until YYYY-MM-DD | "${CLAUDE_SKILL_DIR}/scripts/count.py"
```

Use the last 30 days unless the person named a period. Always pass both dates, so that the same command gives the same list later. Read other folders only when the person asks. Records can mix employers and private work.

`silent` counts failures that nothing reported. The agent may have taken the empty result as an answer.

## 2. Check that they are real

A count is a count of text until you open the cases. Add `--show KEY` to the same command, once for each row that looks worst:

- Drop a case that quotes an error, was caused on purpose, or is a normal answer, such as a search that finds nothing. Add `--drop ID` for each one and count again.
- With more than 20 cases, open the 20 it shows and report how many were real. Don't drop any.

## 3. Name the category

Give each row one or more: **failure**, **repeat** (the same work done again from the start), **correction** (a person had to step in), **waste** (tokens or time for nothing), or **other**. Use other when none fits, and say why in one line. Never force a fit.

`sessions.py` finds only failures today, and only some of them. It misses a program that prints an error while the command still ends as a success. Say that the other categories were not looked at.

## 4. Suggest up to three

Put the most harmful first. A silent failure harms more than a loud one, and a problem in many sessions more than one in a single session. For each, give:

- **What.** What happens, with one real case.
- **Count.** How many out of how many, over what period.
- **Where.** The repo or the machine.
- **Stopped by.** What stops it today, or `nothing`. Look before you write `nothing`.
- **Category.**

Mark each value as measured, read, guess, or unknown. Say what you dropped and why, and give the command that repeats the count.

Then ask which one to take to `/zanshin:constrain`, and end your turn. The person can also ask for the whole list, name something else, or pick nothing. If nothing is worth picking, say so.

## Cost

```bash
"${CLAUDE_SKILL_DIR}/scripts/cost.py" FOLDER --since YYYY-MM-DD --until YYYY-MM-DD --by prompt --by who --by kind
```

`--by` also takes `skill`, `tool`, `model`, `effort`, `context`, `session`, `project`, and `day`. Choose the folder and dates as in step 1.

Say what cost the most and which kind of token it went to. Call the dollars a list price, never what the person paid, and repeat what the script says it left out. `skill` is an estimate.

Expensive is not waste. Call it waste only with a second sign, such as `store again`, the same failing call repeated, or work that was thrown away. Don't compare effort levels or models by dollars alone, because they did different work.
