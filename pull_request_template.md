<!-- Format: https://github.com/NoSpoonLabs/Agent-Skills/blob/main/skills/pr-write/rules.md. Title: the title of the issue and `(#N)`; without an issue a few words, the topic first. -->

<!-- Closes #N, only when the pull request has an issue; else leave this line out -->

## Changes
- <!-- What changed, short -->

## How to test
- <!-- Command the owner can run -->

## New checks
<!-- Optional: only in a repository with Playbook, when the branch added, changed or deleted a check: one line `<id>: <text>` per check. Otherwise leave this heading out. -->
- <!-- <id>: <text> -->

## Proof
- [ ] Test command of `AGENTS.md` passes
- [ ] `playbook check` prints `OPEN: 0` (repositories with `.playbook/`)
- [ ] Status file of the branch removed (`finish`, removal committed)
