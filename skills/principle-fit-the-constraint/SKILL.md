---
name: principle-fit-the-constraint
description: "Apply before adding, tightening, loosening, or removing anything that forces how work is done: an API shape, a type, a lint, a test, a CI gate, or a hook. Measure what it lets through and what it wrongly blocks, then let a person decide how tight it is."
disable-model-invocation: true
---

# Fit the constraint

A constraint narrows what anyone can write. Two things can go wrong.

- **Gap.** It lets bad work through. The mistake keeps happening, so someone can notice.
- **Overreach.** It blocks good work. Nobody sees the better version that never got written.

For most rules about behavior, no automatic check avoids both. Choose which error you accept, and say so.

- **Count both on real history.** Run the constraint over past bad cases and past good ones. Report how many bad ones it misses and how many good ones it blocks. If you only have bad cases, say that overreach is unknown.
- **Block the harm, not the style.** Forbid the state that caused the damage. Don't require the one solution you have in mind.
- **Start weak when unsure.** Warn first, or apply it only to new changes. Block after the counts hold up.
- **Leave a way out.** Give exceptions a visible form with a reason. Write down what would make you remove the constraint.
- **Let a person decide.** Bring the counts, the narrowest version, and what each choice gives up. Then stop. The file is easy to revert, but the code that agents copied into its shape is not.

Use [Push Checks Up](../principle-push-checks-up/SKILL.md) to choose where a constraint lives. This principle decides how much it forbids.
