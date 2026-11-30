"""Discover local provider metadata and update model selections without exposing settings."""
import json, os, re, shutil, tempfile


def discover(path):
    with open(path, encoding='utf-8') as f:
        settings = json.load(f)
    raw = settings.get('providerInstances', settings.get('providers', {})) or {}
    if isinstance(raw, list):
        raw = {x.get('id', x.get('instanceId')): x for x in raw if isinstance(x, dict)}
    if not isinstance(raw, dict):
        raise ValueError('provider instances must be an object or list')
    result = {}
    for name, item in raw.items():
        if not isinstance(name, str) or not isinstance(item, dict): continue
        config = item.get('config') or {}
        if not isinstance(config, dict): config = {}
        # Inspect only endpoint and executable settings, never credentials or arbitrary environment values.
        signals = [config.get(k, '') for k in ('binaryPath', 'baseUrl', 'baseURL', 'base_url')]
        cpa = any(isinstance(s, str) and re.search(r'(?i)(cliproxyapi|(?:^|[/_.-])cpa(?:[/_.-]|$))', s) for s in signals)
        result[name] = {'driver': item.get('driver', item.get('driverKind', 'unknown')),
                        'enabled': item.get('enabled') is not False, 'cpa': cpa}
    for name in ('codex', 'claudeAgent'):
        result.setdefault(name, {'driver': name, 'enabled': True, 'cpa': False})
    return result


def warnings(cfg, providers):
    rows = dict(cfg['models']); rows['verifier_fallback'] = cfg['verifier_fallback']; rows['lead_fallback'] = cfg.get('lead_fallback', cfg['models']['gpt_lanes'][0])
    result = []
    for role, values in rows.items():
        for row in values if isinstance(values, list) else [values]:
            name = row['instance']; provider = providers.get(name)
            if provider is None: result.append('WARNING: %s: unknown instance %s' % (role, name))
            elif not provider['enabled']: result.append('WARNING: %s: disabled instance %s' % (role, name))
            elif not provider['cpa']:
                alternatives = sorted(n for n, p in providers.items() if p['enabled'] and p['cpa'] and p['driver'] == provider['driver'])
                if alternatives: result.append('WARNING: %s: non-CPA instance %s; CPA available: %s' % (role, name, ', '.join(alternatives)))
    return list(dict.fromkeys(result))


def recommend(providers, driver):
    candidates = [(name, p) for name, p in providers.items() if p['driver'] == driver and p['enabled']]
    candidates.sort(key=lambda pair: (not pair[1]['cpa'], pair[0] != driver, pair[0]))
    return candidates[0][0] if candidates else None


def write_config(path, config):
    directory = os.path.dirname(os.path.abspath(path))
    mode = os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o600
    fd, temp = tempfile.mkstemp(prefix='.t3lead-config-', dir=directory)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2, ensure_ascii=False); f.write('\n'); f.flush(); os.fsync(f.fileno())
        if os.path.exists(path):
            # Keep every previous revision, even when several selections happen in quick succession.
            backup_fd, backup = tempfile.mkstemp(prefix=os.path.basename(path) + '.bak-t3lead-', dir=directory)
            os.close(backup_fd)
            try: shutil.copy2(path, backup)
            except Exception:
                os.unlink(backup); raise
        os.replace(temp, path)
    finally:
        if os.path.exists(temp): os.unlink(temp)
