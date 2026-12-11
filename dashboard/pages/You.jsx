// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
import { useState, useEffect, useRef } from 'react'
import { useYouHost, useYouAdapter } from '../you-manifest.js'
import { allSwitchLine } from './privacy.js'

const codeClass = 'font-[JetBrains_Mono,monospace] text-sm break-all'
const meta = 'text-sm text-[color:var(--page-dim)] break-words'
const pillClass = 'px-2 py-0.5 text-xs uppercase tracking-[0.1em] rounded border shrink-0'
const link = 'text-[color:var(--gold-text)] underline'
const button = 'min-h-[44px] px-3 text-sm text-[color:var(--gold-text)] hover:underline disabled:opacity-50'
const panel = 'space-y-4 rounded-lg border border-[color:var(--rule-mid)] bg-[color:var(--ink-deep)] p-4 sm:p-5'
const control = 'min-h-[44px] min-w-0 max-w-full rounded border border-[color:var(--rule-strong)] bg-[color:var(--ink)] px-3 py-2 text-base'

const REMOTE_WARNING = "Reached through your tunnel. Anyone holding this room's key could read what it reads."
const CHAT_URLS = { claude: 'https://claude.ai/chat/', chatgpt: 'https://chatgpt.com/c/' }
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

const isAuth = err => !!(err && err.auth === true)
const isCredentialError = err => !!(err && (err.status === 401 || err.status === 403))
const UNREACHABLE_CODES = new Set([
  'engine_unreachable', 'ECONNREFUSED', 'ECONNRESET', 'ETIMEDOUT',
  'EHOSTUNREACH', 'ENETUNREACH', 'UND_ERR_CONNECT_TIMEOUT',
])
const NO_CREDENTIAL_MSG = 'The dashboard has no owner credential for your engine; start it with ANTECHAMBER_OWNER_CREDENTIAL set.'

function isUnreachableError(err) {
  if (!err) return false
  if (err.status === 502 || err.status === 504) return true
  if (UNREACHABLE_CODES.has(err.code) || UNREACHABLE_CODES.has(err.cause?.code)) return true
  if (err.name === 'AbortError' || err.name === 'TimeoutError') return true
  if (err.status === undefined) {
    if (err instanceof TypeError) return true
    if (/ECONNREFUSED|ECONNRESET|ETIMEDOUT|timeout|timed out|failed to fetch|networkerror|network error|not answering/i.test(String(err.message || ''))) {
      return true
    }
  }
  return false
}

function safeHref(url) {
  if (typeof url !== 'string') return ''
  const s = url.trim()
  if (!s || /^\s*(javascript|data|vbscript):/i.test(s)) return ''
  return s
}

function formatDayTime(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}:\d{2}))?/.exec(String(iso || ''))
  if (!m) return String(iso || '')
  const date = `${Number(m[3])} ${MONTHS[Number(m[2]) - 1] || m[2]} ${m[1]}`
  return m[4] ? `${date}, ${m[4]}` : date
}

function formatAgents(agents) {
  if (!Array.isArray(agents) || agents.length === 0) return 'none yet'
  const counts = new Map()
  for (const a of agents) {
    const key = typeof a?.name === 'string' ? a.name.toLowerCase() : ''
    if (key) counts.set(key, (counts.get(key) || 0) + 1)
  }
  const list = agents.map(a => {
    if (!a) return ''
    if (!a.name) return a.id || ''
    return counts.get(a.name.toLowerCase()) > 1 && a.id ? `${a.name} (${a.id})` : a.name
  }).filter(Boolean)
  return list.length ? list.join(', ') : 'none yet'
}

function KindPill({ kind }) {
  const remote = kind === 'remote'
  return (
    <span
      className={pillClass}
      style={remote
        ? { color: 'var(--blue)', borderColor: 'var(--blue-soft, var(--blue))' }
        : { color: 'var(--page-dim)', borderColor: 'var(--rule-mid)' }}
    >
      {remote ? 'remote' : 'local'}
    </span>
  )
}

function OldNames({ names, onClear, busy }) {
  if (!names.length) return null
  return (
    <div className="space-y-2 border-t border-[color:var(--rule-mid)] pt-3">
      <p className="text-sm font-medium">From your old list, not connected</p>
      <p className={meta}>These typed names grant no access.</p>
      <ul className="flex flex-wrap gap-2">
        {names.map(item => (
          <li key={item} className="rounded border border-[color:var(--rule-mid)] px-2 py-0.5 text-sm text-[color:var(--page-dim)]">
            {item}
          </li>
        ))}
      </ul>
      <button type="button" className={button} disabled={busy} onClick={onClear}>Clear</button>
    </div>
  )
}

function AllowedRooms({
  hasRooms, rooms, loadState, loadError, roomsError, pending, openRoom, setOpenRoom,
  toggleRoom, oldNames, onClearOld, clearingOld, roomsUrl,
}) {
  if (!hasRooms) {
    return (
      <section className={panel} aria-labelledby="allowed-rooms">
        <h2 id="allowed-rooms" className="text-xl font-medium">Allowed rooms</h2>
        <p className={meta}>Rooms are managed by the engine.</p>
        {roomsError && <p role="alert" className={meta}>{roomsError}</p>}
        <OldNames names={oldNames} onClear={onClearOld} busy={clearingOld} />
      </section>
    )
  }

  return (
    <section className={panel} aria-labelledby="allowed-rooms">
      <h2 id="allowed-rooms" className="text-xl font-medium">Allowed rooms</h2>
      <p className={meta}>
        Only rooms switched on here see your Private facts. Any other room may see a sealed marker that says only
        &quot;private&quot;, with nothing about what it holds. A new room starts switched off.
      </p>
      {loadState === 'unreachable' ? (
        <p role="alert" className={meta}>
          Your engine is not answering, so rooms can&apos;t be shown or changed. On the computer that runs it, run{' '}
          <code className={codeClass}>engine status</code> to see why.
        </p>
      ) : loadState === 'no-credential' ? (
        <p role="alert" className={meta}>
          The dashboard has no owner credential for your engine; start it with{' '}
          <code className={codeClass}>ANTECHAMBER_OWNER_CREDENTIAL</code> set.
        </p>
      ) : loadState === 'error' ? (
        <p role="alert" className={meta}>{loadError}</p>
      ) : loadState === 'auth-hidden' ? null : rooms === null ? (
        <p role="status" className={meta}>Loading…</p>
      ) : (
        <>
          {roomsError && <p role="alert" className={meta}>{roomsError}</p>}
          {rooms.length === 0 ? (
            <p className={meta}>No rooms are connected yet.</p>
          ) : (
            <ul className="grid grid-cols-1 items-start gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {rooms.map(room => {
                const isPrivate = Boolean(room.private ?? room.private_access)
                const open = openRoom === room.id
                const computer = room.computer ?? room.computer_name ?? ''
                const lastSeen = room.last_seen ?? room.last_seen_at ?? null
                return (
                  <li
                    key={room.id}
                    className={`rounded-md border ${isPrivate ? 'border-[color:var(--gold-soft)] bg-[color:var(--gold-glow)]' : 'border-[color:var(--rule-mid)]'}`}
                  >
                    <div className="flex min-h-[44px] items-center gap-1 pl-3">
                      <label className="flex min-h-[44px] min-w-0 flex-1 cursor-pointer items-center gap-2 text-sm">
                        <input
                          type="checkbox"
                          checked={isPrivate}
                          disabled={pending.has(room.id)}
                          aria-label={`${room.name}: may see private facts`}
                          onChange={e => toggleRoom(room, e.target.checked)}
                        />
                        <span className="min-w-0 truncate font-medium" title={room.name}>{room.name}</span>
                      </label>
                      <KindPill kind={room.kind} />
                      <button
                        type="button"
                        className="inline-flex h-[44px] w-[44px] shrink-0 items-center justify-center text-[color:var(--page-dim)] hover:text-[color:var(--page)]"
                        aria-expanded={open}
                        aria-controls={`room-details-${room.id}`}
                        aria-label={`Details for ${room.name}`}
                        onClick={() => setOpenRoom(cur => (cur === room.id ? null : room.id))}
                      >
                        <span aria-hidden="true" className={`inline-block transition-transform ${open ? 'rotate-180' : ''}`}>▾</span>
                      </button>
                    </div>
                    {open && (
                      <div id={`room-details-${room.id}`} className="space-y-1 border-t border-[color:var(--rule-mid)] px-3 py-2">
                        <p className={meta}>App: {room.app}</p>
                        {computer && <p className={meta}>Computer: {computer}</p>}
                        <p className={meta}>{lastSeen ? 'Last seen ' + formatDayTime(lastSeen) : 'Not seen yet'}</p>
                        <p className={meta}>Agents: {formatAgents(room.agents)}</p>
                        {room.kind === 'remote' && <p className={meta}>{REMOTE_WARNING}</p>}
                      </div>
                    )}
                  </li>
                )
              })}
            </ul>
          )}
          <OldNames names={oldNames} onClear={onClearOld} busy={clearingOld} />
          <p className={meta}>
            To add a room, connect its app. Manage keys in{' '}
            {roomsUrl ? <a className={link} href={roomsUrl}>Rooms</a> : 'Rooms'}.
          </p>
        </>
      )}
    </section>
  )
}

function SourceTitle({ source }) {
  const title = source.title || source.conversation_id
  const base = CHAT_URLS[source.site]
  if (!base || !source.conversation_id) return title
  return (
    <a className="text-[color:var(--gold-text)] underline" href={base + encodeURIComponent(source.conversation_id)}
      target="_blank" rel="noopener noreferrer">{title}</a>
  )
}

function Fact({ fact, sections, save, busy, toCheck = false, toReview = false }) {
  const [draft, setDraft] = useState(null)
  const [removing, setRemoving] = useState(false)
  const { source } = fact
  const isPrivate = fact.private !== false
  return (
    <li className="space-y-2 border-t border-[color:var(--rule-mid)] pt-3">
      <p className={meta}>
        {fact.said_on ? <time dateTime={fact.said_on}>{fact.said_on}</time> : (
          <>Saved <time dateTime={fact.recorded_on}>{fact.recorded_on}</time> · Chat date unavailable</>
        )}
        {' · '}{source.site}{' · '}<SourceTitle source={source} />
        {' · '}{fact.status === 'automatic' ? 'Automatic' : 'Edited'}
        {fact.check?.state === 'doubt' && ' · to check'}
      </p>
      {!toCheck && <p className={meta}>Category: {sections.find(s => s.id === fact.section)?.name || fact.section}</p>}
      {draft === null ? <p className="break-words">{fact.fact}</p> : (
        <form className="flex flex-wrap gap-2" onSubmit={async e => {
          e.preventDefault()
          if (await save({ op: 'edit_fact', id: fact.id, text: draft })) setDraft(null)
        }}>
          <input aria-label="Fact text" className={control + ' flex-1'} value={draft} onChange={e => setDraft(e.target.value)} />
          <button className={button} disabled={busy || !draft.trim()}>Save</button>
          <button type="button" className={button} onClick={() => setDraft(null)}>Cancel</button>
        </form>
      )}
      {toCheck ? (
        <div className={meta}>
          <p>Your words:</p>
          <blockquote className="whitespace-pre-wrap">{fact.quote}</blockquote>
          <p>Why: {fact.check.why}</p>
        </div>
      ) : (
        <details className={meta}>
          <summary className="flex min-h-[44px] cursor-pointer items-center">Source quote</summary>
          <blockquote className="whitespace-pre-wrap">{fact.quote}</blockquote>
          <p>Chat {source.conversation_id} · Message {source.message_id}</p>
        </details>
      )}
      {draft === null && (
        <div className="flex flex-wrap items-center gap-2">
          {toCheck && (
            <button className={button} disabled={busy} onClick={() => save({ op: 'keep_fact', id: fact.id })}>Keep</button>
          )}
          {toReview && (
            <button className={button} disabled={busy} onClick={() => save({ op: 'approve_fact', id: fact.id })}>Approve</button>
          )}
          <button className={button} onClick={() => setDraft(fact.fact)}>Edit</button>
          <button className={button} disabled={busy} onClick={() => {
            if (removing) save({ op: 'remove_fact', id: fact.id })
            else setRemoving(true)
          }}>{removing ? 'Confirm removal' : 'Remove'}</button>
          {removing && <button className={button} onClick={() => setRemoving(false)}>Cancel</button>}
          {!toCheck && (
            <label className="flex min-h-[44px] items-center gap-2 text-sm">
              <input type="checkbox" role="switch" checked={isPrivate} disabled={busy}
                onChange={e => save({ op: 'set_private', id: fact.id, private: e.target.checked })} />
              {isPrivate ? 'Private' : 'Public'}
            </label>
          )}
          {!toCheck && (
            <select aria-label="Move fact to section" className={control + ' max-w-full'} value="" disabled={busy}
              onChange={e => save({ op: 'move_fact', id: fact.id, section: e.target.value })}>
              <option value="" disabled>Move to…</option>
              {sections.filter(s => s.id !== fact.section).map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          )}
        </div>
      )}
    </li>
  )
}

function Section({ section, save, busy }) {
  const [name, setName] = useState(section.name)
  const [text, setText] = useState(section.starting_page)
  return (
    <section className={panel}>
      <h2 className="break-words text-xl font-medium">{section.name}</h2>
      <form className="flex flex-wrap gap-2" onSubmit={e => {
        e.preventDefault()
        save({ op: 'update_section', id: section.id, name })
      }}>
        <input aria-label={'Name for ' + section.name} className={control} value={name} onChange={e => setName(e.target.value)} />
        <button className={button} disabled={busy || !name.trim() || name.trim() === section.name}>Rename</button>
      </form>
      <form className="space-y-2" onSubmit={e => {
        e.preventDefault()
        save({ op: 'save_starting_page', id: section.id, text })
      }}>
        <label className="block space-y-1">
          <span className="text-sm">Starting page</span>
          <textarea rows={3} aria-label={'Starting page for ' + section.name} className={control + ' block w-full'}
            value={text} onChange={e => setText(e.target.value)} />
        </label>
        <button className={button} disabled={busy || text === section.starting_page}>Save starting page</button>
      </form>
    </section>
  )
}

const factDay = fact => fact.said_on || fact.recorded_on || ''

// One switch for every fact: sets each fact and what new facts start as. It shows the saved default; the line under it
// counts the facts that differ from it.
function AllSwitch({ facts, allPrivate, save, busy }) {
  return (
    <div className="space-y-1">
      <label className="flex min-h-[44px] items-center gap-2 text-sm">
        <input type="checkbox" role="switch" checked={allPrivate} disabled={busy} aria-label="All your facts private"
          onChange={e => save({ op: 'set_all_private', private: e.target.checked })} />
        {allPrivate ? 'All private' : 'All shared'}
      </label>
      <p className={meta}>{allSwitchLine(facts, allPrivate)}</p>
    </div>
  )
}

function Facts({ facts: allFacts, sections, save, busy, allPrivate }) {
  const [category, setCategory] = useState('all')
  const [visibility, setVisibility] = useState('all')
  const [order, setOrder] = useState('newest')
  const reviewed = allFacts.filter(fact => fact.reviewed_on)
  // A doubted fact is listed under To check only; it keeps its reviewed_on.
  const facts = reviewed.filter(fact => fact.check?.state !== 'doubt')
  const shown = facts.filter(fact => (
    category === 'all' || category === 'section:' + fact.section
  ) && (
    visibility === 'all' || (visibility === 'private') === (fact.private !== false)
  )).sort((a, b) => (order === 'newest' ? -1 : 1) * factDay(a).localeCompare(factDay(b)))
  return (
    <section className={panel} aria-labelledby="facts">
      <h2 id="facts" className="text-xl font-medium">Facts</h2>
      <AllSwitch facts={allFacts} allPrivate={allPrivate} save={save} busy={busy} />
      <div className="flex flex-wrap gap-3">
        <label className="flex flex-wrap items-center gap-2 text-sm">
          Category
          <select aria-label="Filter by category" className={control} value={category} onChange={e => setCategory(e.target.value)}>
            <option value="all">All</option>
            {sections.map(s => <option key={s.id} value={'section:' + s.id}>{s.name}</option>)}
          </select>
        </label>
        <label className="flex flex-wrap items-center gap-2 text-sm">
          Visibility
          <select aria-label="Filter by visibility" className={control} value={visibility} onChange={e => setVisibility(e.target.value)}>
            <option value="all">All</option>
            <option value="private">Private</option>
            <option value="public">Public</option>
          </select>
        </label>
        <label className="flex flex-wrap items-center gap-2 text-sm">
          Order
          <select aria-label="Order facts" className={control} value={order} onChange={e => setOrder(e.target.value)}>
            <option value="newest">Newest first</option>
            <option value="oldest">Oldest first</option>
          </select>
        </label>
      </div>
      {shown.length === 0 ? (
        <p className={meta}>
          {reviewed.length === 0 ? 'No reviewed facts yet. Approve facts in To review to see them here.' : 'No facts to show.'}
        </p>
      ) : (
        <ul className="space-y-3">{shown.map(fact => (
          <Fact key={fact.id} fact={fact} sections={sections} save={save} busy={busy} />
        ))}</ul>
      )}
    </section>
  )
}

export default function You() {
  const adapter = useYouAdapter()
  const host = useYouHost()
  const hasRooms = typeof adapter.listRooms === 'function'
  const roomsUrl = safeHref(adapter.roomsPageUrl || host.roomsPageUrl)
  const [doc, setDoc] = useState(null)
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [rooms, setRooms] = useState(null)
  const [engineOldNames, setEngineOldNames] = useState([])
  const [roomsLoadState, setRoomsLoadState] = useState('idle')
  const [roomsLoadError, setRoomsLoadError] = useState('')
  const [roomsError, setRoomsError] = useState('')
  const [openRoom, setOpenRoom] = useState(null)
  const [pendingRooms, setPendingRooms] = useState(() => new Set())
  const [clearingOld, setClearingOld] = useState(false)
  const liveRef = useRef(true)

  useEffect(() => {
    liveRef.current = true
    return () => { liveRef.current = false }
  }, [])

  useEffect(() => {
    let live = true
    adapter.readNotebook().then(data => {
      if (live) setDoc(data)
    }).catch(e => { if (live && !isAuth(e)) setError(e.message) })
    return () => { live = false }
  }, [adapter])

  useEffect(() => {
    let live = true
    setRooms(null)
    setEngineOldNames([])
    setRoomsLoadState('idle')
    setRoomsLoadError('')
    setRoomsError('')
    setOpenRoom(null)
    if (!hasRooms) return () => { live = false }
    adapter.listRooms().then(data => {
      if (!live) return
      setRooms(Array.isArray(data?.rooms) ? data.rooms : [])
      setEngineOldNames(Array.isArray(data?.old_names) ? data.old_names : [])
      setRoomsLoadState('ready')
    }).catch(e => {
      if (!live) return
      if (isAuth(e)) {
        setRoomsLoadState('auth-hidden')
      } else if (isCredentialError(e)) {
        setRoomsLoadState('no-credential')
      } else if (isUnreachableError(e)) {
        setRoomsLoadState('unreachable')
      } else {
        setRoomsLoadState('error')
        setRoomsLoadError(e?.message || 'Could not load rooms.')
      }
    })
    return () => { live = false }
  }, [adapter, hasRooms])

  async function save(patch) {
    setBusy(true)
    setError('')
    try {
      setDoc(await adapter.changeNotebook(patch))
      return true
    } catch (e) {
      if (!isAuth(e)) setError(e.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  async function toggleRoom(room, next) {
    const id = room.id
    const prev = Boolean(room.private ?? room.private_access)
    setRoomsError('')
    setPendingRooms(cur => { const s = new Set(cur); s.add(id); return s })
    setRooms(cur => (cur || []).map(r => (r.id === id ? { ...r, private: next } : r)))
    try {
      const updated = await adapter.setRoomPrivate(id, next)
      if (!liveRef.current) return
      setRooms(cur => (cur || []).map(r => {
        if (r.id !== id) return r
        if (updated && typeof updated === 'object') {
          return {
            ...r,
            ...updated,
            private: typeof updated.private === 'boolean' ? updated.private : next,
            computer: updated.computer ?? updated.computer_name ?? r.computer ?? r.computer_name,
            agents: updated.agents ?? r.agents,
          }
        }
        return { ...r, private: next }
      }))
    } catch (e) {
      if (!liveRef.current) return
      setRooms(cur => (cur || []).map(r => (r.id === id ? { ...r, private: prev } : r)))
      if (!isAuth(e)) {
        setRoomsError(isCredentialError(e) ? NO_CREDENTIAL_MSG : (e?.message || 'Could not update room access.'))
      }
    } finally {
      if (liveRef.current) {
        setPendingRooms(cur => { const s = new Set(cur); s.delete(id); return s })
      }
    }
  }

  async function clearOldNames() {
    setClearingOld(true)
    setRoomsError('')
    try {
      if (hasRooms) {
        await adapter.clearOldNames()
        if (liveRef.current) setEngineOldNames([])
      }
      if (Array.isArray(doc?.allowed_channels) && doc.allowed_channels.length > 0) {
        const updated = await adapter.changeNotebook({ op: 'set_allowed_channels', channels: [] })
        if (liveRef.current) setDoc(updated)
      }
    } catch (e) {
      if (liveRef.current && !isAuth(e)) {
        setRoomsError(isCredentialError(e) ? NO_CREDENTIAL_MSG : (e?.message || 'Could not clear old room names.'))
      }
    } finally {
      if (liveRef.current) setClearingOld(false)
    }
  }

  const doubted = doc ? doc.facts.filter(fact => fact.check?.state === 'doubt') : []
  const unreviewed = doc ? doc.facts.filter(fact => !fact.reviewed_on && fact.check?.state !== 'doubt')
    .sort((a, b) => factDay(b).localeCompare(factDay(a))) : []
  const combinedOldNames = [...new Set([
    ...engineOldNames,
    ...(Array.isArray(doc?.allowed_channels) ? doc.allowed_channels : []),
  ].map(s => String(s || '').trim()).filter(Boolean))]

  return (
    <main className="space-y-5">
      <h1 className="text-4xl font-medium">You</h1>
      {error && <p role="alert" className={meta}>{error}</p>}
      {!doc && !error && <p role="status" className={meta}>Loading…</p>}
      {doc && <>
        <AllowedRooms
          hasRooms={hasRooms}
          rooms={rooms}
          loadState={roomsLoadState}
          loadError={roomsLoadError}
          roomsError={roomsError}
          pending={pendingRooms}
          openRoom={openRoom}
          setOpenRoom={setOpenRoom}
          toggleRoom={toggleRoom}
          oldNames={combinedOldNames}
          onClearOld={clearOldNames}
          clearingOld={clearingOld}
          roomsUrl={roomsUrl}
        />
        <form className="flex flex-wrap gap-2" onSubmit={async e => {
          e.preventDefault()
          if (await save({ op: 'add_section', name })) setName('')
        }}>
          <input aria-label="New section name" placeholder="Section name" className={control} value={name} onChange={e => setName(e.target.value)} />
          <button className={button} disabled={busy || !name.trim()}>Add section</button>
        </form>
        {doubted.length > 0 && (
          <section className={panel} aria-labelledby="to-check">
            <h2 id="to-check" className="text-xl font-medium">To check</h2>
            <p className={meta}>These facts may not say what your words say. Keep, edit or remove each one.</p>
            <ul className="space-y-3">{doubted.map(fact => (
              <Fact key={fact.id} fact={fact} sections={doc.sections} save={save} busy={busy} toCheck />
            ))}</ul>
          </section>
        )}
        {unreviewed.length > 0 && (
          <section className={panel} aria-labelledby="to-review">
            <h2 id="to-review" className="text-xl font-medium">To review · {unreviewed.length}</h2>
            <p className={meta}>
              New facts from your chats. Approve the ones you have read; editing or changing privacy keeps them here.
            </p>
            <ul className="space-y-3">{unreviewed.map(fact => (
              <Fact key={fact.id} fact={fact} sections={doc.sections} save={save} busy={busy} toReview />
            ))}</ul>
          </section>
        )}
        <Facts facts={doc.facts} sections={doc.sections} save={save} busy={busy} allPrivate={doc.all_private !== false} />
        {doc.sections.map(section => (
          <Section key={section.id} section={section} save={save} busy={busy} />
        ))}
      </>}
    </main>
  )
}
