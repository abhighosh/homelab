// Run inside the existing Scrypted container; no additional npm packages.
'use strict';
const fs = require('node:fs/promises');
const net = require('node:net');
const path = require('node:path');
const PLUGIN = '@scrypted/objectdetector';
const CAMERA = '33'; // Outside / Nest; stable Scrypted device ID.
const DIRECTORY = '/server/volume/motion-watchdog';
const WINDOW = 10 * 60 * 1000;
const COOLDOWN = 15 * 60 * 1000;
const LIMIT_WINDOW = 6 * 60 * 60 * 1000;

function hungSessions(log) {
    let session;
    const failed = new Set();
    for (const line of log.split('\n')) {
        const started = line.match(/^\[Outside 1\] Video Analysis motion detection session (\w+) started\./);
        if (started) session = started[1];
        if (session && /^\[Outside 1\] VideoAnalysis is hung and will terminate: waiting first result\s*$/.test(line))
            failed.add(session);
    }
    return [...failed];
}

function decide(previous, sample, now) {
    const sameProcess = previous.pid === sample.pid;
    const seen = sameProcess ? previous.seen || [] : [];
    const recent = (sameProcess ? previous.failures || [] : [])
        .filter(f => now - f.time < WINDOW);
    // First observation of a process establishes a baseline: old console history
    // must never trigger recovery. Only subsequently observed failures count.
    if (sameProcess) {
        for (const id of sample.failed)
            if (!seen.includes(id)) recent.push({ id, time: now });
    }
    const recoveries = (previous.recoveries || []).filter(t => now - t < LIMIT_WINDOW);
    const state = {
        ...previous, pid: sample.pid, seen: sample.failed, failures: recent,
        recoveries, checked: now, online: sample.online,
    };
    const repeatFailure = recent.length >= 2 && sample.online;
    const cooldown = now - (previous.lastRecovery || 0) < COOLDOWN;
    const limited = recoveries.length >= 3;
    return { state, recover: repeatFailure && !cooldown && !limited,
        limited: repeatFailure && limited };
}

async function enroll() {
    const { Level } = require('/server/node_modules/level');
    const temp = await fs.mkdtemp('/tmp/scrypted-motion-enroll-');
    await fs.chmod(temp, 0o700);
    let db;
    try {
        await fs.cp('/server/volume/scrypted.db', path.join(temp, 'db'), { recursive: true });
        db = new Level(path.join(temp, 'db'));
        await db.open();
        let token;
        for await (const [key, value] of db.iterator()) {
            if (!key.startsWith('ScryptedUser/')) continue;
            const user = JSON.parse(value);
            if (!user.aclId && user.token) token = user.token;
        }
        if (!token) throw Error('No existing administrator API token found');
        await fs.mkdir(DIRECTORY, { recursive: true, mode: 0o700 });
        await fs.chmod(DIRECTORY, 0o700);
        await fs.writeFile(path.join(DIRECTORY, 'token'), token, { mode: 0o600 });
        await fs.chmod(path.join(DIRECTORY, 'token'), 0o600);
        console.log('Enrolled with existing local Scrypted credentials; no new account created.');
    } finally {
        if (db) await db.close();
        await fs.rm(temp, { recursive: true });
    }
}

async function connect(token) {
    const WebSocket = require('/server/node_modules/ws');
    const { RpcPeer } = require('/server/node_modules/@scrypted/server/dist/rpc');
    const { createRpcSerializer } = require('/server/node_modules/@scrypted/server/dist/rpc-serializer');
    const { attachPluginRemote } = require('/server/node_modules/@scrypted/server/dist/plugin/plugin-remote');
    const socket = new WebSocket('wss://127.0.0.1:10443/endpoint/@scrypted/core/engine.io/api?EIO=4&transport=websocket', {
        // Local loopback server uses its self-signed certificate. Authentication
        // remains required; the API token is never sent outside this container.
        rejectUnauthorized: false, headers: { Authorization: `Bearer ${token}` },
    });
    const serializer = createRpcSerializer({
        sendMessageBuffer: b => socket.send(b),
        sendMessageFinish: m => socket.send('4' + JSON.stringify(m)),
    });
    const peer = new RpcPeer('motion-watchdog', 'scrypted', (m, reject, context) => {
        try { serializer.sendMessage(m, reject, context); } catch (e) { reject?.(e); }
    });
    serializer.setupRpcPeer(peer);
    const attached = attachPluginRemote(peer);
    socket.on('message', (data, binary) => {
        try {
            if (binary) return serializer.onMessageBuffer(data);
            const packet = data.toString();
            if (packet === '2') socket.send('3');
            else if (packet.startsWith('4')) serializer.onMessageFinish(JSON.parse(packet.slice(1)));
        } catch { socket.close(); }
    });
    socket.on('error', () => {});
    return { sdk: await attached, socket };
}

async function readConsole(plugins) {
    const [port, address] = await plugins.getRemoteServicePort(PLUGIN, 'console');
    return new Promise((resolve, reject) => {
        let log = '';
        const socket = net.connect(port, address || '127.0.0.1', () => socket.write('undefined\n'));
        const timer = setTimeout(() => socket.destroy(), 1500);
        socket.on('data', data => { log = (log + data).slice(-300000); });
        socket.on('error', reject);
        socket.on('close', () => { clearTimeout(timer); resolve(log); });
    });
}

async function main() {
    if (process.argv.includes('--enroll')) return enroll();
    if (process.argv.includes('--status')) {
        console.log(await fs.readFile(path.join(DIRECTORY, 'state.json'), 'utf8'));
        return;
    }
    const token = (await fs.readFile(path.join(DIRECTORY, 'token'), 'utf8')).trim();
    const { sdk, socket } = await connect(token);
    try {
        const plugins = await sdk.systemManager.getComponent('plugins');
        const info = await plugins.getPluginInfo(PLUGIN);
        const camera = sdk.systemManager.getDeviceById(CAMERA);
        if (camera?.name !== 'Outside 1' || !camera?.mixins?.includes('34'))
            throw Error('Outside device/mixin changed; review watchdog configuration');
        const sample = { pid: info.pid, online: camera.online === true,
            failed: hungSessions(await readConsole(plugins)) };
        let previous = {};
        try { previous = JSON.parse(await fs.readFile(path.join(DIRECTORY, 'state.json'), 'utf8')); }
        catch (e) { if (e.code !== 'ENOENT') throw e; }
        const now = Date.now();
        const result = decide(previous, sample, now);
        if (result.recover) {
            // Save intent before the RPC call to rate-limit even if it times out.
            result.state.lastRecovery = now;
            result.state.recoveries.push(now);
            result.state.failures = [];
            await fs.writeFile(path.join(DIRECTORY, 'state.json'), JSON.stringify(result.state), { mode: 0o600 });
            await plugins.reload(PLUGIN);
            console.log('Recovered Outside motion: reloaded Video Analysis after repeated first-result hangs.');
        } else if (result.limited) {
            console.error('Outside motion recovery limit reached: manual investigation needed (3 recoveries/6h).');
        }
        await fs.writeFile(path.join(DIRECTORY, 'state.json'), JSON.stringify(result.state), { mode: 0o600 });
    } finally { socket.close(); }
}

module.exports = { hungSessions, decide };
if (require.main === module) {
    const deadline = setTimeout(() => { console.error('Motion watchdog timed out; no blanket restart attempted.'); process.exit(1); }, 25000);
    main().catch(() => { console.error('Motion watchdog check failed; inspect Scrypted/API credentials.'); process.exitCode = 1; })
        .finally(() => { clearTimeout(deadline); process.exit(process.exitCode || 0); });
}
