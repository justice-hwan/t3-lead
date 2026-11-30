#!/usr/bin/env python3
"""t3-lead role-detection hook (UserPromptSubmit) v0.

- Thread ID: environment variable T3CODE_THREAD_ID.
- Parent: the T3 header at the very start of the prompt,
  [T3 Code: the agent in T3 thread "<parent>" sent this message, not the user.]
- Role: the lead is registered with `role.py --register-lead <thread>`. A child of the lead is a verifier,
  a child of a verifier is a lane, and a child of a lane is a lane. If the parent is not registered,
  the thread is "unmanaged" (nothing is injected).
- The role is decided once, on the first prompt, and recorded in state/roles/; the same guidance
  is injected on every later prompt.
- Remote lanes: a thread created by `delegate_task` on another computer (T3 linked environment) has no parent
  thread ID in its header. Its first prompt starts with the remote header
  [T3 Code: this message came through T3 Code's tools, not from the user typing in this chat.]
  and carries a machine reference line `t3-lead-ref: lane <request-id>` near the top of the message body.
  Both together make it a lane. The header alone, or the reference line alone (typed by a user), decides
  nothing. With a thread ID the lane is recorded like any other; without one (Codex) the pair is checked
  on every prompt.
"""
import hashlib, json, os, re, sqlite3, sys, time, subprocess, fcntl
import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lib"))
import t3lead_config

try:
    CFG, CFG_ERROR = t3lead_config.load(), None
except Exception as e:  # a broken config must not break the prompt: use built-in defaults and log it
    CFG, CFG_ERROR = t3lead_config.load(use_file=False), str(e)
ROOT = CFG["home"]
ROLES = os.path.join(ROOT, "state", "roles")
LOG = os.path.join(ROOT, "state", "hook.log")
HEADER = re.compile(r'\A\s*\[T3 Code: the agent in T3 thread "([^"]+)" sent this message, not the user\.\]')
REMOTE_HEADER = re.compile(r"\A\s*\[T3 Code: this message came through T3 Code['\u2019]s tools, not from the user typing in this chat\.\]")
# the reference line must be one of the first few non-blank lines after the header
REF_LINE = re.compile(r"^t3-lead-ref: lane ([A-Za-z0-9][A-Za-z0-9._:-]*)[ \t]*$")
REF_WINDOW = 3
CHILD_ROLE = {"lead": "verifier", "verifier": "lane", "lane": "lane"}


def path_for(tid):
    return os.path.join(ROLES, hashlib.sha256(tid.encode()).hexdigest()[:32] + ".json")


def read_role(tid):
    try:
        with open(path_for(tid)) as f:
            return json.load(f)
    except Exception:
        return None


def remote_lane_ref(prompt):
    """Request ID from the reference line when the prompt starts with the remote header, else None."""
    m = REMOTE_HEADER.match(prompt)
    if not m:
        return None
    lines = [l.strip() for l in prompt[m.end():].splitlines() if l.strip()][:REF_WINDOW]
    for l in lines:
        r = REF_LINE.match(l)
        if r:
            return r.group(1)
    return None


def write_role(tid, role, parent, extra=None):
    os.makedirs(ROLES, exist_ok=True)
    rec = {"thread": tid, "role": role, "parent": parent, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if extra:
        rec.update(extra)
    tmp = path_for(tid) + ".tmp%d" % os.getpid()
    with open(tmp, "w") as f:
        json.dump(rec, f, ensure_ascii=False)
    os.replace(tmp, path_for(tid))
    return rec


def codex_thread_id(event, db_path):
    """Resolve a Codex native thread ID only when T3 records exactly one matching thread."""
    native = event.get("thread_id") or event.get("session_id")
    if not isinstance(native, str) or not native or not os.path.isfile(db_path):
        return ""
    try:
        uri = "file:" + __import__("urllib.parse", fromlist=["quote"]).quote(db_path, safe="/") + "?mode=ro"
        with sqlite3.connect(uri, uri=True, timeout=0.2) as db:
            rows = db.execute("""SELECT DISTINCT thread_id FROM orchestration_v2_projection_provider_threads
                WHERE json_extract(payload_json, '$.nativeThreadRef.nativeId') = ? AND driver = 'codex'""", (native,)).fetchall()
        return rows[0][0] if len(rows) == 1 and rows[0][0] else ""
    except (sqlite3.Error, OSError):
        return ""


def owner_rules():
    """Standing user rules: the shared set (owner_rules_dir/rules.md) and this computer's (state/owner-rules.md)."""
    lines = []
    for _label, _prefix, _path, rules in t3lead_config.owner_rule_sets(CFG):
        lines += ["- " + r for r in rules]
    return "\n".join(lines)


def log(rec):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def lead_decision(rows, session_limit, weekly_limit):
    """Each account must have at least one constrained window, with a known reset."""
    resets = []
    if not rows: return None
    now = datetime.datetime.now(datetime.timezone.utc)
    for _label, windows in rows:
        blocked = []
        for kind, limit in (("session", session_limit), ("weekly", weekly_limit)):
            remaining, reset = windows[kind]
            if remaining <= limit:
                if not isinstance(reset, str): return None
                parsed = datetime.datetime.fromisoformat(reset.replace('Z', '+00:00'))
                if parsed.tzinfo is None or parsed <= now: return None
                blocked.append(parsed.isoformat())
        if not blocked: return None
        resets.extend(blocked)
    return sorted(set(resets))


def quota_worker():
    import copy, t3lead_quota, t3lead_providers
    cfg = copy.deepcopy(CFG)
    cfg['models']['verifier'] = cfg['models']['lead']
    providers = t3lead_providers.discover(cfg['t3_settings'])
    lead = providers.get(cfg['models']['lead']['instance'], {})
    result = (t3lead_quota.read_cpa(cfg) if lead.get('cpa') else None) or t3lead_quota.read_accounts(cfg)
    if not result: return
    resets = lead_decision(result[0], cfg['lead_quota_session_percent'], cfg['lead_quota_weekly_percent'])
    print(json.dumps({'resets': resets}))


def lead_warning(tid):
    """Best-effort, bounded quota lookup and serialized window deduplication."""
    try:
        os.makedirs(ROLES, exist_ok=True)
        name = hashlib.sha256((tid + CFG['models']['lead']['instance']).encode()).hexdigest()[:32]
        path = os.path.join(ROLES, 'lead-quota-' + name + '.json')
        with open(path + '.lock', 'a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                with open(path) as f: state = json.load(f)
            except (OSError, ValueError): state = {}
            now = time.time()
            if now - state.get('checked', 0) >= 300 or now < state.get('checked', 0):
                result = subprocess.run([sys.executable, os.path.realpath(__file__), '--quota-worker'],
                                        capture_output=True, text=True, timeout=5, check=True)
                data = json.loads(result.stdout)
                state.update(checked=now, resets=data['resets'])
            resets = state.get('resets')
            warning = None
            if resets and resets != state.get('warned'):
                fallback = CFG['lead_fallback']
                warning = ("Claude is about to run out. Tell the owner once in their language, in plain words, "
                    "including the reset time(s) %s, and ask whether they want to switch this thread in T3's "
                    "model picker to lead_fallback (%s / %s). The owner must switch it; never switch it yourself."
                    % (', '.join(resets), fallback['instance'], fallback['model']))
                state['warned'] = resets
            tmp = path + '.tmp' + str(os.getpid())
            with open(tmp, 'w') as f: json.dump(state, f)
            os.replace(tmp, path)
            return warning
    except Exception:
        return None


def main():
    if len(sys.argv) == 2 and sys.argv[1] == '--quota-worker':
        try: quota_worker()
        except Exception: pass
        return
    if len(sys.argv) == 3 and sys.argv[1] == "--register-lead":
        print(json.dumps(write_role(sys.argv[2], "lead", None), ensure_ascii=False))
        return
    try:
        event = json.load(sys.stdin)
    except Exception:
        return
    tid = os.environ.get("T3CODE_THREAD_ID", "") or codex_thread_id(
        event, os.path.join(os.path.dirname(CFG["t3_settings"]), "statev2.sqlite"))
    prompt = event.get("prompt") or ""
    entry = {"t": time.strftime("%H:%M:%S"), "thread": tid[-24:], "decided": None}
    if CFG_ERROR:
        entry["config_error"] = CFG_ERROR
    if not tid:
        # The Codex app-server runs several threads in one process, so the thread ID is unknown.
        # In that case nothing is recorded; the role is decided on every prompt from the header alone
        # (the sending thread). That is enough for lanes (the leaves).
        m = HEADER.match(prompt)
        prec = read_role(m.group(1)) if m else None
        rec = {"role": CHILD_ROLE.get(prec["role"]) if prec else None} if prec else {"role": None}
        entry["why"] = "no T3CODE_THREAD_ID (header only)"
        entry["parent"] = (m.group(1) if m else "")[-24:]
        ref = None if m else remote_lane_ref(prompt)
        if ref:
            rec = {"role": "lane"}
            entry["why"] = "no T3CODE_THREAD_ID (remote header + reference line)"
            entry["ref"] = ref
    else:
        rec = read_role(tid)
    if tid and rec is None and not HEADER.match(prompt) and REMOTE_HEADER.match(prompt):
        # delegated from another computer: no parent thread ID, so the reference line decides
        ref = remote_lane_ref(prompt)
        if ref:
            rec = write_role(tid, "lane", None, {"via": "remote-ref", "ref": ref})
            entry["decided"] = "lane"
            entry["ref"] = ref
        else:
            rec = {"role": None}  # remote header without a reference line: decide nothing, record nothing
            entry["why"] = "remote header, no reference line"
    if tid and rec is None:
        m = HEADER.match(prompt)
        parent = m.group(1) if m else None
        prec = read_role(parent) if parent else None
        role = CHILD_ROLE.get(prec["role"]) if prec else None
        rec = write_role(tid, role or "unmanaged", parent)
        entry["decided"] = rec["role"]
        entry["parent"] = (parent or "")[-24:]
    role = rec["role"]
    if not tid and role == "verifier":
        role = None  # without a thread ID its children cannot find it, so never act as a verifier
    entry["role"] = role
    log(entry)
    if role == "lead" and tid and not CFG_ERROR:
        warning = lead_warning(tid)
        if warning:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": warning}}, ensure_ascii=False))
        return
    rules = {"lane": "lane.md", "verifier": "verifier.md"}.get(role)
    if not rules:
        return
    with open(os.path.join(ROOT, "rules", rules)) as f:
        ctx = t3lead_config.render(f.read(), CFG)
    owner = owner_rules()
    if owner:
        ctx += ("\n\n## Owner rules (standing rules the user gave the lead; they apply to every task, "
                "and a brief cannot loosen them)\n\n" + owner)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ctx}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
