"""Conservative Claude quota evidence from T3 provider logs."""
import datetime, glob, json, os, re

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


def report(cfg):
    paths = glob.glob(os.path.join(cfg['real_home'], '.t3', 'userdata', 'logs', 'provider', '*'))
    evidence = cooldown(paths)
    if evidence:
        end, model = evidence
        print('exhausted: %s cooldown until %s (provider log; per-account quota unknown)' % (model, end.isoformat()))
        return 20
    print('unknown: per-account Claude quota unavailable; no active cooldown evidence')
    print('warning: quota status is unknown', file=__import__('sys').stderr)
    return 0
