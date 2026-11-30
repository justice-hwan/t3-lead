"""Conservative Claude quota evidence from T3 provider logs."""
import datetime, glob, json, os, re, urllib.parse, urllib.request

STAMP = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z')
COOLDOWN = re.compile(r'all credentials for model (claude[\w.-]*).*?reset after ([\dhms.]+)', re.I)
PART = re.compile(r'(\d+(?:\.\d+)?)([hms])')


def cooldown(paths, now=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    active = []
    for path in paths:
        try:
            with open(path, errors='replace') as f:
                for line in f:
                    stamp = STAMP.match(line.lstrip('['))
                    try:
                        record = json.loads(line[line.index('{'):])
                        event = record['event']
                        payload = event['payload']
                        if not (record.get('provider') == 'claudeAgent' and event.get('direction') == 'incoming'
                                and event.get('stage') == 'decoded' and payload.get('type') == 'result'
                                and payload.get('is_error') is True and payload.get('api_error_status') == 429):
                            continue
                        message = payload.get('result')
                        match = COOLDOWN.search(message) if isinstance(message, str) else None
                    except (ValueError, KeyError, TypeError, AttributeError):
                        continue
                    if not stamp or not match:
                        continue
                    duration = match.group(2)
                    parts = PART.findall(duration)
                    if not parts or ''.join(a+b for a,b in parts) != duration:
                        continue
                    seconds = sum(float(n)*{'h':3600,'m':60,'s':1}[unit] for n,unit in parts)
                    start = datetime.datetime.fromisoformat(stamp.group().replace('Z', '+00:00'))
                    end = start + datetime.timedelta(seconds=seconds)
                    if start <= now < end:
                        active.append((end, match.group(1)))
        except OSError:
            continue
    return max(active, default=None)


def account_status(data, instance, threshold):
    """Read T3 HTTP quota schema; all selected accounts need both unscoped windows."""
    if not isinstance(data, dict) or data.get('version') != 1 or not isinstance(data.get('accounts'), list):
        return None
    accounts = [a for a in data['accounts'] if isinstance(a, dict) and a.get('providerInstanceId') == instance]
    if not accounts:
        return None
    rows = []
    for account in accounts:
        windows = account.get('windows')
        if not isinstance(windows, list): return None
        selected = {}
        for w in windows:
            if not isinstance(w, dict) or w.get('kind') not in ('session', 'weekly'): continue
            kind = w['kind']
            if kind in selected: return None
            used = w.get('usedPercent')
            if isinstance(used, bool) or not isinstance(used, (int, float)) or not 0 <= used <= 100: return None
            selected[kind] = (100 - used, w.get('resetsAt'))
        if set(selected) != {'session', 'weekly'}: return None
        label = account.get('label') or account.get('id')
        if not isinstance(label, str) or not label: return None
        rows.append((label, selected))
    best = max(min(w['session'][0], w['weekly'][0]) for _, w in rows)
    return rows, (20 if best <= 0 else 10 if best <= threshold else 0)


def read_accounts(cfg):
    url = cfg.get('claude_quota_url')
    if not url: return None
    parsed = urllib.parse.urlsplit(url)
    if parsed.username or parsed.password or parsed.fragment or not (
        parsed.scheme == 'https' or (parsed.scheme == 'http' and parsed.hostname in ('127.0.0.1', 'localhost', '::1'))):
        return None
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs): return None
    try:
        opener = urllib.request.build_opener(NoRedirect())
        with opener.open(urllib.request.Request(url, headers={'Accept':'application/json'}), timeout=3) as response:
            body = response.read(1048577)
        if len(body) > 1048576: return None
        return account_status(json.loads(body), cfg['models']['verifier']['instance'], cfg['claude_quota_low_percent'])
    except (OSError, ValueError, TypeError):
        return None

def read_cpa(cfg):
    url, path = cfg.get('cpa_management_url'), cfg.get('cpa_management_key_file')
    if not url and not path: return None
    try:
        parsed = urllib.parse.urlsplit(url or '')
        if parsed.username or parsed.password or parsed.query or parsed.fragment or not (
            parsed.scheme == 'https' or (parsed.scheme == 'http' and parsed.hostname in ('127.0.0.1', 'localhost', '::1'))):
            raise ValueError('invalid URL')
        with open(path, encoding='utf-8') as f: key = f.read(8193).strip()
        if not key or len(key) > 8192 or '\n' in key or '\r' in key: raise ValueError('invalid key')
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs): return None
        opener = urllib.request.build_opener(NoRedirect())
        def request(endpoint, payload=None):
            body = json.dumps(payload).encode() if payload is not None else None
            req = urllib.request.Request(url.rstrip('/') + '/v0/management/' + endpoint, data=body,
                headers={'Authorization':'Bearer ' + key, 'Accept':'application/json', 'Content-Type':'application/json'})
            with opener.open(req, timeout=8) as response: data = response.read(1048577)
            if len(data) > 1048576: raise ValueError('response too large')
            return json.loads(data)
        listing = request('auth-files')
        accounts = [a for a in listing['files'] if isinstance(a, dict) and
                    str(a.get('type', a.get('provider', ''))).lower() in ('claude','anthropic') and not a.get('disabled')]
        if not accounts: raise ValueError('no accounts')
        converted = []
        instance = cfg['models']['verifier']['instance']
        for account in accounts:
            auth_index = account.get('auth_index')
            if not isinstance(auth_index, (str, int)) or isinstance(auth_index, bool) or not str(auth_index): raise ValueError('missing auth index')
            response = request('api-call', {'auth_index':auth_index, 'method':'GET',
                'url':'https://api.anthropic.com/api/oauth/usage',
                'header':{'Authorization':'Bearer $TOKEN$', 'anthropic-beta':'oauth-2025-04-20'}})
            if response.get('status_code') != 200: raise ValueError('upstream rejected')
            usage = json.loads(response['body'])
            label = account.get('email') or account.get('label') or ''
            label = re.sub(r'[^A-Za-z0-9]', '', str(label))[:2].upper() or '??'
            converted.append({'label':label, 'providerInstanceId':instance, 'windows':[
                {'kind':kind, 'usedPercent':usage[name]['utilization'], 'resetsAt':usage[name].get('resets_at')}
                for name,kind in (('five_hour','session'),('seven_day','weekly'))]})
        result = account_status({'version':1,'accounts':converted}, instance, cfg['claude_quota_low_percent'])
        if not result: raise ValueError('incomplete usage')
        return result
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        print('warning: CPA quota unavailable; trying other sources', file=__import__('sys').stderr)
        return None

def report(cfg):
    accounts = read_cpa(cfg) or read_accounts(cfg)
    if accounts:
        rows, status = accounts
        for label, windows in rows:
            print('%s: session %g%% remaining (reset %s); weekly %g%% remaining (reset %s)' % (
                label, windows['session'][0], windows['session'][1] or 'unknown',
                windows['weekly'][0], windows['weekly'][1] or 'unknown'))
        print({0:'ok', 10:'low', 20:'exhausted'}[status])
        return status
    paths = glob.glob(os.path.join(cfg['real_home'], '.t3', 'userdata', 'logs', 'provider', '*'))
    evidence = cooldown(paths)
    if evidence:
        end, model = evidence
        print('exhausted: %s cooldown until %s (provider log; per-account quota unknown)' % (model, end.isoformat()))
        return 20
    print('unknown: per-account Claude quota unavailable; no active cooldown evidence')
    print('warning: quota status is unknown', file=__import__('sys').stderr)
    return 0
