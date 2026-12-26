---
name: constrain
description: "Decide where and how tightly to stop one mistake, one repeated step, or one rule that doesn't fit. Gathers the evidence, waits for a person to choose, and writes a decision that another agent can build. Changes nothing itself. Use for /constrain."
disable-model-invocation: true
---

# Constrain

Turn one problem into one decision: which layer stops it, and how much it forbids. A person decides. This skill doesn't build anything.

## 1. Take one problem

A problem has these fields. Write `unknown` when you can't fill one. Don't guess a count.

- **What.** What happens, with one real case.
- **Count.** How often, and over what period.
- **Where.** The repo or the machine.
- **Stopped by.** What stops it today and at which layer, or `nothing`.

If you get a list, suggest up to three rows and ask which one to take. Good rows to suggest:

- The count is high and nothing stops it.
- A rule or a skill covers it, and it costs a lot or changes nothing.
- A constraint misses many bad cases or blocks good ones.
- In one repo, nothing above prose stops anything.

Then open the real case and name its cause. A constraint aimed at the wrong cause blocks good work and stops nothing.

## 2. Find the candidates

Read [Push Checks Up](../principle-push-checks-up/SKILL.md). Go through all five layers and write one line for each: how it would stop this problem, or why it can't.

Look for something that already does the job. If it exists, find out whether agents skip it or it lacks this case.

Keep up to three candidates. Always include leaving things as they are.

## 3. Measure them

Read [Fit the Constraint](../principle-fit-the-constraint/SKILL.md). For each candidate, count on real history:

- **Gap.** Past bad cases it would miss, out of how many.
- **Overreach.** Past good cases it would block, out of how many.

Try a candidate in a temporary folder. Don't change the repo or any setting. If you can't count one of these, write `unknown` and say what would show it.

## 4. Stop for the decision

Show one table: candidate, layer, gap, overreach, and what it gives up. Say which one you would pick and why, in two sentences at most. Then ask the person to choose, and end your turn.

This stop holds even when the person or another skill told you to finish without asking. Every later change takes the shape of this decision.

## 5. Write the decision

After the person chooses, reply with this record:

```
Problem:      what happens, how often, where
Cause:
Layer:
Forbids:
Still allows: the good cases it must not block
Starts as:    warn, new changes only, or block
Accepted:     the gap and overreach the person accepted
Exceptions:   how to ask for one
Replaces:     rules, skills, or review steps to delete
Remove when:
Count again:  the command, and when to run it
```

Then stop. Don't build it or offer to, even if the person asked for the fix earlier. Tell them to give the record to `/shuhari:dojo`, or to any agent that builds. The builder chooses how to build it. The builder must not change `Layer`, `Forbids`, or `Still allows`. If one of them turns out wrong, bring the problem back here.
