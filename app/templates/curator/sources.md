# Sources

What the curator reads, how often, and what each source may put into the store. A daily source
is read for the window since the last run (`SUMMARY.md` names its start); a weekly one in the
Sunday run (`curator/weekly.md`). Reading is all you do in any of them: nothing is sent, posted,
drafted, archived, labelled, marked read, answered or changed.

## Whose words

| Words | Where | What they can become |
| -- | -- | -- |
| The owner's, to an agent | `OWNER` lines in session digests | any type, preferences included |
| The owner's, to other people | their own chat messages and sent mail, dictations, their own meeting notes | facts, and a decision they state as their own; never a preference |
| Other people's | mail, chat, meeting summaries, calendar events, issue and pull-request text | map facts only, under the rule below |
| Published | the company website, GitHub's own records | facts about the organisation, people's roles, who holds which repository |
| An agent's | `AGENT` and `WORKER` lines | nothing until checked in a file or with a read-only command |

**Map facts from other people's words:** a project, system, client or team exists; who owns or
works on what; where a thing lives; a meeting that recurs and what it governs. Each is checked in
a second place (a repository, the issue tracker, the calendar, another message) or enters with
its one source named and is marked `single source` in the run's report. Nothing else from these
words enters.

**Never from any source:** anything personal about anyone (health, family, pay, performance,
hiring, leave); a client's commercial terms (prices, contract values, negotiations); anything
said in confidence; credentials; what one person said about another. About a person the store
holds a name, a role, what they own, how to address work to them and their work ids (chat id,
GitHub login).

## The sources

In use. The first two need nothing but this machine.

| Source | When | Read with | Look for |
| -- | -- | -- | -- |
| Claude Code and Codex sessions, started in any folder | daily | the digests `tools/collect.py` writes | rulings, instructions, new nodes and connections, facts proved wrong, traps |
| Commits in the owner's repositories | daily | `SUMMARY.md` | a new project; a project that moved or ended |

<!-- Optional rows. To switch one on: move it into the table above, put in the exact tool or
command that reads it here, and for the last three set its switch in curator/config.json.

| Mail | daily | <mail tool>: search the window without promotions and newsletters; read at most 8 threads that touch a stored project, person or client, or name a new one | new clients and projects, who owns what, a hand-over |
| Calendar | daily | <calendar tool>: the window and the next 14 days | meetings that recur and what they govern; a named milestone of a stored project |
| Chat (Slack, Teams) | daily | <chat tool>: the owner's own messages in the window; at most 5 channels that belong to a stored project | who works on what, new projects and systems, announced changes to how the company works |
| Issue tracker | daily | <tool or command> | projects started or finished, who leads them |
| Colleagues' projects | weekly | <issue tracker and `gh repo list <org>`> | work that runs alongside the owner's: one short `project/` file each, never its status; nothing with no link to the owner's work |
| Company website | weekly | a plain fetch of <address> | what the company does; the team page against `org/` |
| GitHub | daily | `SUMMARY.md` (switch `github`; needs `gh` signed in) | a new repository near the owner's work; who holds it |
| Linear | daily | `SUMMARY.md` (switch `linear_via_orca`; needs the Orca app) | finished issues, and which stored facts depend on them |
| Wispr Flow | daily | `wispr-flow.md` in the digest folder (switch `wispr_flow`; Mac app) | what the organisation is deciding around the owner's work; their own notes |
-->

## Bounds

- Depth goes where a stored project, person or system is touched, or a new one appears. A source
  that shows nothing of the kind is done in a few minutes.
- A source that cannot be reached is not worked around. It is named in the run's report and in
  the weekly summary with the reason, and the run goes on with the rest.
