// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
// node --test dashboard/tests/serve.test.mjs  (the local server's mapping and routes, with temp folders and a fake review.py runner)
import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdirSync, mkdtempSync, writeFileSync, symlinkSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createLocalHost, safeKey, loadSuggestions, isLoopbackAddress, loadFacts, sameAuthority, loadPeople } from '../example-host/serve.mjs'

let dir, cards, out, server, base
const calls = []
let nextResult = { code: 0, stdout: 'ok', stderr: '' }
const j = (p, v) => { mkdirSync(join(p, '..'), { recursive: true }); writeFileSync(p, JSON.stringify(v)) }

before(async () => {
  dir = mkdtempSync(join(tmpdir(), 'people-serve-'))
  cards = join(dir, 'cards'); out = join(dir, 'out')
  j(join(cards, 'person-alma.json'), { title: 'Alma (person card)', kind: 'human', aka: ['Al'], fields: { work: 'baker', aka: ['Mimi'] },
    memories: [{ person: 'Alma', summary: 'Bakes bread.' }] })
  j(join(cards, 'person-rex.json'), { title: 'Rex (person card)', kind: 'pet', notes: 'A dog.', place: 'Porto', memories: [] })
  j(join(cards, 'person-ghost.json'), { memories: [] })                       // no name: skipped
  writeFileSync(join(cards, 'notes.txt'), 'not a card')
  symlinkSync(join(cards, 'person-alma.json'), join(cards, 'person-linked.json'))
  j(join(out, 'fields', 'alma.json'), { place: 'Lisbon', aka: ['Mimi', 'Alma B'], work: 'chef' })
  j(join(out, 'facts', 'alma.json'), [{ fact: 'Keeps bees.', quote: 'I keep bees', source: 'chat 1', said_on: '2026-10-01' }, { fact: 'Has a cat.', quote: 'my cat', said_on: '2026-10-02' }])
  j(join(out, 'suggestions.json'), [
    { n: 3, status: 'accepted', person_id: 'alma', name: 'Alma', field: 'work', value: 'x' },
    { n: 4, status: 'pending', person_id: 'alma', name: 'Alma', field: 'birthday', value: '1990-04-01', quote: 'born on the first of April' },
    { n: 7, status: 'pending', person_id: 'rex', name: 'Rex', field: 'work', value: 'guard dog' },
  ])
  const run = async (args) => { calls.push(args); return nextResult }
  server = createLocalHost({ cards, out, engine: '/engine/review.py', root: dir, run })
  await new Promise((r) => server.listen(0, '127.0.0.1', r))
  base = 'http://127.0.0.1:' + server.address().port
})
after(() => { server.close(); rmSync(dir, { recursive: true, force: true }) })

const api = (path, init) => fetch(base + path, init)
const patch = (path, body) => api(path, { method: 'PATCH', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })

test('people: card key is the id, accepted fields win, aka merged, symlinks and nameless cards skipped', async () => {
  const people = await loadPeople(cards, out)
  assert.deepEqual(people.map((p) => p.id), ['alma', 'rex'])
  const alma = people[0]
  assert.equal(alma.name, 'Alma')
  assert.deepEqual(alma.aka, ['Al', 'Mimi', 'Alma B'])
  assert.equal(alma.work, 'chef')
  assert.equal(alma.place, 'Lisbon')
  assert.equal(alma.notes, 'Bakes bread.')
  assert.deepEqual(alma.links, [])
  const rex = people[1]
  assert.equal(rex.name, 'Rex'); assert.equal(rex.kind, 'pet'); assert.equal(rex.notes, 'A dog.'); assert.equal(rex.place, 'Porto')
})

test('people: GET /api/people', async () => {
  const body = await (await api('/api/people')).json()
  assert.equal(body.people.length, 2)
})

test('suggestions: pending only, id is the number review.py uses, person name set', async () => {
  const s = await loadSuggestions(out)
  assert.deepEqual(s.map((x) => [x.id, x.person_name]), [[4, 'Alma'], [7, 'Rex']])
  const body = await (await api('/api/suggestions')).json()
  assert.equal(body.suggestions.length, 2)
})

test('suggestions: accept and dismiss call review.py with that number', async () => {
  calls.length = 0
  assert.equal((await api('/api/suggestions/7/accept', { method: 'POST' })).status, 200)
  assert.equal((await api('/api/suggestions/4/dismiss', { method: 'POST' })).status, 200)
  assert.deepEqual(calls, [
    ['/engine/review.py', '--out', out, '--cards', cards, 'accept', '7'],
    ['/engine/review.py', '--out', out, '--cards', cards, 'dismiss', '4'],
  ])
})

test('suggestions: a failing review.py shows its message; busy is 409', async () => {
  nextResult = { code: 1, stdout: '', stderr: 'review: suggestion 9 is already accepted\n' }
  let r = await api('/api/suggestions/9/accept', { method: 'POST' })
  assert.equal(r.status, 400); assert.equal((await r.json()).error, 'suggestion 9 is already accepted')
  nextResult = { code: 1, stdout: '', stderr: 'review: the nightly run is busy; try again\n' }
  r = await api('/api/suggestions/9/accept', { method: 'POST' })
  assert.equal(r.status, 409)
  nextResult = { code: 0, stdout: 'ok', stderr: '' }
})

test('facts: ids are KEY:N counting from 1', async () => {
  const facts = await loadFacts(out, 'alma')
  assert.deepEqual(facts.map((f) => f.id), ['alma:1', 'alma:2'])
  const body = await (await api('/api/facts?person=alma')).json()
  assert.equal(body.facts[1].fact, 'Has a cat.')
  assert.deepEqual((await (await api('/api/facts?person=nobody')).json()).facts, [])
  assert.equal((await api('/api/facts?person=..%2Fx')).status, 400)
})

test('facts: edit and remove go through review.py (dash-guarded)', async () => {
  calls.length = 0
  assert.equal((await patch('/api/facts/alma/2', { fact: '-Has two cats.' })).status, 200)
  assert.equal((await patch('/api/facts/alma/1', { remove: true })).status, 200)
  assert.deepEqual(calls, [
    ['/engine/review.py', '--out', out, '--cards', cards, 'edit-fact', '--', 'alma', '2', '-Has two cats.'],
    ['/engine/review.py', '--out', out, '--cards', cards, 'remove-fact', '--', 'alma', '1'],
  ])
})

test('facts: bad input never reaches review.py', async () => {
  calls.length = 0
  assert.equal((await patch('/api/facts/alma/1', {})).status, 400)
  assert.equal((await patch('/api/facts/alma/1', { fact: '   ' })).status, 400)
  assert.equal((await patch('/api/facts/-x/1', { fact: 'a' })).status, 400)
  assert.ok((await patch('/api/facts/%2e%2e/1', { fact: 'a' })).status >= 400)   // the URL parser folds it away (404)
  assert.equal((await api('/api/facts/alma/1', { method: 'PATCH', headers: { 'content-type': 'text/plain' }, body: '{"remove":true}' })).status, 415)
  assert.equal(calls.length, 0)
})

test('only this computer: a foreign Host or Origin is refused', async () => {
  const { request } = await import('node:http')
  const status = await new Promise((resolve) => {
    const req = request({ host: '127.0.0.1', port: server.address().port, path: '/api/people', headers: { host: 'example.com' } }, (res) => { res.resume(); resolve(res.statusCode) })
    req.end()
  })
  assert.equal(status, 421)
  const r = await api('/api/suggestions/4/accept', { method: 'POST', headers: { origin: 'http://example.com' } })
  assert.equal(r.status, 403)
  // another app on a different localhost port may not write either
  const other = await api('/api/suggestions/4/accept', { method: 'POST', headers: { origin: 'http://localhost:3000' } })
  assert.equal(other.status, 403)
  assert.ok(sameAuthority('http://127.0.0.1:8788', '127.0.0.1:8788'))
  assert.ok(!sameAuthority('http://127.0.0.1:3000', '127.0.0.1:8788'))
})

test('safeKey', () => {
  assert.ok(safeKey('alma')); assert.ok(!safeKey('')); assert.ok(!safeKey('../a')); assert.ok(!safeKey('.a')); assert.ok(!safeKey('-a')); assert.ok(!safeKey('a/b'))
})

test('facts: each fact carries a fingerprint and a change passes it to review.py as --expect', async () => {
  const facts = await loadFacts(out, 'alma')
  assert.match(facts[1].rev, /^[0-9a-f]{12}$/)
  assert.notEqual(facts[0].rev, facts[1].rev)
  calls.length = 0
  assert.equal((await patch('/api/facts/alma/2', { remove: true, rev: facts[1].rev })).status, 200)
  assert.equal((await patch('/api/facts/alma/2', { fact: 'x', rev: facts[1].rev })).status, 200)
  assert.deepEqual(calls, [
    ['/engine/review.py', '--out', out, '--cards', cards, '--expect', facts[1].rev, 'remove-fact', '--', 'alma', '2'],
    ['/engine/review.py', '--out', out, '--cards', cards, '--expect', facts[1].rev, 'edit-fact', '--', 'alma', '2', 'x'],
  ])
  calls.length = 0
  assert.equal((await patch('/api/facts/alma/2', { remove: true, rev: '--out' })).status, 400)
  assert.equal(calls.length, 0)
})

test('held facts: GET merges them as kind fact; POST accept and dismiss call keep-held and drop-held', async () => {
  const held = [{ id: 'abcdef012345', person_id: 'alma', person_name: 'Alma', fact: 'Plays cello.', why: 'check by hand', quote: 'I play cello', message_id: 'm1', at: '2026-11-01T02:00:00Z' }]
  const saved = nextResult
  nextResult = { code: 0, stdout: JSON.stringify(held), stderr: '' }
  try {
    const body = await (await api('/api/suggestions')).json()
    assert.equal(body.suggestions.length, 3)
    assert.deepEqual(body.suggestions[2], { id: 'held-abcdef012345', kind: 'fact', status: 'pending', person_id: 'alma', person_name: 'Alma',
      value: { fact: 'Plays cello.', why: 'check by hand' }, quote: 'I play cello' })
    calls.length = 0
    assert.equal((await api('/api/suggestions/held-abcdef012345/accept', { method: 'POST' })).status, 200)
    assert.equal((await api('/api/suggestions/held-abcdef012345/dismiss', { method: 'POST' })).status, 200)
    assert.deepEqual(calls, [
      ['/engine/review.py', '--out', out, '--cards', cards, 'keep-held', 'abcdef012345'],
      ['/engine/review.py', '--out', out, '--cards', cards, 'drop-held', 'abcdef012345'],
    ])
    assert.equal((await api('/api/suggestions/held-nothex/accept', { method: 'POST' })).status, 404)
  } finally { nextResult = saved }
})

test('private: unflagged facts and cards read as private; one fact and the card switch go through review.py', async () => {
  const facts = await loadFacts(out, 'alma')
  assert.deepEqual(facts.map((f) => f.private), [true, true])
  const alma = (await loadPeople(cards, out))[0]
  assert.equal(alma.all_private, true)
  assert.equal(alma.fact_count, 2)
  assert.equal(alma.private_count, 2)
  assert.equal((await loadPeople(cards, out))[1].fact_count, 0)
  calls.length = 0
  assert.equal((await patch('/api/facts/alma/2', { private: false, rev: facts[1].rev })).status, 200)
  assert.equal((await patch('/api/people/alma/private', { private: false })).status, 200)
  assert.equal((await patch('/api/people/alma/private', { private: true })).status, 200)
  assert.deepEqual(calls, [
    ['/engine/review.py', '--out', out, '--cards', cards, '--expect', facts[1].rev, 'set-fact-private', '--', 'alma', '2', 'off'],
    ['/engine/review.py', '--out', out, '--cards', cards, 'set-card-private', '--', 'alma', 'off'],
    ['/engine/review.py', '--out', out, '--cards', cards, 'set-card-private', '--', 'alma', 'on'],
  ])
  calls.length = 0
  assert.equal((await patch('/api/people/alma/private', { private: 'no' })).status, 400)
  assert.equal((await patch('/api/people/..%2Fx/private', { private: false })).status, 400)
  assert.equal((await patch('/api/facts/alma/2', { private: 'no' })).status, 400)
  assert.equal(calls.length, 0)
})

test('add a fact by hand: POST /api/facts goes through review.py add-fact', async () => {
  calls.length = 0
  const post = (b) => api('/api/facts', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(b) })
  assert.equal((await post({ person: 'alma', fact: 'Plays the cello.' })).status, 200)
  assert.deepEqual(calls, [['/engine/review.py', '--out', out, '--cards', cards, 'add-fact', '--', 'alma', 'Plays the cello.']])
  calls.length = 0
  assert.equal((await post({ person: '../x', fact: 'x' })).status, 400)
  assert.equal((await post({ person: 'alma', fact: '  ' })).status, 400)
  assert.equal((await post({ person: 'alma' })).status, 400)
  assert.equal(calls.length, 0)
})

test('rooms: no engine URL omits rooms-page-url meta tag and returns 503 on rooms routes', async () => {
  writeFileSync(join(dir, 'index.html'), '<html><head><title>You</title></head><body></body></html>')
  const html = await (await api('/you')).text()
  assert.ok(!html.includes('rooms-page-url'))
  assert.equal((await api('/rooms', { redirect: 'manual' })).status, 503)
  assert.equal((await api('/api/rooms')).status, 503)
  const post = (p, b) => api(p, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(b) })
  assert.equal((await post('/api/rooms/private', { id: 'r1', on: true })).status, 503)
  assert.equal((await post('/api/rooms/old-names/clear', {})).status, 503)
})

test('rooms: proxies /api/rooms* against the engine /antechamber/rooms owner routes with Bearer auth', async () => {
  const seen = []
  let oldNames = ['desktop', 'phone']
  let priv = false
  const engineFetch = async (url, init = {}) => {
    const path = new URL(url).pathname
    seen.push({ method: init.method || 'GET', path, auth: init.headers?.authorization, body: init.body })
    if (path === '/antechamber/rooms' && (init.method || 'GET') === 'GET') {
      return {
        ok: true, status: 200,
        json: async () => ({
          rooms: [{
            id: 'r1', name: 'Claude Code · Desk Mac', app: 'Claude Code', kind: 'local',
            computer_id: 'm1', computer_name: 'Desk Mac', private: priv, last_seen: '2026-12-07T17:52:00+07:00',
            agents: [{ id: 'agt-1', name: 'Tamsin', origin: 'owner' }],
          }],
        }),
      }
    }
    if (path === '/antechamber/rooms/old-names' && (init.method || 'GET') === 'GET') {
      return { ok: true, status: 200, json: async () => ({ names: oldNames }) }
    }
    if (path === '/antechamber/rooms/private' && init.method === 'POST') {
      const b = JSON.parse(init.body)
      priv = b.on
      return {
        ok: true, status: 200,
        json: async () => ({
          id: b.id, name: 'Claude Code · Desk Mac', app: 'Claude Code', kind: 'local',
          computer_name: 'Desk Mac', private: priv, last_seen: '2026-12-07T17:52:00+07:00',
        }),
      }
    }
    if (path === '/antechamber/rooms/old-names/clear' && init.method === 'POST') {
      oldNames = []
      return { ok: true, status: 200, json: async () => ({ names: [] }) }
    }
    return { ok: false, status: 404, json: async () => ({ error: 'not found' }) }
  }
  writeFileSync(join(dir, 'index.html'), '<html><head><title>You</title></head><body></body></html>')
  const srv = createLocalHost({
    cards, out, engine: '/engine/review.py', root: dir, run: async () => ({ code: 0, stdout: '{}', stderr: '' }),
    roomsUrl: 'http://127.0.0.1:8765/', roomsCred: 'owner-secret', engineFetch,
  })
  await new Promise((r) => srv.listen(0, '127.0.0.1', r))
  const u = 'http://127.0.0.1:' + srv.address().port
  try {
    const html = await (await fetch(u + '/you')).text()
    assert.ok(html.includes('<meta name="rooms-page-url" content="/rooms">'))
    assert.ok(!html.includes('owner-secret'))
    assert.equal(seen.length, 0)

    const listed = await (await fetch(u + '/api/rooms')).json()
    assert.deepEqual(listed, {
      rooms: [{
        id: 'r1', name: 'Claude Code · Desk Mac', app: 'Claude Code', computer: 'Desk Mac',
        kind: 'local', private: false, last_seen: '2026-12-07T17:52:00+07:00',
        agents: [{ id: 'agt-1', name: 'Tamsin' }],
      }],
      old_names: ['desktop', 'phone'],
    })

    const updated = await (await fetch(u + '/api/rooms/private', {
      method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ id: 'r1', on: true }),
    })).json()
    assert.equal(updated.id, 'r1')
    assert.equal(updated.private, true)
    assert.equal(updated.computer, 'Desk Mac')

    const bad = await fetch(u + '/api/rooms/private', {
      method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ id: '', on: 'yes' }),
    })
    assert.equal(bad.status, 400)

    const cleared = await (await fetch(u + '/api/rooms/old-names/clear', {
      method: 'POST', headers: { 'content-type': 'application/json' }, body: '{}',
    })).json()
    assert.deepEqual(cleared, { names: [] })
    assert.deepEqual((await (await fetch(u + '/api/rooms')).json()).old_names, [])

    assert.ok(seen.every((c) => c.auth === 'Bearer owner-secret'))
    assert.deepEqual(seen.map((c) => `${c.method} ${c.path}`).slice(0, 4), [
      'GET /antechamber/rooms',
      'GET /antechamber/rooms/old-names',
      'POST /antechamber/rooms/private',
      'POST /antechamber/rooms/old-names/clear',
    ])
  } finally { srv.close() }
})

test('rooms: GET /rooms mints a one-time page token and redirects to the fragment URL', async () => {
  const seen = []
  let tokenStatus = 200
  let tokenBody = { token: 'one-time-tok-99' }
  const engineFetch = async (url, init = {}) => {
    const path = new URL(url).pathname
    seen.push({ method: init.method || 'GET', path, auth: init.headers?.authorization, body: init.body })
    if (path === '/antechamber/rooms/page/token' && init.method === 'POST') {
      return { ok: tokenStatus === 200, status: tokenStatus, json: async () => tokenBody }
    }
    if (path === '/antechamber/rooms') {
      return { ok: false, status: 403, json: async () => ({ error: 'owner credential required' }) }
    }
    return { ok: false, status: 404, json: async () => ({ error: 'not found' }) }
  }
  writeFileSync(join(dir, 'index.html'), '<html><head><title>You</title></head><body></body></html>')
  const srv = createLocalHost({
    cards, out, engine: '/engine/review.py', root: dir, run: async () => ({ code: 0, stdout: '{}', stderr: '' }),
    roomsUrl: 'http://127.0.0.1:8765/', roomsCred: 'owner-secret', engineFetch,
  })
  await new Promise((r) => srv.listen(0, '127.0.0.1', r))
  const u = 'http://127.0.0.1:' + srv.address().port
  try {
    const html = await (await fetch(u + '/you')).text()
    assert.ok(html.includes('<meta name="rooms-page-url" content="/rooms">'))
    assert.ok(!html.includes('one-time-tok-99'))
    assert.ok(!html.includes('owner-secret'))
    assert.equal(seen.length, 0)

    for (const h of [{ 'sec-fetch-site': 'cross-site', 'sec-fetch-mode': 'navigate' },
                     { 'sec-fetch-site': 'same-site', 'sec-fetch-mode': 'navigate' },
                     { 'sec-fetch-site': 'same-origin', 'sec-fetch-dest': 'iframe' },
                     { 'sec-fetch-site': 'same-origin', 'sec-fetch-dest': 'image' }]) {
      const refused = await fetch(u + '/rooms', { redirect: 'manual', headers: h })
      assert.equal(refused.status, 403)
      assert.equal(refused.headers.get('location'), null)
    }
    const redir = await fetch(u + '/rooms', { redirect: 'manual' })
    assert.equal(redir.status, 302)
    assert.equal(redir.headers.get('location'), 'http://127.0.0.1:8765/antechamber/rooms/page#t=one-time-tok-99')
    assert.equal(redir.headers.get('cache-control'), 'no-store')
    assert.equal(redir.headers.get('referrer-policy'), 'no-referrer')
    assert.equal(await redir.text(), '')
    assert.deepEqual(seen, [{
      method: 'POST',
      path: '/antechamber/rooms/page/token',
      auth: 'Bearer owner-secret',
      body: '{}',
    }])

    tokenStatus = 403
    tokenBody = { error: 'owner credential required' }
    const deniedRooms = await fetch(u + '/rooms', { redirect: 'manual' })
    assert.equal(deniedRooms.status, 403)
    assert.equal(deniedRooms.headers.get('location'), null)
    assert.match(await deniedRooms.text(), /ANTECHAMBER_OWNER_CREDENTIAL/)

    const deniedApi = await fetch(u + '/api/rooms')
    assert.equal(deniedApi.status, 403)
  } finally { srv.close() }
})

test('rooms: GET /rooms is refused from a non-loopback peer without minting a token', async () => {
  assert.ok(isLoopbackAddress('127.0.0.1'))
  assert.ok(isLoopbackAddress('::1'))
  assert.ok(isLoopbackAddress('::ffff:127.0.0.1'))
  assert.ok(!isLoopbackAddress('192.168.1.50'))
  assert.ok(!isLoopbackAddress('::ffff:10.0.0.2'))
  assert.ok(!isLoopbackAddress('2001:db8::1'))
  assert.ok(!isLoopbackAddress(''))
  assert.ok(!isLoopbackAddress(undefined))

  const seen = []
  const srv = createLocalHost({
    cards, out, engine: '/engine/review.py', root: dir, run: async () => ({ code: 0, stdout: '{}', stderr: '' }),
    roomsUrl: 'http://127.0.0.1:8765', roomsCred: 'owner-secret',
    engineFetch: async (url) => { seen.push(url); return { ok: true, status: 200, json: async () => ({ token: 'should-not-mint' }) } },
  })
  const handler = srv.listeners('request')[0]
  const invoke = (remoteAddress, extraHeaders = {}) => new Promise((resolve) => {
    const req = {
      method: 'GET',
      url: '/rooms',
      headers: { host: '127.0.0.1:8788', ...extraHeaders },
      socket: { remoteAddress },
    }
    let status, headers = {}, body = ''
    const res = {
      headersSent: false,
      writeHead(code, hdrs = {}) { status = code; headers = hdrs; this.headersSent = true; return this },
      end(chunk = '') { body = String(chunk); resolve({ status, headers, body }) },
    }
    handler(req, res)
  })

  for (const addr of ['192.168.1.50', '::ffff:10.0.0.2', '2001:db8::1', undefined]) {
    const r = await invoke(addr)
    assert.equal(r.status, 403)
    assert.equal(r.headers.location, undefined)
  }
  const forwarded = await invoke('127.0.0.1', { 'x-forwarded-for': '203.0.113.5' })
  assert.equal(forwarded.status, 403)
  assert.equal(forwarded.headers.location, undefined)
  assert.equal(seen.length, 0)
})

test('rooms: refused connection and timeout map to 502/504 with engine_unreachable code', async () => {
  let errToThrow = Object.assign(new Error('connect ECONNREFUSED'), { code: 'ECONNREFUSED' })
  const srv = createLocalHost({
    cards, out, engine: '/engine/review.py', root: dir, run: async () => ({ code: 0, stdout: '{}', stderr: '' }),
    roomsUrl: 'http://127.0.0.1:8765', roomsCred: 'owner-secret',
    engineFetch: async () => { throw errToThrow },
  })
  await new Promise((r) => srv.listen(0, '127.0.0.1', r))
  const u = 'http://127.0.0.1:' + srv.address().port
  try {
    const refused = await fetch(u + '/api/rooms')
    assert.equal(refused.status, 502)
    assert.equal((await refused.json()).code, 'engine_unreachable')

    errToThrow = Object.assign(new Error('timed out'), { name: 'TimeoutError' })
    const timedOut = await fetch(u + '/api/rooms')
    assert.equal(timedOut.status, 504)
    assert.equal((await timedOut.json()).code, 'engine_unreachable')
  } finally { srv.close() }
})
