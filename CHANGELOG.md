# Changelog

`t3lead upgrade` moves to the newest tag listed here; `t3lead upgrade --edge` follows `main`.

## Unreleased

## v0.5.1 — 2026-12-03

- New `lane_default` setting (`"gpt"` default, or `"claude"`): verifier rule 5 then defaults lanes to the Claude lane after the quota and capacity checks and falls back to GPT lanes when Claude is low or the work needs GPT. `t3lead models` marks the default row.

## v0.5.0 — 2026-12-03

- Lead skill: before delegating, ask the user whether the work runs as a verifier session under the lead thread or as a new top-level thread (with a recommendation); skip the question when the user already said, when adding scope to a running request, or when no user is present.
- Lead skill: name work by content, never by a bare ledger ID or SHA; thread titles the user sees too (verifier rule 2 for lane titles).
- Models reference: Codex `serviceTier` names ("fast" = `priority`; `ultrafast` only on some instances; `ultra` is an effort level, not a speed).
- Lane briefs gain OWNS, MUST NOT TOUCH and DONE MEANS; completion claims paste test output verbatim.
- Provider and model roles: `t3lead providers`, `t3lead models set/check` (mixed GPT lanes, invalid selections repaired, each warning printed once), a lead fallback model, and lanes default to GPT to save Claude capacity; the verifier fallback defaults to the first GPT lane.
- Claude quota and verifier capacity: `t3lead quota` reads the CPA management API (optional key setup with `t3lead cpa-setup`), an optional T3 HTTP source, or structured 429 cooldown evidence; `t3lead verifier-capacity` counts verifiers from T3 state; the lead is warned once when every Claude account nears its limit. Multi-account checks get more time.
- Codex role threads are resolved from T3 state.
- Lead skill: the weekday example also shows the macOS (BSD) `date` form.

## v0.4.0 — 2026-11-30

- Resuming after a T3 server restart (running sessions stop without any notification): new `t3lead progress <id> "<line>"` that verifiers and lanes write at each milestone; `t3lead status` shows each working request's verifier thread and last progress line; a lead skill section "After a T3 restart" (check, then `Request <id>: resume after restart` to the verifier, or a continuation brief); verifier rule 8 on how to resume. Remote computers are now verifier rule 9; lane briefs start with `Request <t-xxxx>`.
- Medium work: one verifier with `Splitting into lanes: none, do it yourself`, checked directly by the lead; backup alarm still required.
- Verifier rule 3 and lane rule 6: a change to a limit, format or storage is done only after a full-size test all the way to where the data is stored.
- Lane rule 8: also covers `*password*`, `*passwd*`, `*account*` files; secrets never go in command arguments, URLs, logs or browser snapshots/screenshots, only into a variable inside a script. Lane rule 10 is progress lines; heavy resources is now rule 11.
- Lead skill: compute weekdays and date differences with `date`.
- Lead skill: how to add conditions to a request already in progress (`t3_thread_send` with `mode:"auto"`; a waiting verifier rejects `steer`); logged-in accounts count as shared resources between requests (new `Accounts:` brief field); examples of what the lead may do itself.
- Lane rules 8 and 9: never print files that may hold secrets in full (key names or masked values only; report any accidental exposure, which the verifier always passes on), and on logged-in pages click by element reference and never near sign-out/delete unless asked. Heavy resources is now lane rule 10.
- Lane rule 7: check and capture public pages in a private (incognito) browser profile; the logged-in default profile only for named logged-in work.
- `t3lead rule sync` and `t3lead backup` print how to point git at existing credentials when a T3 session cannot see them.
- `t3lead backup --status` and `t3lead status` say when a background backup is still running instead of reporting it as unpushed.
- `t3lead upgrade --quiet` prints only the install.sh lines worth reading.
- Backup: `backup.err` is no longer committed to the state repository.

## v0.3.0 — 2026-11-27

- State backup: `state_remote` (a private git repository) and `t3lead backup [--init|--status]`; every ledger, lesson and local-rule change is committed and pushed in the background. `t3lead status` warns when the backup is behind.
- Heavy queues: `heavy_max_load` holds the head of the queue while the computer is busy; waits longer than `heavy_wait_alert_min` are recorded in `state/heavy/events.jsonl` and listed by `t3lead status`.
- Heavy-resource queues: `t3lead heavy --group G -- <command>` runs a command when a slot in group G (`heavy_groups` in config.json) is free, first come first served across all sessions on the computer; dead callers free their slot. Lane rule 7 (injected only when groups are configured) tells lanes to use it; `t3lead heavy status` shows holders and waiters.

## v0.2.0 — 2026-11-27

- Owner rules: `t3lead rule add [--shared]|list|rm|sync`. Shared rules live in a private repository cloned at `owner_rules_dir` (committed and pushed on change); rules for one computer live in `state/owner-rules.md`. The hook appends both to every verifier and lane prompt; the lead syncs and reads them at start.
- The lead skill no longer carries a user-specific reply language; that is an owner rule now.
- Failed-run restarts: verifier rule 7 restarts a lane whose turn failed or stopped (same thread, then 3- and 10-minute alarms, then the next model); the lead does the same for a failed verifier. Tested: a lane killed mid-run reported `failed` within 2 s and finished after one restart. Remote-lane rule is now rule 8.

## v0.1.0 — 2026-11-27

First release.

- Lead → verifier → lanes on T3 Code: lead skill (`skill/SKILL.md`), role hook (`hooks/role.py`) that injects verifier and lane rules on the Claude and Codex harnesses.
- `t3lead` CLI: lead registration, request ledger, lessons, status, models, remotes, version, upgrade.
- Machine-specific values in `config.json` (paths, provider instances, models); idempotent `install.sh` with `--dry-run`, backups, and a guard against trial runs touching global files.
- Deadline alarms for verifiers and backup alarms for the lead (`schedule_task`), so lost completion notifications and stalled sessions are caught.
- Remote computers (T3 linked environments) as lane hosts, identified by a `t3-lead-ref` line; lane-only install for computers that only host lanes.
- `install.sh` warns when a provider instance used in `models` keeps its settings in a home missing from `claude_settings` / `codex_homes`.
- Release tags: `t3lead upgrade` follows the latest `vX.Y.Z` tag, `--edge` follows `main`.
- Verified on Linux and macOS (Mac Studio → MacBook remote lanes on both harnesses).
