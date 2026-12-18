const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const helper = fs.readFileSync(path.join(__dirname, '../patches/local-provider-refresh.js'), 'utf8');
const notify = fs.readFileSync(path.join(__dirname, '../patches/save-notification.js'), 'utf8');

function sandbox(yaml, providers, failed = []) {
    const requests = [], notices = [], writes = [];
    const context = vm.createContext({
        fs: {
            read: async file => { assert.equal(file, '/opt/clash/config.yaml'); return yaml; },
            write: async (...args) => writes.push(args),
            exec: async (cmd, args) => {
                assert.equal(cmd, 'curl');
                const url = args.at(-1);
                requests.push({url, args: Array.from(args)});
                if (args.includes('GET')) return {code: 0, stdout: JSON.stringify({providers})};
                return failed.some(x => url.endsWith('/' + encodeURIComponent(x)))
                    ? {code: 22, stdout: '500'} : {code: 0, stdout: '204'};
            }
        },
        ui: {addNotification: (_, text, level) => notices.push({text, level})},
        E: (_, text) => text,
        _: x => ({format: (...args) => x.replace(/%s/g, () => String(args.shift())), toString: () => x}),
        Date, JSON
    });
    vm.runInContext(helper, context);
    vm.runInContext("async function mockSave(filename) { await fs.write('/opt/clash/lst/'+filename,'test');\n" + notify + "\n}", context);
    return {context, requests, notices, writes,
        run: () => vm.runInContext('legacyRefreshLocalProviders()', context),
        save: () => vm.runInContext('mockSave("custom.txt")', context)};
}

test('refresh only local File rule providers; preserve auth and encode names', async () => {
    const t = sandbox("external-controller: '0.0.0.0:9090'\nsecret: 'abc # token'\n", {
        'Мои правила / A?': {vehicleType:'File'},
        local: {vehicleType:'File'},
        remote: {vehicleType:'HTTP'},
        inline: {vehicleType:'Compatible'}
    });
    const r = await t.run();
    assert.equal(r.ok, 2);
    assert.equal(r.failed, 0);
    assert.equal(t.requests.length, 3);
    assert.ok(t.requests.every(req => req.url.startsWith('http://127.0.0.1:9090/')));
    assert.ok(t.requests.every(req => req.args.includes('Authorization: Bearer abc # token')));
    assert.ok(t.requests.every(req => req.args.includes('--noproxy')));
    assert.ok(t.requests.some(req => req.url.endsWith(encodeURIComponent('Мои правила / A?'))));
    assert.ok(!t.requests.some(req => /\/remote$|\/inline$/.test(req.url)));
});

test('save remains successful when one provider update fails', async () => {
    const t = sandbox('external-controller: 127.0.0.1:9090\n', {
        a: {vehicleType:'File'}, b: {vehicleType:'File'}
    }, ['a']);
    await t.save();
    assert.equal(t.writes.length, 1);
    assert.equal(t.notices[0].level, 'success');
    assert.equal(t.notices[1].level, 'warning');
    assert.match(t.notices[1].text, /1 updated, 1 failed/);
});

test('no File providers: report zero, never update HTTP', async () => {
    const t = sandbox('external-controller: :9090\n', {remote: {vehicleType:'HTTP'}});
    const r = await t.run();
    assert.equal(r.total,0);
    assert.equal(t.requests.length,1);
    await t.save();
    assert.equal(t.notices.at(-1).level,'warning');
});

test('no controller or remote-only bind: do not contact remote, file remains saved', async () => {
    for (const yaml of ['dns:\n  ipv6: false\n', 'external-controller: 192.168.1.1:9090\n',
        'external-controller: 127.0.0.1:99999\n']) {
        const t = sandbox(yaml,{});
        await t.save();
        assert.equal(t.writes.length,1);
        assert.equal(t.requests.length,0);
        assert.equal(t.notices.at(-1).level,'warning');
    }
});

test('TLS loopback and IPv6 literal controller, quoted secret', async () => {
    const t = sandbox('external-controller-tls: "[::]:9443"\nsecret: "a#b" # comment\n', {local: {vehicleType:'File'}});
    const r = await t.run();
    assert.equal(r.ok,1);
    assert.ok(t.requests.every(req => req.url.startsWith('https://[::1]:9443/')));
    assert.ok(t.requests.every(req => req.args.includes('--insecure')));
    assert.ok(t.requests.every(req => req.args.includes('Authorization: Bearer a#b')));
});
