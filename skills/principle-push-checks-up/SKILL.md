---
name: principle-push-checks-up
description: "Apply when deciding where to stop a mistake or a repeated manual step. Ask from the top layer down: codebase, static analysis, verification, prose, human review. Use the first layer that can stop it, then delete what it replaces below."
disable-model-invocation: true
---

# Push checks up

Stop each problem at the highest layer that can stop it. The top layers cost no tokens and never forget. The bottom two spend tokens or a person's time on every run.

Ask in order and stop at the first yes.

1. **Codebase.** Can you make the mistake impossible? Change the API, keep one supported way, or delete the old one. A script or a shell setting counts when it takes the step out of the agent's hands.
2. **Static analysis.** Can a type, lint, compiler, test, or CI check catch it every time?
3. **Verification.** Can the agent run the real thing, or prove it formally, and see the failure without a person?
4. **Prose.** Does it need judgment each time? Write a rule or a skill, then run an eval to see whether it changes what agents do. Run it again when the model changes.
5. **Human review.** Is it a call only a person can make, such as taste or product direction?

Then:

- Say why each higher layer can't stop it.
- Size the check with [Fit the Constraint](../principle-fit-the-constraint/SKILL.md) before you build it. A higher layer binds more work, so a wrong check there does more harm.
- Delete the rule, skill, or review step that the check replaces.
- Leave a problem alone if it happened once and did little harm. A check also costs time to build and keep.

The layers come from Lauren Tan's [poteto pyramid](https://www.youtube.com/watch?v=7_kbBlaCQ9k&t=2366s).
