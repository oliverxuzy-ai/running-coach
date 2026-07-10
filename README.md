# Running Coach

An evidence-led running coach for Claude Code. It turns the data you already
have into a repeatable coaching loop:

```text
Strava + WHOOP + your notes
             |
             v
daily analysis -> weekly retrospective -> next-week plan -> repeat
             ^
             |
       /running-coach:coach-init (first-time setup)
```

The plugin contains the coaching methods, scripts, and templates. Your runs,
recovery data, profile, plans, and notes stay in **your own training
workspace**.

## What it does

- Builds a first athlete profile from Strava, WHOOP, or import files with
  `/running-coach:coach-init`.
- Analyzes completed runs using heart-rate zones, workout structure, recovery,
  weather, and training load.
- Writes a weekly execution retrospective, then generates the next week's
  plan from what actually happened.
- Maintains a fitness forecast when you choose to calibrate it.

It is deliberately conservative: the first plan does not increase volume, and
missing recovery data is treated as missing rather than guessed.

## Requirements

- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) with Node.js
  available for MCP servers.
- A Strava account. Strava is required because it supplies the completed-run
  history used to build and assess the plan.
- A WHOOP account is recommended, not required. Without it, the coach uses a
  subjective readiness check until enough recovery history is available.
- Python 3.11+ for the optional import and fitness-forecast scripts. Install
  their dependencies with `python3 -m pip install -r dev/requirements.txt`.

## Install the plugin

From a terminal, add this repository as a local Claude Code marketplace, then
install its plugin:

```bash
cd /path/to/running-coach
claude plugin marketplace add .
claude plugin install running-coach@running-coach-dev
```

Replace `/path/to/running-coach` with this repository's local directory. The
commands above match the installed Claude Code CLI's `plugin marketplace add`
and `plugin install` syntax.

Start a new Claude Code session after installing. Confirm that the command is
available by typing `/running-coach:coach-init` in that session.

## Connect Strava

This project uses the stdio MCP package `@r-huijts/strava-mcp-server` through
`npx`. Add it once at user scope:

```bash
claude mcp add --scope user strava -- npx @r-huijts/strava-mcp-server
```

Then start a new `claude` session and ask: **"Connect my Strava account."** A
browser page opens for setup.

1. Go to <https://www.strava.com/settings/api> and create a free API
   application if you do not already have one.
2. Give it any name. Use `http://localhost` as the website and `localhost` as
   the authorization callback domain.
3. Copy its Client ID and Client Secret into the setup page that opened from
   Claude, then choose **Continue to Strava**.
4. Sign in to Strava and approve access. The server saves the resulting
   connection locally, so this is normally a one-time step.

To check it later, ask Claude: **"Check my Strava connection."**

## Connect WHOOP (recommended)

This project uses the stdio MCP package `whoop-ai-mcp`. WHOOP requires a small
developer application so it can give this MCP server permission to read your
data.

1. Go to <https://developer.whoop.com> and create an application.
2. Set its redirect URI to `http://localhost:3000/callback`.
3. Enable these read scopes: `profile`, `recovery`, `sleep`, `workout`,
   `cycles`, and `body_measurement`.
4. Copy the application's Client ID and Client Secret. Keep the secret out of
   chat messages and out of this repository.
5. Register the server, replacing the placeholders in your terminal only:

   ```bash
   claude mcp add --scope user whoop \
     -e WHOOP_CLIENT_ID=your-client-id \
     -e WHOOP_CLIENT_SECRET=your-client-secret \
     -- npx -y whoop-ai-mcp
   ```

6. Start a fresh `claude` session. The first WHOOP request opens a browser
   authorization flow. Sign in and approve it.

WHOOP improves the morning readiness gate with overnight resting heart rate,
heart-rate variability, and sleep. If it is unavailable, onboarding still
works, but those values start at lower confidence until enough history exists.

## Quick start

Create a workspace for one athlete. Do not use this plugin repository itself
as the workspace.

```bash
mkdir my-training
cd my-training
claude
```

Inside Claude Code, run:

```text
/running-coach:coach-init
```

The onboarding flow first checks Strava, then optionally WHOOP. It creates
`athlete/profile.md`, `athlete/quirks.md`, a first-week plan, and the record
folders in this workspace. It asks for goals, schedule, injury history,
equipment, sleep context, language, and timezone one topic at a time.

If you do not have enough WHOOP history, choose either manual entry or import
files. Drop CSV, Apple Health `export.xml`, or FIT files into
`athlete/imports/` when prompted. The first plan uses your observed recent
volume and never steps it up.

## Your weekly rhythm

**Before a session, when you want a readiness check**

Ask Claude whether today is appropriate for the planned run. This check is
user-initiated, not an automatic daily notification.

**After a run**

Ask for a training and recovery analysis. For example: "Analyze today's run
and recovery." The coach compares the execution with the written plan and
keeps performance evidence separate from verified recovery evidence.

**At the end of each week**

Run the weekly retrospective, review the execution record, then ask for next
week's plan. The sequence is:

```text
weekly-retro -> weekly-plan-gen
```

The plan generator uses the retrospective's landed volume, recovery signals,
injury notes, and new threshold evidence. It does not assume that a preferred
training day is a rule you failed to follow.

## Data and privacy

- Personal data belongs in your training workspace, not in this plugin.
- The main athlete facts live in `athlete/profile.md` and
  `athlete/quirks.md`; plans and retrospective records remain beside them.
- Keep Strava and WHOOP credentials in Claude Code's MCP configuration. Never
  commit them, paste them into a prompt, or add them to this repository.
- This repository includes a leakage check for its own source files. It does
  not upload, sync, or share your athlete workspace.

## Troubleshooting

### WHOOP

Make WHOOP calls **serially**: wait for one request to finish before starting
the next. Its refresh token is single-use and rotates during refresh, so two
parallel calls can fight each other and leave one or both requests unable to
authenticate.

| What you see | What to do |
| --- | --- |
| Every WHOOP call returns 404 | In Claude Code, open `/mcp` and reconnect the `whoop` server. Do not edit installed package files. |
| Cloudflare error 1010 | The package's User-Agent fix may have been lost during an update. Reapply the package's documented client/OAuth User-Agent patch, then retry. |
| `400` while refreshing | The refresh token has expired. Run the WHOOP OAuth authorization flow again. |
| `Failed to refresh token` or `Re-authentication may be required` after some calls succeed | Treat it as a concurrency race first. Make one WHOOP request, wait for it to finish, then make later requests one at a time. Reconnecting or reauthorizing does not fix a parallel-call race. |

When WHOOP is temporarily unavailable, continue with the subjective readiness
check and injury notes. Do not interpret a good Strava workout as proof of
recovery.

### Strava streams are unavailable

Some Strava activities return a 404 or do not expose detailed streams. The
coach falls back to laps and activity summaries. It will state that limitation
instead of inventing heart-rate dwell time or decoupling metrics.

### Import parsing failed

Confirm that you supplied a real CSV, Apple Health `export.xml`, or FIT file,
not the enclosing ZIP or an empty export. Place the file in
`athlete/imports/` and rerun onboarding. If it still fails, use manual entry;
the profile marks those values LOW confidence and re-baselines them once real
data becomes available.

## Development checks

From the plugin repository:

```bash
python3 -m pytest skills -v
./dev/check_no_personal_data.sh
claude plugin validate .
bash dev/check_plugin_command_namespace.sh
```
