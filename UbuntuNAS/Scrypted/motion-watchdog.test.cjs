const { test } = require('node:test');
const assert = require('node:assert/strict');
const { hungSessions, decide } = require('./motion-watchdog.cjs');
const now = 100000000;
const sample = { pid: 42, online: true, failed: [] };
test('only Outside first-result hangs count, deduplicated by session', () => {
    assert.deepEqual(hungSessions([
        '[Other] Video Analysis motion detection session aaa started.',
        '[Other] VideoAnalysis is hung and will terminate: waiting first result',
        '[Outside 1] Video Analysis motion detection session bbb started.',
        '[Outside 1] VideoAnalysis is hung and will terminate: getVideoStream',
        '[Outside 1] VideoAnalysis is hung and will terminate: waiting first result',
        '[Outside 1] VideoAnalysis is hung and will terminate: waiting first result',
    ].join('\n')), ['bbb']);
});
test('old history at startup never recovers', () => {
    const result = decide({}, { ...sample, failed: ['a', 'b'] }, now);
    assert.equal(result.recover, false);
    assert.deepEqual(result.state.failures, []);
});
test('quiet scenes and a single failure do not recover', () => {
    const previous = { pid: 42, seen: [] };
    assert.equal(decide(previous, sample, now).recover, false);
    assert.equal(decide(previous, { ...sample, failed: ['a'] }, now).recover, false);
});
test('two distinct fresh hung sessions recover', () => {
    const first = decide({ pid: 42, seen: [] }, { ...sample, failed: ['a'] }, now);
    const second = decide(first.state, { ...sample, failed: ['a', 'b'] }, now + 60000);
    assert.equal(second.recover, true);
    assert.equal(decide(first.state, { ...sample, failed: ['a'] }, now + 60000).recover, false);
});
test('process changes, offline camera, cooldown, and restart budget suppress recovery', () => {
    const previous = { pid: 42, seen: [], failures: [{ id: 'x', time: now - 1000 }] };
    const failed = { ...sample, failed: ['a'] };
    assert.equal(decide(previous, { ...failed, pid: 43 }, now).recover, false);
    assert.equal(decide(previous, { ...failed, online: false }, now).recover, false);
    assert.equal(decide({ ...previous, lastRecovery: now - 5000 }, failed, now).recover, false);
    const limited = decide({ ...previous, recoveries: [now - 4e6, now - 3e6, now - 2e6] }, failed, now);
    assert.equal(limited.recover, false);
    assert.equal(limited.limited, true);
});
test('expired failures do not recover', () => {
    assert.equal(decide({ pid: 42, failures: [{ id: 'old', time: now - 700000 }] },
        { ...sample, failed: ['a'] }, now).recover, false);
});
