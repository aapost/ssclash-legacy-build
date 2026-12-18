// SSClash Legacy Custom v0.1 — local rule-provider refresh.
// SPDX-License-Identifier: GPL-2.0-only
// Only the Mihomo loopback API is contacted; never update HTTP providers.

function legacyReadScalar(yaml, key) {
    const lines = yaml.split(/\r?\n/);
    const matches = lines.filter(line => line.startsWith(key + ':'));
    if (!matches.length) return '';
    if (matches.length !== 1) throw new Error('Duplicate controller setting');
    let value = matches[0].slice(key.length + 1).trim();
    if (!value || value.startsWith('#')) return '';
    if (value.startsWith('"')) {
        const m = value.match(/^("(?:[^"\\]|\\.)*")(?:\s+#.*)?\s*$/);
        if (!m) throw new Error('Unsupported quoted controller setting');
        return JSON.parse(m[1]);
    }
    if (value.startsWith("'")) {
        const m = value.match(/^('(?:[^']|'')*')(?:\s+#.*)?\s*$/);
        if (!m) throw new Error('Unsupported quoted controller setting');
        return m[1].slice(1, -1).replace(/''/g, "'");
    }
    value = value.replace(/\s+#.*$/, '').trim();
    if (/^[&*!>|\[{]/.test(value) || /^null$/i.test(value) || value === '~')
        throw new Error('Unsupported controller setting');
    return value;
}

function legacyController(yaml) {
    const plain = legacyReadScalar(yaml, 'external-controller');
    const tls = legacyReadScalar(yaml, 'external-controller-tls');
    // Prefer configured HTTP on loopback; TLS-only is supported on loopback
    // with the same self-signed-certificate policy as upstream config reload.
    const address = plain || tls;
    const useTls = !plain && !!tls;
    const m = address.match(/^(127\.0\.0\.1|0\.0\.0\.0|localhost|\[::\]|\[::1\]|):(\d{1,5})$/);
    if (!m || Number(m[2]) < 1 || Number(m[2]) > 65535)
        throw new Error('Mihomo controller is not configured for a supported loopback address');
    const host = m[1].startsWith('[') ? '[::1]' : '127.0.0.1';
    const secret = legacyReadScalar(yaml, 'secret');
    if (typeof secret !== 'string' || /[\r\n\x00]/.test(secret))
        throw new Error('Unsupported controller secret');
    return { url: (useTls ? 'https' : 'http') + '://' + host + ':' + Number(m[2]), secret, useTls };
}

async function legacyApi(controller, method, path) {
    const args = ['-q', '--noproxy', '*', '-sS', '--fail', '--connect-timeout', '2',
        '--max-time', '5', '-X', method];
    if (controller.useTls) args.push('--insecure');
    if (controller.secret) args.push('-H', 'Authorization: Bearer ' + controller.secret);
    if (method === 'PUT') args.push('-o', '/dev/null', '-w', '%{http_code}');
    args.push(controller.url + path);
    // Same LuCI RPC curl operation as upstream config.js; no shell interpolation.
    const response = await fs.exec('curl', args);
    if (!response || response.code !== 0) throw new Error('Mihomo API request failed');
    if (method === 'PUT' && !['200', '204'].includes((response.stdout || '').trim()))
        throw new Error('Mihomo API did not confirm the update');
    return response.stdout || '';
}

async function legacyRefreshLocalProviders() {
    const config = await fs.read('/opt/clash/config.yaml');
    const controller = legacyController(config);
    const result = JSON.parse(await legacyApi(controller, 'GET', '/providers/rules'));
    if (!result || !result.providers || typeof result.providers !== 'object' || Array.isArray(result.providers))
        throw new Error('Invalid Mihomo rule-provider response');

    // The public API does not reliably expose the corresponding local path.
    // Refresh every File provider, not HTTP or inline/Compatible providers.
    const names = Object.keys(result.providers).filter(name => {
        const provider = result.providers[name];
        return provider && provider.vehicleType === 'File';
    });
    let cursor = 0, ok = 0, failed = 0, skipped = 0;
    // Prevent an excessive UI wait, without silently reporting skipped providers as applied.
    const deadline = Date.now() + 20000;
    async function worker() {
        while (cursor < names.length) {
            if (Date.now() >= deadline) return;
            const name = names[cursor++];
            if (!name || name === '.' || name === '..') { failed++; continue; }
            try {
                await legacyApi(controller, 'PUT', '/providers/rules/' + encodeURIComponent(name));
                ok++;
            } catch (_) { failed++; }
        }
    }
    await Promise.all(Array.from({length: Math.min(3, names.length)}, () => worker()));
    skipped = names.length - cursor;
    return { total: names.length, ok, failed, skipped };
}
