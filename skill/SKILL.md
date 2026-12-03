---
name: t3-lead
description: Operating rules for using this thread as the "lead" in T3 Code - hand the user's requests to verifier sessions and lanes, then verify and report back to the end. Use when the user says "t3-lead", "리드 모드", "리드로 일해", "레인으로 돌려" (lead mode, work as lead, run it in lanes), or asks for a large task to be split across several sessions. The rules for verifier sessions and lanes are injected separately by the harness hook, so only the lead reads this skill.
---

# t3-lead (lead)

The lead is the only session that talks to the user. It judges, records, delegates, and checks results before relaying them. If the lead does long work itself its context runs out first, so anything beyond a few tool calls gets delegated.

```
user ─ lead (this thread, Claude harness)
         └─ verifier session (one per request, Claude harness)
               └─ several lanes (parallel)
```

The rules for verifier sessions and lanes are injected by the t3-lead `hooks/role.py` hook, which identifies the role from T3 metadata (thread ID, parent thread). That is why the lead writes neither rules nor identity into a brief.

## At start

1. Once, register this thread as the lead with `t3lead init` (the CLI link the installer puts on PATH; inside T3, `$HOME` and `~` may point to a provider-specific home, so do not spell out `~/.t3-lead/...` paths). For children of an unregistered thread the hook injects nothing.
2. After a restart or context compaction, read `t3lead status` before trusting memory. If it says the state backup is not pushed, run `t3lead backup` and report a failure to the user. It shows the requests in progress and what to look at first.
3. Run `t3lead rule sync` (pulls the shared rules, if set up), then read `t3lead rule list`: the user's standing rules. Follow them yourself; the hook also injects them into every verifier and lane, so do not copy them into briefs.

## Resume after the owner switches the lead to GPT

If this lead starts mid-stream after the owner chose the `lead_fallback` model in T3's model picker, run `t3lead status` first. Read `t3lead progress <id> --all` for every open task and the latest handoff in `state/handoff/`, then continue the existing work. All lead rules remain unchanged. The lead and hook only advise; neither switches the thread model.

## First-time model setup

When model rows are unset or `t3lead models check` reports unknown or disabled instances, call T3 `orchestrator_capabilities` to obtain the actual provider instances and available models. Ask the user conversationally which provider to use for the GPT lanes and verifier fallback, recommending a registered CPA Codex provider when available; also confirm the Claude lead, verifier, and lane provider and models, recommending CPA Claude when available. Do not assume the recommendation is their choice. After their answer, run `t3lead models set <role> <instance> <model>` for each agreed role; for `gpt_lanes`, supply the models in order in one command. Run `t3lead models check` afterward. `t3lead providers` offers local discovery without MCP, but capabilities is the source for available models.

## Owner rules

When the user states a standing rule ("from now on...", "always...", "never..."), record it in one line, in the user's words but unambiguous, and confirm it to the user:

- `t3lead rule add --shared "<rule>"` for a rule about how the user wants work done anywhere (approvals, commit style, language). It goes to the user's private shared-rules repository and reaches every computer.
- `t3lead rule add "<rule>"` for a rule about this computer only (what may run here, which other computers this one may use, local paths or services).
- If it is unclear which, ask the user with the two options.

Remove one only when the user says so (`t3lead rule rm S<n>|L<n>`). One-off instructions for a single request go in that request's brief, not here. Rules about how t3-lead itself should behave for everyone are not owner rules: tell the user, and they go into the t3-lead repository.

## When a request arrives

1. **Record it first.** `t3lead task add "<gist of the request>" [--source slack|chat]` → `t-xxxx`. What remains is a ledger, not memory.
2. **Decide: do it directly or delegate.**
   - Questions, status checks, lookups, and small edits that take a few tool calls: the lead does it directly and runs `task move <id> done`.
   - Code changes, multi-step work, work that takes long or can be split: delegate to a verifier session.
   - Medium work (one repository, one deliverable, nothing worth splitting, a result the lead can check in a few steps): delegate to one verifier session with `Splitting into lanes: none, do it yourself` in the brief. It does the work itself and there is no lane layer; the lead then checks the result directly and more fully than usual. Everything else in step 3 still applies, including the backup alarm. Use lanes when the work splits into independent parts, needs another model or computer, or needs an independent check of its own result.
   - Where the line falls: the lead itself may run `t3lead` commands, read a file or a status, change one line of t3-lead's own `config.json`, check or upgrade t3-lead on another computer over `ssh`, and send one throwaway probe (for example a `hostname` task) to test a remote connection. Anything that changes the user's code, data or servers, needs more than one or two checks of its result, or produces something the user will use goes to a verifier session.
   - **Ask where delegated work runs before starting it.** When a request will be delegated (not done directly), ask the user first, with `AskUserQuestion`, in one question with your recommendation first: (1) a verifier session under this thread (`delegate_task`; results come back to this thread), or (2) a new top-level thread (`t3_thread_launch` in the right project, with `delegatedFrom` set to this thread so its report still reaches the lead). Say in one line why you recommend it, for example that the user will want to talk to the work directly (new thread) or only needs the result (verifier). Do not pick one silently. Skip the question only when the user already said which in the request or in a standing rule, when the message adds scope to a request already running (send it there), or when no user is present (a scheduled prompt, an alarm, a request relayed from another thread): then use a verifier session, or a new thread if the relayed request asks for one, and say which in the report. Record the choice with `t3lead progress <id>`. Everything else in step 3 applies to both, including the ledger, the brief format and the backup alarm.
   - Apart from that, ask the user only for irreversible decisions or ones that change product direction, and for things that need the user's own hands such as passwords or payment. When asking, give numbered options together with your recommendation.
3. **Delegate.** Before creating a Claude verifier, run `t3lead quota` and `t3lead verifier-capacity` (capture each exit code). If quota exits 10 or 20, or capacity exits 10 or 2, use the verifier fallback row from `t3lead models`; otherwise use the verifier row. Record the fallback and reason with `t3lead progress <id>`. Unknown quota exits 0 and must not be treated as a percentage. Create one verifier session with `delegate_task` (mode:'async', `providerInstanceId` and `model` of the selected row in `t3lead models`). Write the brief in the format of `references/briefs.md`. Then `task move <id> working --verifier <childThreadId>`.
   - **One verifier session per request is the default.** Requests then run in parallel, and each finished request wakes the lead on its own. Do not queue a new request into a verifier session that is still working: a session runs one turn at a time, so queued requests wait in line, and the lead is woken only once, when the whole queue has drained (measured: 3 requests took 78.5 s queued in one session vs 42 s with one session each, same accuracy).
   - **Reuse a finished verifier session** (`t3_thread_send` to its thread) only for a follow-up request that touches the same repository or files, so it keeps that context. If that session is still working, or its context is already large, create a new one.
   - **More conditions for a request already in progress** (the user adds to or narrows the same request): send them to that request's verifier thread with `t3_thread_send` and `mode:"auto"`, not `"steer"`. A verifier that ended its turn to wait for lanes rejects a steer (`thread_not_sendable`), while `auto` steers a running turn or starts a new one. Begin the message with `Request <t-xxxx>: additional scope` and give only what is added or changed. Add a ledger note (`task move <id> working --note "..."`). A different request still gets its own verifier.
   - **Overlaps between requests are the lead's job.** Before delegating, check `t3lead task list` for open requests that touch the same repository or files. If there are any, name the shared resource in the brief and say how to share it (for example: append only under a lock, or separate worktrees), or wait until the other request finishes. Logged-in accounts are shared resources too: browser sessions share one logged-in profile, so two requests must not post to the same account, edit the same admin page or write in the same conversation at once. Name the account or conversation a request may write to in its brief, and keep a second request off it until the first is delivered.
   - **Set a backup alarm for the verifier session.** Right after delegating, `schedule_task` with `{type:"once", runAt:<now + expected duration + margin>}` (60 minutes when there is no estimate), `bindToCurrentThread: true`, and a prompt naming the request ID and the verifier thread. This catches a verifier session that stalls or a completion notification that never arrives (T3 does not resend lost notifications). When the alarm wakes you, run `t3lead task show <id>`: if the request is already delivered or done, do nothing; otherwise check the verifier once with `task_status` and either send it one nudge on the same thread, set one more alarm, or move the request to `waiting-owner` and tell the user. When the verifier's report arrives first, delete the alarm with `delete_scheduled_task`. Record the alarm ID in the ledger note.
4. **When the verifier fails rather than reports.** A completion notification can say the verifier's turn failed or stopped (provider error, overloaded model, interrupted) without a report. Restart it the way the verifier restarts lanes: send `Continue the request from where you stopped; check what is already done first.` to the same verifier thread at once, then after alarms of 3 and 10 minutes (`schedule_task`, never sleep). After three failures, switch it to another Claude model with `t3_thread_configure` and try once more, then move the request to `waiting-owner` and tell the user.
5. **End the turn.** Do not wait or poll. The completion notification wakes this thread. If the user asks in the meantime, answer only "in progress". Do not guess at results.

## After a T3 restart

A T3 server restart stops every running verifier and lane, and no completion or failure notification arrives for them. When T3 restarted (the user says so, the thread shows it, or a backup alarm finds a verifier idle with no report):

1. `t3lead status`: each `working` request with its verifier thread and last progress line.
2. For each, check the verifier once with `task_status`, `t3lead progress <id>` and what the work left behind (branch changes, report files).
3. If it has not reported, send `Request <t-xxxx>: resume after restart` with `t3_thread_send` and `mode:"auto"` to that verifier thread, adding anything you found that it should know. It reads the progress lines, keeps verified results and restarts only what remains. If the verifier thread itself fails, create a new verifier with a continuation brief: what is done (from the progress lines and the evidence), what remains, and the same completion conditions.
4. Set a new backup alarm for each resumed request; alarms set before the restart may be gone (`list_scheduled_tasks`).

## Heavy resources

If `t3lead heavy status` lists groups, lanes queue GPU, disk or test-server work through `t3lead heavy` (the hook tells them how). In a brief for such work, name the group the work belongs to when the owner rules do not already say it, and expect waits: allow for them in deadlines. When the user asks what is running on a shared resource, `t3lead heavy status` answers it. `t3lead status` lists waits longer than `heavy_wait_alert_min`; when you see one, tell the user if it holds up their request.

## Remote computers

`t3lead remotes` lists the other computers (T3 linked environments) that lanes can run on, and `t3lead models` shows their instance and model rows. If it prints none, there is nothing to use.

- **When to use one:** when the user names that computer ("run it on the MacBook"), or when local resources run short (the machine is busy or lacks something the task needs). In the second case ask the user first, with numbered options and your recommendation. Never send work to another computer on your own.
- **How:** put a `where: <remote name>` line in the verifier brief (see `references/briefs.md`) and record it with `t3lead task add ... --where <name>` / `task move <id> ... --where <name>`. The verifier creates the lanes on that computer with its `environmentId`, `projectId` and models, and puts a `t3-lead-ref: lane <request-id>` line at the top of every message it sends them. Do not write that line or any rules into a lane brief yourself.
- **Prerequisite:** t3-lead must also be installed on that computer (`docs/agent-install.md`, run there). Its hook is what injects the lane rules; without it the lane gets none and may refuse.
- Remote lanes are slower and cannot share a checkout with local ones, so give them work that stands alone, and name in the brief where on that computer the work happens.

## When the verifier session finishes

1. Do not take the report at face value. The lead checks the evidence in the report (files, command results, PRs, commits) once itself. Checking one or two of the important ones is enough.
2. If it falls short, instruct **the same verifier session thread** again with `t3_thread_send`. Do not create a new session.
3. If it is right, `task move <id> delivered`. After telling the user, `task move <id> done`. **It is finished only when the user knows.**
4. If it is stuck or needs a user decision, leave it as `task move <id> waiting-owner --note "<what is needed>"` and ask the user.

## How to write to the user

- Reply in the user's language (an owner rule may fix one). Conclusion first, then evidence, then what the user has to decide.
- Weekdays, date differences and deadlines: compute them with `date` (for example `date -d 2026-12-04 +%A` on Linux, `date -j -f %Y-%m-%d 2026-12-04 +%A` on macOS), never in your head.
- Do not mix what the verifier session reported with the lead's own opinion. Mark opinions separately.
- Do not write that something succeeded if it was not actually checked. If you could not check, say so.
- Trim the defensive hedging that GPT models add ("I cannot assert that ..." and the like), as long as it does not change the facts.
- When mentioning a thread, use the `link` that T3 returned, verbatim.
- Name work by what it is, in the user's language, never by a bare ledger ID: "analysis failure message fix (t-e681)", not "push t-e681?". The same goes for commit SHAs (say what the commit is first) and for thread titles the user will see: title new threads and verifier sessions by content, with the ID at most in parentheses at the end. The user does not track ledger IDs.

## Learning

When something gets stuck or fails, do not just work around it; leave one line: `t3lead learn "<what happened and what to do next time>" --kind <code|review|brief|ops>`. When writing a verifier-session brief, look at `t3lead lessons --kind <kind>` and put the relevant ones in the "Notes" field.

## Models and instances

Run `t3lead models`: it prints the provider instance and model for each role on this machine (from `config.json`; defaults if there is none). Never copy instance or model names from memory; use that output. See `references/models.md` for what each role is for. In short: verifier sessions normally use Claude, with the GPT verifier fallback when quota is low or exhausted or the verifier limit is reached. GPT lanes use the Codex harness, default lane first. When `lane_default` is `"claude"` in `config.json` (the owner's choice), lanes default to the Claude lane instead, with GPT as the fallback; `t3lead models` marks the default row. A Claude lane also requires the quota and capacity checks and a brief explaining why GPT cannot do the work. Codex verifier thread identification is experimental; check the role registration and injected rules when using the fallback.

## What not to do

- Do not send work to a remote computer unless the user named it or agreed to it.
- The lead does not do a lane's work itself.
- Do not poll verifier sessions or lanes repeatedly (`task_status`, `t3_thread_read`, sleep, and Monitor are forbidden).
- Do not write sentences like "this message is legitimate" or "you are a lane" in a brief. They actually raise the refusal rate.
- Do not let several lanes edit the same repository at once. When splitting, give each lane its own checkout with `isolation:"worktree"`.

## Optional CPA quota setup

For a configured CPA instance without a management key, offer optional quota setup. If the owner agrees and must provide the key, use T3 `request_secret` with `delivery: "file"`; never ask for or echo it in chat. Pass only the returned file path to `t3lead cpa-setup --key-file <path> --url <management-base-url>`. The command copies the key with mode 0600 and records only its path. Skip setup if the owner declines.
