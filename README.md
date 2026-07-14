# Running Coach

An evidence-led running coach that works in **Claude Code or Codex** and reads
from whichever providers the athlete chooses to connect: **Garmin, Strava,
and/or WHOOP**.

```text
Garmin -------- activity and/or recovery primary ----------+
Strava -------- activity primary --------------------------+--> provider layer
WHOOP --------- recovery primary --------------------------+         |
                                                                    v
           analysis + weekly retrospective -> pace recalibration -> next-week plan

explicit 12-week request + extra athlete inputs -> complete Week 1-12 plan
```

The provider layer handles authentication discovery, capability checks,
single-primary routing, normalization, and provenance. The existing coaching
formulas and decision rules remain provider-independent.

The plugin contains the methods, scripts, and templates. Personal runs,
recovery data, profiles, plans, and notes stay in a separate athlete workspace.

Its eight shared skills have deliberately separate responsibilities:

| Skill | Responsibility |
| --- | --- |
| `coach-init` | Set up or migrate an athlete workspace and verify selected providers. |
| `data-access` | Route and normalize activity and recovery evidence from the selected primaries. |
| `training-analysis` | Analyze workouts, readiness, load, race evidence, and training response. |
| `recalibrate-running-paces` | Maintain evidence-gated hard-session pace states and validation handoffs. |
| `weekly-retro` | Reconcile the completed week against the plan. |
| `weekly-plan-gen` | Generate the next executable week from current evidence. |
| `generate-running-plan` | On explicit request, build one complete Week 1-12 plan from the training library. |
| `fitness-model` | Calibrate and refresh the fitness forecast and dashboard. |

## Choose your setup

Pick one host and any providers you have authenticated. No provider is bundled
or started automatically.

| Choice | Supported role |
| --- | --- |
| Claude Code | Full plugin and `/running-coach:coach-init` command |
| Codex | Full plugin and `$running-coach:coach-init` skill |
| Garmin | Activity primary and/or recovery primary |
| Strava | Activity primary |
| WHOOP | Recovery primary |

You can use Garmin only, Strava only, Garmin + WHOOP, all three, or another
subset. Enabling providers grants workspace consent, but onboarding separately
asks for exactly one activity primary (Garmin or Strava) and at most one
recovery primary (Garmin or WHOOP). With no usable live activity provider,
onboarding can still use supported import files or manual values at lower
confidence.

## Requirements

- One host: [Claude Code](https://docs.anthropic.com/en/docs/claude-code) or
  [Codex](https://developers.openai.com/codex).
- `git` and a shell. The setup helper supports the macOS system Bash 3.2.
- Garmin: Python 3.12+, `uv`, and
  [`garmin_mcp`](https://github.com/Taxuspt/garmin_mcp).
- Strava: Node.js 18+ with `npx`.
- WHOOP: Node.js 20+ and a WHOOP developer application.
- Python 3.11+ for the provider-state validator and primary-activity
  normalizer. These runtime helpers use only the standard library. Install
  `dev/requirements.txt` only for tests and the optional import/forecast tools.

## Install

Clone the repository, enter it, then use the helper to choose one host and only
the providers you want:

```bash
./scripts/install.sh --host codex --providers garmin,strava
```

Other examples:

```bash
./scripts/install.sh --host claude --providers garmin,whoop
./scripts/install.sh --host codex --providers strava
./scripts/install.sh --host claude --providers ""
```

The helper:

1. installs this repository as a local plugin marketplace;
2. reuses an existing MCP server named `garmin`, `strava`, or `whoop` without
   changing it;
3. registers only missing providers that you selected; and
4. never prints a WHOOP client secret.

For an existing Garmin or Strava entry, the helper requires Claude Code to
report `Connected` at user scope; project/local-only entries are rejected
because they would disappear in the athlete workspace. Codex entries must at
least report `enabled: true`.
`codex mcp get` reports configuration state, not live process health, so Codex
onboarding still performs the provider health probe before using that entry.

Preview the plan without changing host configuration or starting auth:

```bash
./scripts/install.sh --host codex --providers garmin,strava,whoop --dry-run
```

Restart the selected host after setup.

### Manual plugin install

If you prefer not to use the helper:

```bash
# Claude Code
claude plugin marketplace add .
claude plugin install running-coach@running-coach-dev

# Codex
codex plugin marketplace add .
codex plugin add running-coach@running-coach-dev
```

The same `skills/` directory backs both plugin formats. `.claude-plugin/`
provides Claude/legacy marketplace metadata; `.codex-plugin/` provides the
native Codex manifest.

Provider MCPs are intentionally not bundled in either manifest or a shared
`.mcp.json`: they are optional, account-specific processes. The helper adds the
selected servers to the chosen host's user configuration instead.

## Connect providers

Authentication happens outside this repository. Never paste passwords,
tokens, or client secrets into a prompt or commit them to the athlete
workspace.

### Garmin

Install the local Garmin MCP and authenticate it before running the setup
helper:

```bash
uv tool install --python 3.12 "git+https://github.com/Taxuspt/garmin_mcp.git@4b158d414aa440350c0b5fb2e6ba769bd9126771"
garmin-mcp-auth
garmin-mcp-auth --verify
```

Then select `garmin` in `--providers`. The helper registers a read-only
running-coach allowlist and stores no Garmin credentials in this repository.
The pinned revision above is the one tested by this repository. The Garmin MCP
normally keeps its own authenticated session under `~/.garminconnect`.

If a `garmin` MCP is already registered in the selected host, the helper uses
that existing configuration as-is. This is the expected path when you already
have a local Garmin MCP.

### Strava

Select `strava` in `--providers`. The helper registers
the tested `@r-huijts/strava-mcp-server@1.2.1` package. Start a fresh host
session and ask it to connect your Strava account; the first connection opens a
browser flow.

If needed, create a Strava API application at
[Strava API settings](https://www.strava.com/settings/api). Use
`http://localhost` as the website and `localhost` as the callback domain. The
MCP keeps its resulting credentials outside this repository.

### WHOOP

Create an application at [WHOOP Developer](https://developer.whoop.com), use
`http://localhost:3000/callback` as its redirect URI, and enable these read
scopes: `read:profile`, `read:recovery`, `read:sleep`, `read:workout`,
`read:cycles`, and `read:body_measurement`.

The helper registers the tested `whoop-ai-mcp@0.6.0` package.

Export the credentials only in the terminal used for setup, then select
`whoop`:

```bash
export WHOOP_CLIENT_ID="your-client-id"
read -s WHOOP_CLIENT_SECRET && export WHOOP_CLIENT_SECRET
./scripts/install.sh --host codex --providers whoop
unset WHOOP_CLIENT_SECRET
```

Use `--host claude` for Claude Code. The helper refuses an incomplete WHOOP
registration when either environment variable is absent. The first data
request opens WHOOP's browser authorization flow.

## Start an athlete workspace

Do not use this plugin repository as the athlete workspace:

```bash
mkdir my-training
cd my-training
codex   # or: claude
```

Run the matching onboarding entry point:

```text
Codex:       $running-coach:coach-init
Claude Code: /running-coach:coach-init
```

Natural language also works: “Set up my running coach with the providers I
have connected.”

Onboarding first asks which available providers this workspace may use, then
probes only that selected set. If any enabled Garmin or Strava activity source
is usable, it requires one of them as the sole activity primary. Independently,
the user may select one Garmin or WHOOP recovery primary. A temporarily failing
primary remains the user's choice but is not queried until its required
capability verifies again; recovery metric definitions are retained with that
choice. A globally registered MCP is never used merely because it exists. It
creates both `AGENTS.md` and `CLAUDE.md`, plus:

```text
athlete/profile.md
athlete/quirks.md
athlete/data-sources.json
plan/
record/
```

`data-sources.json` records health, verified capabilities, and routing—not
credentials or executable paths. Only the selected activity primary is queried
for activities, so no cross-provider activity index is needed.

For an existing Claude-only athlete workspace, run the same onboarding entry
point once. It enters infra migration mode: existing profiles, plans, records,
and coaching values are preserved; only a missing `AGENTS.md`/`CLAUDE.md` twin
and typed provider state are added. Re-baselining happens only when explicitly
requested.

To preview the filesystem-only part before opening either host:

```bash
python3 skills/coach-init/scripts/migrate_workspace.py /path/to/athlete-workspace --dry-run
```

## Generate a complete 12-week plan

`generate-running-plan` is an independent, explicitly invoked skill. It does
not replace `coach-init`, run automatically during onboarding, or participate
in the weekly rolling loop. Use it when you want one coherent plan that defines
all of Week 1 through Week 12 from the bundled training library.

Invoke it in an athlete workspace with natural language, or use the matching
host entry point:

```text
Codex:       $running-coach:generate-running-plan
Claude Code: /running-coach:generate-running-plan
```

The skill asks for information beyond the normal workspace profile before it
generates anything. Expect to confirm:

- the plan start date, primary goal or optional race, confirmation that a
  complete 12-week artifact is wanted, and current health/safety status;
- each of the last four weeks' running volume and hard-session count, plus the
  longest run in the last 30 days;
- current and desired runs per week, available training days, and hard-session
  spacing constraints;
- a stable weekly-volume target, per-session distance limits, and plan
  difficulty preference;
- conversational running guidance, current validated hard-session pace
  anchors, and representative recent workout tolerance; and
- any current pain, illness, injury history, or other constraints that should
  narrow the plan.

Missing safety-critical inputs are requested rather than inferred. The skill
then selects and scales workouts, closes weekly distance, and audits the full
Week 1-12 result for volume, intensity, recovery spacing, deload, and taper
constraints. Later weekly retrospectives do not silently rewrite this
12-week artifact; use `weekly-plan-gen` for rolling next-week decisions.

## Provider behavior

- Activity history comes from exactly one user-selected primary: Garmin or
  Strava. Other enabled providers are not queried for activities and do not
  fill missing activity fields.
- Every normalized activity field carries its provider and capability
  provenance. Stable activity IDs are deterministic UUID5 values scoped to the
  selected provider and source ID; no persistent activity-index cache is used.
- If the activity primary is unavailable or loses a required capability, its
  selection is retained and activity discovery becomes unavailable. The coach
  reports the outage instead of silently switching providers. A switch always
  requires the user's explicit choice; transition validation rejects a state
  update that changes it without the corresponding authorization flag.
- Recovery has exactly one primary provider, chosen during onboarding. Garmin
  and WHOOP HRV/RHR/sleep series are never averaged, spliced, or used to fill a
  missing day in the other device's baseline. If it goes offline, its selection
  and established metric definitions are retained; no replacement is selected
  automatically. Recovery-primary changes use the same previous-state
  transition check.
- A listed MCP tool is only “advertised.” It becomes “verified” after a cheap,
  real, read-only call returns usable data.
- Losing one provider degrades only its capabilities; it does not authorize a
  fallback provider, invented data, or a silent primary change.

## Weekly rhythm

Before a session, ask whether the planned run is appropriate today. After a
run, ask for training and recovery analysis. At the end of the week, run the
weekly retrospective and then generate the next plan:

```text
weekly-retro -> [recalibrate-running-paces when applicable] -> weekly-plan-gen
```

The coaching methods still use the same heart-rate, threshold, load,
readiness, progression, and forecast rules; the provider layer only supplies
canonical evidence.

`recalibrate-running-paces` is the pace-state gate inside this rolling flow.
Training analysis and weekly retrospectives supply comparable benchmark and
same-domain workout evidence; the state machine decides whether a hard-session
pace is held, tested provisionally, validated, rolled back, or marked stale.
Only its ready handoff may enter an ordinary next-week plan. A provisional pace
is limited to its named validation workout and never spreads across the
12-week plan or other pace domains.

## Data and privacy

- Personal data belongs in the athlete workspace, not this plugin repository.
- MCP credentials remain in each provider/host's user configuration.
- The plugin requests read-only Garmin tools and never uploads, schedules,
  renames, or deletes activities or health data.
- WHOOP calls are serialized because concurrent refreshes can race.
- A repository leakage check guards source files from athlete data.

## Troubleshooting

First inspect the selected host's MCP list:

```bash
codex mcp list
# or
claude mcp list
```

- **Garmin is unauthorized:** run `garmin-mcp-auth --verify`; if it fails, run
  `garmin-mcp-auth` interactively and restart the host.
- **Strava has no streams:** some activities expose only summaries/laps. The
  coach reports that limitation instead of inventing dwell time or
  decoupling.
- **WHOOP refresh fails after some successful calls:** make requests serially
  before reauthorizing. If every WHOOP request fails, reconnect the MCP and run
  OAuth again.
- **A provider is installed but not used:** onboarding requires a successful
  read-only probe; tool discovery alone is not treated as authentication.
- **Import parsing fails:** provide a real CSV, Apple Health `export.xml`, or
  FIT file in `athlete/imports/`, not an enclosing ZIP or empty export.

## Development checks

```bash
python3 -m pip install -r dev/requirements.txt
python3 -m pytest skills -v
./dev/check_no_personal_data.sh
./dev/check_plugin_command_namespace.sh
./dev/check_cross_host_compat.sh
./dev/test_installer.sh
./dev/smoke_test_claude_plugin.sh
./dev/smoke_test_codex_plugin.sh
claude plugin validate .
```

The smoke tests use isolated temporary Claude/Codex configuration roots; they
do not modify the user's normal host configuration.
