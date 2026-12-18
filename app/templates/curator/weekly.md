# Weekly run: clean-up, summary, and the owner's answer

The daily runs write into the store without asking. Once a week, on Sunday at 20:00, you clean
the store up and show the owner everything that changed since the last summary, so they can
adjust or take out what they do not want. This run reads no sessions and takes in nothing new from the
daily sources: Monday's daily run does that. The limits of `curator/daily.md` hold here too.

## Part 1: clean up, then summarise

1. **Start clean and open a copy.** `cd {{MEMORY}}`, settle uncommitted files as
   step 1 of `curator/daily.md` says, read `RULES.md` and `curator/sources.md`, then
   `sh tools/draft.sh open weekly`.
2. **Read the weekly sources** in `curator/sources.md`, if it lists any, and write what differs from the store into the copy, under the same gate as a daily
   run. New files: six at most, the most connected first.
3. **Clean up**, in the copy:
   - work every warning `python3 .work/draft/tools/lint.py` prints. A path that is gone: find
     where it moved, or delete the fact. A file nothing points at: add its name to an edge of
     the file that should lead to it (a person to `people` of their project or of the company);
   - `python3 .work/draft/tools/lint.py --oldest 8`: check every bullet of those files against
     reality with read-only commands. True: set `verified:` to the date of the run. False:
     correct it from what you found, or delete it. Cannot be checked here: leave both alone;
   - a fact held twice stays in the file that owns it and leaves the other; delete status,
     progress and anything a repository document now records (leave a pointer where it holds
     beyond that repository), and a decision whose successor states what stands;
   - a file a daily run could not fit a fact into (`.work/week-notes.md` names it): split it,
     moving bullets word for word. Never shorten, merge or reword a bullet to save words;
   - make each project's edges match its body.
4. **Write it in.** `sh tools/draft.sh check` until it prints no error. It lists every bullet the
   copy removes or rewords: each must be wrong, dead, held elsewhere (name where) or moved word
   for word; put back anything else. One line per change in `.work/draft.md`, then
   `sh tools/draft.sh apply "week <date> clean-up: <n> added, <n> changed, <n> deleted"`. Nothing
   to change: `sh tools/draft.sh drop`.
5. **Gather the week.**
   - `python3 tools/week.py changes` prints every commit and changed file since the last summary
     (the daily runs, session writes, this clean-up, the owner's own corrections), writes their full
     text to `.work/week.diff`, and prints the questions still open.
   - Read `.work/week-notes.md`: the daily runs' notes, and under each "the store said" heading
     the bullets a run removed or reworded, as they stood before.
   - `python3 tools/usage.py --line` gives the line on how much agents used the store.
6. **Write the summary** to `.work/week.md` in the form below, show it as your final message,
   then `python3 tools/week.py mark`.

## The summary (your final message)

```
Memory, week to <date>: <n> added, <n> changed, <n> deleted. All of it is already written.

---
## Needs your answer: 2 questions, 1 action

> **Q3 · Should agents merge only when you say so?** (asked 2026-01-09)
> You said "don't merge this yet" on 2026-01-08. A standing rule, or for that one pull request?
> Answer: `Q3: <your answer>`

> **Q5 · <the question in one short line>** (asked 2026-01-16)
> <the context: their words quoted and dated, and the choices>
> Answer: `Q5: <your answer>`

> **Action · Sign the mail connector in again.** Not read since 2026-01-14. <the one step that fixes it>

---

Not read this week: <source>: <which days and why, when nothing is needed from the owner>

1. + org/jane.md: Jane Doe, head of data, owns the product feed. Chat #data 2026-01-12, single source
2. ~ project/web-shop.md: status now lives in docs/STATUS.md. File read 2026-01-14
3. − reference/x.md: the repository's README now records it
4. ✓ 8 files checked against reality; 2 corrected (items 5, 6)

Removed or reworded (what the store said before):
2. "Status: phase 3 of 5, due in January." Removed: status belongs in the repository.
Look twice: 1 (one source only)
Left out: <the three nearest misses, each with the test it failed>
Use, 7 days: an entry was opened in 12 of 30 (40%) sessions, the index by hand in 9; most opened: ...

Say what to change or take out, by number: "drop 3", "1: she is head of analytics", "Q3: only
when I ask". No answer keeps everything, and the questions stay open.
```

- One numbered line per file changed over the week, whatever run changed it: the fact as it
  now stands, in plain words, and its source. At most 40 lines; past that, group the smallest.
- "Removed or reworded": every bullet listed under a "the store said" heading in the notes, in
  its old words, under the number of its file, with the reason. They must be able to see
  anything that left the store without opening a diff.
- **Needs your answer** comes straight after the first line, between two rules, and holds
  everything that waits on the owner and nothing else: every open question `week.py changes` printed,
  old ones included, and every source that only a step of theirs can bring back. One quoted block
  per item: the id and the question in bold on the first line, the context under it, then how to
  answer. Never renumber a question and never drop one they have not answered. Nothing waits
  on them: leave the block out. Never put a question or a request to them anywhere else in a message.
- Under the summary, the full text: the contents of `.work/week.diff` in a code block when it is
  120 lines or fewer, otherwise its path.
- Nothing changed all week: `Memory, week to <date>: no changes.` followed by the "Needs your
  answer" block and the use line. Still run `python3 tools/week.py mark`.

## Part 2: the owner's answer

It may come in this chat or another, days later. `.work/week.md` holds what they were shown,
with its numbers; if it is missing, no summary has been shown: say so.

1. `cd {{MEMORY}} && sh tools/draft.sh open owner`, and make every change they
   asked for in the copy:
   - **take an item out:** a file the week added: `git -C .work/draft rm <file>`. A file the
     week changed or deleted: `git -C .work/draft checkout $(python3 tools/week.py base) --
     <file>`, which puts back what it said before the week. One bullet among several: edit it
     out by hand.
   - **change an item:** write what they said. Their words are the source: `source: owner <date>`.
   - **an answer to a question (`Q3: ...`):** their word. Where it is a rule, it enters as a
     preference or a decision, quoted; where it only settles the matter, nothing is written.
     Either way `python3 tools/week.py answered Q3 "<the answer>"` closes it.
2. `sh tools/draft.sh check`, one line per change in `.work/draft.md`, then
   `sh tools/draft.sh apply "review <date>: <n> taken out, <n> changed"`. Only questions
   answered and nothing to write: `sh tools/draft.sh drop`.
3. Report one line per item: what the store says now, and which questions are closed.

- Unclear which item they mean, or what they want instead: ask, and change nothing meanwhile.
- They give a reason that should hold for later runs ("never store X"): say which line of
  `RULES.md` or `curator/sources.md` you would change, and change it only on their yes.
- No answer means everything stays and every question stays open.
