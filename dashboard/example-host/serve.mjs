// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
// Serves the built People page and a small JSON API over your own files: the person cards a writer made,
// and the facts, suggestions and accepted fields the nightly run keeps. It listens on this computer only.
//   node serve.mjs --cards CARDS_DIR --out OUT_DIR [--port 8788] [--engine PATH_TO_review.py]
// Changes are made by review.py (run as a child process), so there is one implementation and one lock.
// Before it listens, engine/notes_split.py turns any card's `notes` text into authored items.
import { createServer } from 'node:http'
import { createHash } from 'node:crypto'
import { spawn } from 'node:child_process'
import { readFile, lstat, readdir } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import { extname, join, resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8' }
const MAX_BODY = 1024 * 1024
const CARD_PREFIX = 'person-'
const CARD_SUFFIX = '.json'
// The card's fixed fields, the same list the nightly run suggests values for.
const FIELDS = ['care', 'birthday', 'dates', 'accounts', 'runs_on', 'work', 'place', 'timezone', 'pronouns']
const LOCAL_NAMES = new Set(['127.0.0.1', 'localhost', '[::1]'])

export function isLocalHost(host) {
  if (typeof host !== 'string' || !host) return false
  try { return LOCAL_NAMES.has(new URL(`http://${host}`).hostname) } catch { return false }
}

export function isLocalOrigin(origin) {
  try { const u = new URL(origin); return u.protocol === 'http:' && LOCAL_NAMES.has(u.hostname) } catch { return false }
}

export function isLoopbackAddress(addr) {
  if (typeof addr !== 'string' || !addr) return false
  const a = addr.toLowerCase()
  if (a === '::1') return true
  const v4 = a.startsWith('::ffff:') ? a.slice(7) : a
  const parts = v4.split('.')
  if (parts.length !== 4 || parts[0] !== '127') return false
  return parts.every((p) => /^\d+$/.test(p) && Number(p) >= 0 && Number(p) <= 255)
}

/** True when the Origin's host:port is exactly the Host the request arrived on. */
export function sameAuthority(origin, host) {
  try { return new URL(origin).host === String(host || '') } catch { return false }
}

/** A card key that is safe to hand to review.py as one argument (mirrors nightly.safe_key, and no leading dash). */
export function safeKey(key) {
  return typeof key === 'string' && key !== '' && !/[\\/]/.test(key) && !key.startsWith('.') && !key.startsWith('-')
}

async function readJson(path, fallback) {
  try { return JSON.parse(await readFile(path, 'utf8')) } catch { return fallback }
}

const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v)

/** person-<key>.json files in the person shape the page reads. Accepted values from OUT/fields/<key>.json are merged in. */
export async function loadPeople(cardsDir, outDir) {
  let names = []
  try { names = (await readdir(cardsDir)).sort() } catch { return [] }
  const people = []
  for (const name of names) {
    if (!name.startsWith(CARD_PREFIX) || !name.endsWith(CARD_SUFFIX)) continue
    const path = join(cardsDir, name)
    try { if ((await lstat(path)).isSymbolicLink()) continue } catch { continue }
    const doc = await readJson(path, null)
    if (!isObj(doc)) continue
    const key = name.slice(CARD_PREFIX.length, -CARD_SUFFIX.length)
    const mems = (Array.isArray(doc.memories) ? doc.memories : []).filter(isObj)
    let pname = (mems.find((m) => m.person) || {}).person || ''
    if (!pname) pname = String(doc.title || '').replace(' (person card)', '').trim()
    if (!pname) continue
    const own = isObj(doc.fields) ? doc.fields : {}
    const accepted = outDir ? await readJson(join(outDir, 'fields', key + '.json'), {}) : {}
    const acc = isObj(accepted) ? accepted : {}
    const aka = []
    for (const src of [doc.aka, own.aka, acc.aka]) for (const a of Array.isArray(src) ? src : []) if (!aka.includes(a)) aka.push(a)
    const notes = typeof doc.notes === 'string' ? doc.notes
      : typeof doc.standing === 'string' ? doc.standing
      : mems.map((m) => m.summary).filter(Boolean).join('\n\n')
    // all_private: the card's saved default for new facts; only an explicit false is shared.
    const person = { id: key, name: String(pname), kind: String(doc.kind || 'human'), aka, notes, circles: [], links: [], all_private: doc.all_private !== false }
    if (typeof doc.standing === 'string') person.standing = doc.standing
    // Text shown as notes that is not the card's own `notes` field is not waiting to be split.
    if (typeof doc.notes !== 'string' && notes) person.notes_derived = true
    // How many facts the card has and how many are private, so the card switch's line shows before facts are opened.
    if (outDir) {
      const facts = await readJson(join(outDir, 'facts', key + '.json'), [])
      const list = Array.isArray(facts) ? facts.filter(isObj) : []
      person.fact_count = list.length
      person.private_count = list.filter((f) => f.private !== false).length
      // The written notes' words, so the roster search finds a card by them without opening it.
      const written = list.filter((f) => f.origin === 'authored' && typeof f.fact === 'string').map((f) => f.fact).join('\n')
      if (written) person.authored_text = written
    }
    for (const f of FIELDS) {
      const v = f in acc ? acc[f] : f in own ? own[f] : doc[f]
      if (v !== undefined && v !== null && v !== '' && !(Array.isArray(v) && v.length === 0)) person[f] = v
    }
    people.push(person)
  }
  return people
}

/** Pending suggestions in the shape the page reads. The id is review.py's own number. */
export async function loadSuggestions(outDir) {
  const sugs = await readJson(join(outDir, 'suggestions.json'), [])
  if (!Array.isArray(sugs)) return []
  return sugs.filter((s) => isObj(s) && s.status === 'pending' && Number.isInteger(s.n))
    .map((s) => ({ ...s, id: s.n, person_name: s.name || s.person_name || '' }))
}

/** Facts the nightly run set aside ("check by hand"), as suggestions of kind 'fact'. review.py holds the rules; a failure shows none. */
export async function loadHeld(review) {
  const r = await review('held')
  if (r.code !== 0) return []
  let list
  try { list = JSON.parse(r.stdout) } catch { return [] }
  if (!Array.isArray(list)) return []
  return list.filter((h) => isObj(h) && /^[0-9a-f]{12}$/.test(String(h.id)) && typeof h.fact === 'string')
    .map((h) => ({ id: 'held-' + h.id, kind: 'fact', status: 'pending', person_id: h.person_id, person_name: h.person_name || '',
      value: { fact: h.fact, why: h.why || '' }, quote: h.quote || '' }))
}

/** A short fingerprint of a fact's own words and saved id; the same as review.py's, so a change can name the fact it means. */
export function factRev(f) {
  const q = typeof f.quote === 'string' ? f.quote : ''
  const t = typeof f.fact === 'string' ? f.fact : ''
  const i = typeof f.id === 'string' ? f.id : ''
  return createHash('sha1').update(q + '\0' + t + (i ? '\0' + i : ''), 'utf8').digest('hex').slice(0, 12)
}

/** Facts of one person; the id is KEY:N, N counting from 1 as review.py does. */
export async function loadFacts(outDir, key) {
  const facts = await readJson(join(outDir, 'facts', key + '.json'), [])
  if (!Array.isArray(facts)) return []
  // A fact with no flag is private.
  return facts.map((f, i) => (isObj(f) ? { ...f, private: f.private !== false, id: key + ':' + (i + 1), rev: factRev(f) } : null)).filter(Boolean)
}

/** Runs review.py with python3 and no shell. Resolves { code, stdout, stderr }. */
export function runPython(args, input) {
  return new Promise((done) => {
    let child
    try { child = spawn('python3', args, { stdio: [input === undefined ? 'ignore' : 'pipe', 'pipe', 'pipe'] }) } catch (e) { done({ code: 127, stdout: '', stderr: String(e.message) }); return }
    if (input !== undefined) {
      child.stdin.on('error', () => {}) // A child that exited early reports its error through its exit code.
      child.stdin.end(input)
    }
    let stdout = ''; let stderr = ''
    child.stdout.on('data', (c) => { stdout += c })
    child.stderr.on('data', (c) => { stderr += c })
    child.on('error', (e) => done({ code: 127, stdout, stderr: String(e.message) }))
    child.on('close', (code) => done({ code: code ?? 1, stdout, stderr }))
  })
}

export function findEngine() {
  for (const p of [resolve(here, '..', '..', 'engine', 'review.py'), resolve(here, '..', '..', 'engine', 'writer', 'review.py')]) if (existsSync(p)) return p
  return resolve(here, '..', '..', 'engine', 'review.py')
}

/**
 * Splits every card's `notes` into authored items (engine/notes_split.py, next to review.py). The engine clears a
 * card's notes only after the saved items give the text back; a card that fails keeps them and is logged.
 */
export async function splitNotes({ cards, out, engine = findEngine(), run = runPython, log = console.error }) {
  const r = await run([join(dirname(engine), 'notes_split.py'), '--cards-dir', cards, '--out', out])
  if (r.code !== 0) log((r.stderr || r.stdout || 'notes_split.py failed').trim())
  return r.code === 0
}

/** Splits any waiting notes, then listens on this computer only. Resolves with the listening server. */
export async function startLocalHost(options, port) {
  await splitNotes(options)
  const server = createLocalHost(options)
  await new Promise((done, fail) => { server.once('error', fail); server.listen(port, '127.0.0.1', done) })
  return server
}

function parseRoomsUrl(raw) {
  if (typeof raw !== 'string' || !raw.trim()) return ''
  try {
    const u = new URL(raw.trim())
    if (u.protocol !== 'http:' && u.protocol !== 'https:') return ''
    return u.origin + u.pathname.replace(/\/+$/, '')
  } catch { return '' }
}

function normalizeRoom(r, includeEmptyAgents = false) {
  if (!isObj(r)) return null
  const room = {
    id: String(r.id || ''),
    name: String(r.name || ''),
    app: String(r.app || ''),
    computer: String(r.computer ?? r.computer_name ?? ''),
    kind: r.kind === 'remote' ? 'remote' : 'local',
    private: Boolean(r.private),
    last_seen: r.last_seen ?? null,
  }
  if (Array.isArray(r.agents)) {
    room.agents = r.agents.filter(isObj).map((a) => ({ id: String(a.id || ''), name: String(a.name || '') }))
  } else if (includeEmptyAgents) {
    room.agents = []
  }
  return room
}

export function createLocalHost({
  cards, out, engine = findEngine(), root = resolve(here, 'build'), run = runPython,
  roomsUrl = '', roomsCred = '', engineFetch = globalThis.fetch,
}) {
  if (!cards || !out) throw new Error('createLocalHost needs cards and out')
  const engineOrigin = parseRoomsUrl(roomsUrl)
  const review = (...rest) => run([engine, '--out', out, '--cards', cards, ...rest])
  const json = (res, status, body) => res.writeHead(status, { 'content-type': 'application/json', 'cache-control': 'no-store' }).end(JSON.stringify(body))
  const failed = (res, r) => {
    const msg = (r.stderr || r.stdout || 'review.py failed').trim().replace(/^review: /, '').split('\n').pop()
    json(res, /busy/.test(msg) ? 409 : 400, { error: msg })
  }

  async function callEngine(path, { method = 'GET', payload } = {}) {
    if (!engineOrigin) throw Object.assign(new Error('Engine not configured'), { status: 503 })
    const headers = {}
    if (roomsCred) headers.authorization = 'Bearer ' + roomsCred
    let bodyText
    if (payload !== undefined) {
      headers['content-type'] = 'application/json'
      bodyText = JSON.stringify(payload)
    }
    let upstream
    try {
      upstream = await engineFetch(engineOrigin + path, { method, headers, body: bodyText })
    } catch (err) {
      const timedOut = !!(err && (err.name === 'AbortError' || err.name === 'TimeoutError' || err.code === 'ETIMEDOUT' || err.cause?.code === 'ETIMEDOUT'))
      throw Object.assign(new Error('Your engine is not answering.'), { status: timedOut ? 504 : 502, code: 'engine_unreachable' })
    }
    let data = null
    try { data = await upstream.json() } catch { /* non-JSON body */ }
    if (!upstream.ok) {
      const msg = (isObj(data) && typeof data.error === 'string' && data.error) || 'Engine request failed'
      const status = upstream.status >= 400 && upstream.status < 600 ? upstream.status : 502
      throw Object.assign(new Error(msg), { status })
    }
    return data
  }

  async function body(req) {
    const chunks = []; let size = 0
    for await (const c of req) { size += c.length; if (size > MAX_BODY) throw Object.assign(new Error('too large'), { status: 413 }); chunks.push(c) }
    if (!size) return {}
    if (!/^application\/json\b/i.test(req.headers['content-type'] || '')) throw Object.assign(new Error('JSON only'), { status: 415 })
    try { const v = JSON.parse(Buffer.concat(chunks).toString('utf8')); return isObj(v) ? v : {} } catch { throw Object.assign(new Error('bad JSON'), { status: 400 }) }
  }

  async function api(req, res, url) {
    const path = url.pathname
    const m = req.method
    if (path === '/api/you' && (m === 'GET' || m === 'PATCH')) {
      const args = [join(dirname(engine), 'user_info.py'), '--out', out]
      const r = m === 'GET'
        ? await run([...args, 'show'])
        : await run([...args, 'change'], JSON.stringify(await body(req)))
      return r.code === 0 ? json(res, 200, JSON.parse(r.stdout)) : failed(res, r)
    }
    if (path === '/api/rooms' && m === 'GET') {
      const listed = await callEngine('/antechamber/rooms')
      let oldNames = []
      try {
        const legacy = await callEngine('/antechamber/rooms/old-names')
        if (isObj(legacy) && Array.isArray(legacy.names)) oldNames = legacy.names.map(String)
      } catch (e) {
        if (e.status !== 404) throw e
      }
      const raw = isObj(listed) && Array.isArray(listed.rooms) ? listed.rooms : []
      return json(res, 200, { rooms: raw.map((r) => normalizeRoom(r, true)).filter(Boolean), old_names: oldNames })
    }
    if (path === '/api/rooms/private' && m === 'POST') {
      const b = await body(req)
      if (typeof b.id !== 'string' || !b.id.trim() || typeof b.on !== 'boolean') {
        return json(res, 400, { error: 'send { id, on }' })
      }
      const updated = await callEngine('/antechamber/rooms/private', { method: 'POST', payload: { id: b.id, on: b.on } })
      return json(res, 200, normalizeRoom(updated, false) || { id: b.id, private: b.on })
    }
    if (path === '/api/rooms/old-names/clear' && m === 'POST') {
      await body(req)
      await callEngine('/antechamber/rooms/old-names/clear', { method: 'POST', payload: {} })
      return json(res, 200, { names: [] })
    }
    if (path === '/api/people' && m === 'GET') return json(res, 200, { people: await loadPeople(cards, out) })
    if (path === '/api/suggestions' && m === 'GET') return json(res, 200, { suggestions: [...await loadSuggestions(out), ...await loadHeld(review)] })
    let hit = path.match(/^\/api\/suggestions\/(\d+)\/(accept|dismiss)$/)
    if (hit && m === 'POST') {
      const r = await review(hit[2], hit[1])
      return r.code === 0 ? json(res, 200, { ok: true }) : failed(res, r)
    }
    hit = path.match(/^\/api\/suggestions\/held-([0-9a-f]{12})\/(accept|dismiss)$/)
    if (hit && m === 'POST') {
      const r = await review(hit[2] === 'accept' ? 'keep-held' : 'drop-held', hit[1])
      return r.code === 0 ? json(res, 200, { ok: true }) : failed(res, r)
    }
    hit = path.match(/^\/api\/people\/([^/]+)\/private$/)
    if (hit && m === 'PATCH') {
      let key
      try { key = decodeURIComponent(hit[1]) } catch { return json(res, 400, { error: 'bad key' }) }
      if (!safeKey(key)) return json(res, 400, { error: 'unknown person' })
      const b = await body(req)
      if (typeof b.private !== 'boolean') return json(res, 400, { error: 'send { private: true } or { private: false }' })
      const r = await review('set-card-private', '--', key, b.private ? 'on' : 'off')
      return r.code === 0 ? json(res, 200, { ok: true }) : failed(res, r)
    }
    if (path === '/api/facts' && m === 'GET') {
      const key = url.searchParams.get('person') || ''
      if (!safeKey(key)) return json(res, 400, { error: 'unknown person' })
      return json(res, 200, { facts: await loadFacts(out, key) })
    }
    if (path === '/api/facts' && m === 'POST') {
      const b = await body(req)
      const key = typeof b.person === 'string' ? b.person : ''
      if (!safeKey(key)) return json(res, 400, { error: 'unknown person' })
      if (typeof b.fact !== 'string' || !b.fact.trim()) return json(res, 400, { error: 'send { person, fact }' })
      const r = await review('add-fact', '--', key, b.fact)
      return r.code === 0 ? json(res, 200, { ok: true }) : failed(res, r)
    }
    hit = path.match(/^\/api\/facts\/([^/]+)\/(\d+)$/)
    if (hit && m === 'PATCH') {
      let key
      try { key = decodeURIComponent(hit[1]) } catch { return json(res, 400, { error: 'bad key' }) }
      if (!safeKey(key)) return json(res, 400, { error: 'unknown person' })
      const b = await body(req)
      let r
      if (b.rev !== undefined && !/^[0-9a-f]{12}$/.test(String(b.rev))) return json(res, 400, { error: 'bad rev' })
      const expect = b.rev === undefined ? [] : ['--expect', String(b.rev)]
      if (b.remove === true) r = await review(...expect, 'remove-fact', '--', key, hit[2])
      else if (typeof b.private === 'boolean') r = await review(...expect, 'set-fact-private', '--', key, hit[2], b.private ? 'on' : 'off')
      else if (typeof b.fact === 'string' && b.fact.trim()) r = await review(...expect, 'edit-fact', '--', key, hit[2], b.fact)
      else return json(res, 400, { error: 'send { fact }, { private } or { remove: true }' })
      return r.code === 0 ? json(res, 200, { ok: true }) : failed(res, r)
    }
    return json(res, 404, { error: 'not found' })
  }

  return createServer(async (req, res) => {
    // Only requests addressed to this computer (a rebound DNS name arrives with a foreign Host and is refused).
    if (!isLocalHost(req.headers.host)) { res.writeHead(421).end(); return }
    // A write must come from this page, not from another site the browser has open.
    // A write must come from this page itself: same host AND port (Codex 21 Oct: another app on a different localhost
    // port could otherwise press Accept). A browser always sends Origin on a cross-origin write.
    if (req.method !== 'GET' && req.headers.origin && !(isLocalOrigin(req.headers.origin) && sameAuthority(req.headers.origin, req.headers.host))) {
      res.writeHead(403).end(); return
    }
    let url
    try { url = new URL(req.url || '/', 'http://localhost') } catch { res.writeHead(400).end(); return }
    try {
      if (url.pathname.startsWith('/api/')) return await api(req, res, url)
      if (req.method !== 'GET') { res.writeHead(405).end(); return }
      if (url.pathname === '/rooms') {
        if (!isLoopbackAddress(req.socket?.remoteAddress) || req.headers['x-forwarded-for'] || req.headers.forwarded) {
          res.writeHead(403, { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store' }).end('Loopback only')
          return
        }
        // A browser says where a navigation came from: only the dashboard itself or a typed address may mint a page
        // token, never another site's link, image or frame (clients that send no such header, like curl, are local).
        const site = req.headers['sec-fetch-site'], dest = req.headers['sec-fetch-dest']
        if (['cross-site', 'same-site'].includes(site) || ['iframe', 'frame', 'image', 'embed', 'object', 'script', 'style'].includes(dest)) {
          res.writeHead(403, { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store',
            'x-frame-options': 'DENY', 'content-security-policy': "frame-ancestors 'none'" }).end('Open Rooms from the dashboard')
          return
        }
        if (!engineOrigin) {
          res.writeHead(503, { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store' }).end('Engine not configured')
          return
        }
        let minted
        try {
          minted = await callEngine('/antechamber/rooms/page/token', { method: 'POST', payload: {} })
        } catch (e) {
          const status = e.status || 502
          const msg = (status === 401 || status === 403)
            ? 'The dashboard has no owner credential for your engine; start it with ANTECHAMBER_OWNER_CREDENTIAL set.'
            : (e.status ? e.message : 'Your engine is not answering.')
          res.writeHead(status, { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store' }).end(msg)
          return
        }
        const token = isObj(minted) && typeof minted.token === 'string' ? minted.token.trim() : ''
        if (!token) {
          res.writeHead(502, { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store' }).end('Engine did not return a page token.')
          return
        }
        res.writeHead(302, {
          location: engineOrigin + '/antechamber/rooms/page#t=' + encodeURIComponent(token),
          'cache-control': 'no-store',
          'referrer-policy': 'no-referrer',
        }).end()
        return
      }
      const name = ['/', '/people', '/you'].includes(url.pathname) ? 'index.html' : url.pathname.slice(1)
      if (!['index.html', 'main.js', 'main.css'].includes(name)) { res.writeHead(404).end(); return }
      try {
        let data = await readFile(resolve(root, name))
        if (name === 'index.html' && engineOrigin) {
          const metaTag = '<meta name="rooms-page-url" content="/rooms">'
          data = Buffer.from(data.toString('utf8').replace('</head>', metaTag + '</head>'), 'utf8')
        }
        res.writeHead(200, { 'content-type': TYPES[extname(name)], 'cache-control': 'no-store' }).end(data)
      } catch { res.writeHead(404).end('Not built yet: run make people-page') }
    } catch (e) {
      if (!res.headersSent) {
        const payload = { error: e.status ? e.message : 'server error' }
        if (e.code) payload.code = e.code
        json(res, e.status || 500, payload)
      }
    }
  })
}

function parseArgs(argv) {
  const o = {}
  for (let i = 0; i < argv.length; i += 2) {
    const k = argv[i]
    if (!['--cards', '--out', '--port', '--engine', '--rooms-url'].includes(k) || argv[i + 1] === undefined) {
      throw new Error('usage: node serve.mjs --cards CARDS_DIR --out OUT_DIR [--port 8788] [--engine review.py] [--rooms-url URL]')
    }
    o[k.slice(2)] = argv[i + 1]
  }
  if (!o.cards || !o.out) throw new Error('usage: node serve.mjs --cards CARDS_DIR --out OUT_DIR [--port 8788] [--engine review.py] [--rooms-url URL]')
  return o
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  let o
  try { o = parseArgs(process.argv.slice(2)) } catch (e) { console.error(e.message); process.exit(2) }
  const port = Number(o.port || 8788)
  const roomsUrl = o['rooms-url'] || process.env.ANTECHAMBER_URL || ''
  const roomsCred = process.env.ANTECHAMBER_OWNER_CREDENTIAL || ''
  await startLocalHost({ cards: resolve(o.cards), out: resolve(o.out), ...(o.engine ? { engine: resolve(o.engine) } : {}), roomsUrl, roomsCred }, port)
  console.log(`People page: http://127.0.0.1:${port}/  (cards: ${resolve(o.cards)}, found: ${resolve(o.out)})`)
}
