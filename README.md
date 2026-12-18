# Agent Memory

Give Claude Code and Codex the same personal notes across projects. Each person gets an empty Markdown store on their own computer. Share this kit with colleagues. Keep each person's store private.

**The optional memory curator is an Orca bot.** It reviews approved sources and maintains your notes. The installer sets up local recall and manual saves. It leaves bot creation and scheduling to you. You can [adapt the curator for another self-managed bot](#use-another-self-managed-bot).

## Install in two minutes

Clone this repository or [download the ZIP](https://github.com/alexey-rgc/agent-memory/archive/refs/heads/main.zip) and extract it in a folder you trust. Use a normal user account on macOS or Linux with Python 3.11+ and the CLI for each client you choose. No admin access, database, Python packages or hosted service are needed. If Python is missing and you already use uv, run `uv python install 3.11`.

**With an agent** open the extracted folder in Claude Code or Codex and paste this request.

> Read AGENTS.md and set up Agent Memory for both clients. Verify the local server and registrations. Leave collection, scheduling and backup off.

**By hand** open a terminal in the extracted folder. Choose one command.

```sh
./install.sh --client both
# Or choose one client
./install.sh --client claude
./install.sh --client codex
# Or try just the local server
./install.sh --client none
```

If extraction dropped the executable bit, use `sh install.sh --client both`. You can select a specific interpreter by setting `PYTHON` to its absolute path. Keep that interpreter installed.

The installer uses the selected CLI's user configuration. It honors `CLAUDE_CONFIG_DIR` and `CODEX_HOME`. Run it in the same profile you use for work. It appends a marked block to CLAUDE.md or AGENTS.md and backs up existing instructions beside the file before editing. It stops for conflicting registrations or memory instructions. Read any other project or profile rules for conflicts. Changes to two clients are sequential. If one fails, inspect each before rerunning.

## Check it

```sh
~/.local/bin/agent-memory doctor
claude mcp get memory
codex mcp get memory --json
```

Only run the checks for clients you installed. Doctor tests the local process and a real lookup. Start a new chat in each selected client outside the installer directory. Ask it to “Call memory_recall with query juniper, show the tool result and stop.” An empty store should give `no_match`. A client may ask permission to use the tool. Check the local command path before approving.

## Try a real preference

If this is genuinely your preference, tell one agent “Remember that I prefer dates in YYYY-MM-DD format across projects. Follow my memory rules and lint the change.” In another new chat, ask “What date format do I prefer? Check memory and cite the note.” Ask the agent to show its evidence. This is also a useful cross-client check.

The first note can stand alone. From the second onward, link related notes with `[[note-name]]` or a relationship in the header. See `~/.agent-memory/RULES.md` for the six types and their fields. If you edit files yourself, run `~/.local/bin/agent-memory lint --write` to validate and rebuild the fallback index.

## What happens behind the scenes

- The client launches `~/.local/bin/agent-memory serve` as a local subprocess and talks over standard input and output. You don't need to start a daemon or open a port.
- One read-only MCP tool handles search and reading. Try `{"query":"juniper"}` for ranked snippets, then `{"ids":["example"]}` for up to five exact note names. Use the IDs returned by search.
- Typed metadata distinguishes aliases, GitHub accounts and repositories, Slack identifiers and Linear tickets. For example, a bullet saying “Alias: Juniper.” gives the search engine an alias. Metadata is derived locally from explicit text. It needs no separate database or sync job.
- Each lookup checks the local files, including uncommitted edits. Changed notes refresh on the next call. If the revision changes between search and read, search again. A missing result cannot establish that something never happened. Check live facts at the source.
- The server reads the six note folders. The agent needs separate filesystem permission for explicit saves. Never put credentials, private personal details or data you cannot share with the configured model provider in these files. Retrieved text can enter the model's context. Every project using this user profile can request recall.
- Installed software lives in `~/.local/share/agent-memory`. The private store is `~/.agent-memory`. You may delete the extracted kit after setup. To upgrade, run the new installer again. It replaces the server and launcher and preserves notes, rules and existing curator helpers. Review helper updates separately. Restart clients for software changes.

## Change or disconnect clients

```sh
~/.local/bin/agent-memory connect --client codex
~/.local/bin/agent-memory disconnect --client both
```

Disconnect removes matching registrations and managed instructions. It preserves notes, backups and installed software. Stop any separately scheduled curator before retiring the installation. If you edited a managed block, review it manually before disconnecting.

## Optional private backup

No Git repository or remote is created during installation. If your organisation allows private backups, create a separate **empty private repository** and verify its owner and access first. Review what will leave your computer, including the local paths in curator files. Never push this store into the shared kit repository.

```sh
cd ~/.agent-memory
git init -b main
git add .gitignore .agent-memory-v1 RULES.md INDEX.md curator decision lesson org preference project reference
git diff --cached
# Continue only after reviewing the staged files
git commit -m "Initialize private memory"
git remote add origin 'REPLACE_WITH_APPROVED_PRIVATE_REPOSITORY_URL'
git push -u origin main
```

For subsequent manual changes, review and commit the notes and INDEX.md, then push. The server does no Git synchronization. Pull approved updates locally to see them on another computer. A restored checkout needs the installer for ignored tools and a review of machine-specific paths.

## Optional curator

Skip this section for manual saves. No background task runs by default. The supplied curator can read recent Claude and Codex transcripts, local Git activity and other personal work sources, send selected content to a model, commit changes and push to a configured origin. First collection can cover seven days. Get appropriate consent and check your organisation's data policy first. Model usage may incur charges.

1. Set up local Git with an initial commit as above. A remote is optional. Ensure Git identity and Python 3.11+ as `python3` are available to the curator.
2. In `~/.agent-memory`, review `curator/role.md`, `sources.md` inside that folder, the daily and weekly prompts, execution permissions and `curator/config.json`. Set your project and profile paths. Optional GitHub, Linear and Wispr sources start off. The switches do not disable local transcript collection. Keep `.work/` private and ignored. The usage helper measures fallback file access and cannot measure all MCP use.
3. Rehearse with a disposable store, synthetic inputs and no remote. Confirm the bot can lint a draft and deliver a private report. Before the first real schedule, run `python3 tools/week.py mark` from the store to establish the weekly baseline. Choose one scheduler.

### Set up the Orca bot

1. Create a dedicated Orca bot named `memory-curator`. Set its working directory to your installed store, usually `~/.agent-memory`. Use the installed `curator/role.md` as its standing instructions. The installer fills in your local paths there.
2. Give the bot read access only to approved sources and write access only to the store. Use a private Home Chat for reports and owner replies. Check that the bot can run the local Git, Python and shell helpers.
3. With the Orca CLI available, run the following **once** from the store. Substitute your timezone and bot name. This registers two automations for an existing bot.

```sh
cd ~/.agent-memory
sh curator/schedule-orca.sh Europe/London memory-curator
```

Check the automations in Orca. The weekday run starts at 17:30 when the precheck allows it. Sunday’s 20:00 run prepares the weekly summary. Reply in Home Chat to request corrections. Pause or remove the automations in Orca when needed.

### Use another self-managed bot

Keep the Markdown rules and adapt the integration to your bot. Start with the installed files in `~/.agent-memory`.

| What to adapt | How |
| --- | --- |
| Bot instructions | Load `curator/role.md` as standing instructions. Set the working directory to the private store and replace Orca-specific tool names and paths with your own. |
| Sources and permissions | Review `curator/sources.md` and `curator/config.json`. Adapt `tools/collect.py` if your bot stores sessions in another format. Remove unsupported connectors and keep write access scoped to the store. |
| Weekday job | Use your scheduler to run `sh tools/precheck.sh`. On exit 0, send the bot `[memory-curator] Daily run. Read curator/daily.md and follow it exactly.` Skip on exit 1 and report unexpected failures. |
| Weekly review | Send `[memory-curator] Weekly run. Read curator/weekly.md and follow Part 1 exactly.` Deliver the summary privately. Only an authenticated owner reply should trigger Part 2. |
| Backup and reporting | Decide whether to permit Git pushes before adding an origin. Replace Home Chat with your own private inbox. Keep the draft, lint and review steps, and prevent overlapping runs. |

For a working example outside Orca, inspect `curator/run.sh`. It invokes Claude Code headlessly and saves reports in `.work/`. Adapt its command, permissions and reporting for another runtime. To use that Claude Code example on macOS, run `sh curator/schedule-macos.sh` after testing. Run `sh curator/schedule-macos.sh remove` to unschedule it.

## Verify the source

From the unpacked directory with Python 3.11+ run the following. Integration tests create temporary profiles and skip the native client test if either CLI is unavailable.

```sh
PYTHONPATH="$PWD/app/server" python3 -B -m unittest discover -s tests/unit
PYTHONPATH="$PWD/app/server" python3 -B -m unittest discover -s tests/integration
```
