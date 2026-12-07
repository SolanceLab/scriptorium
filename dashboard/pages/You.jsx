// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
import { useState, useEffect } from 'react'
import { useYouAdapter } from '../you-manifest.js'
import { allSwitchLine } from './privacy.js'

const meta = 'text-sm text-[color:var(--page-dim)] break-words'
const button = 'min-h-[44px] px-3 text-sm text-[color:var(--gold-text)] hover:underline disabled:opacity-50'
const panel = 'space-y-4 rounded-lg border border-[color:var(--rule-mid)] bg-[color:var(--ink-deep)] p-4 sm:p-5'
const control = 'min-h-[44px] min-w-0 max-w-full rounded border border-[color:var(--rule-strong)] bg-[color:var(--ink)] px-3 py-2 text-base'

const CHAT_URLS = { claude: 'https://claude.ai/chat/', chatgpt: 'https://chatgpt.com/c/' }

function SourceTitle({ source }) {
  const title = source.title || source.conversation_id
  const base = CHAT_URLS[source.site]
  if (!base || !source.conversation_id) return title
  return (
    <a className="text-[color:var(--gold-text)] underline" href={base + encodeURIComponent(source.conversation_id)}
      target="_blank" rel="noopener noreferrer">{title}</a>
  )
}

function Fact({ fact, sections, save, busy, toCheck = false }) {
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

function Facts({ facts, sections, save, busy, allPrivate }) {
  const [category, setCategory] = useState('all')
  const [visibility, setVisibility] = useState('all')
  const [order, setOrder] = useState('newest')
  const doubted = fact => fact.check?.state === 'doubt'
  // Offered while there is something to check, and kept while it is the chosen filter.
  const offerCheck = category === 'check' || facts.some(doubted)
  const shown = facts.filter(fact => (
    category === 'all' || (category === 'check' ? doubted(fact) : category === 'section:' + fact.section)
  ) && (
    visibility === 'all' || (visibility === 'private') === (fact.private !== false)
  )).sort((a, b) => (order === 'newest' ? -1 : 1) * factDay(a).localeCompare(factDay(b)))
  return (
    <section className={panel} aria-labelledby="facts">
      <h2 id="facts" className="text-xl font-medium">Facts</h2>
      <AllSwitch facts={facts} allPrivate={allPrivate} save={save} busy={busy} />
      <div className="flex flex-wrap gap-3">
        <label className="flex flex-wrap items-center gap-2 text-sm">
          Category
          <select aria-label="Filter by category" className={control} value={category} onChange={e => setCategory(e.target.value)}>
            <option value="all">All</option>
            {sections.map(s => <option key={s.id} value={'section:' + s.id}>{s.name}</option>)}
            {offerCheck && <option value="check">To check</option>}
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
      {shown.length === 0 ? <p className={meta}>No facts to show.</p> : (
        <ul className="space-y-3">{shown.map(fact => (
          <Fact key={fact.id} fact={fact} sections={sections} save={save} busy={busy} />
        ))}</ul>
      )}
    </section>
  )
}

export default function You() {
  const adapter = useYouAdapter()
  const [doc, setDoc] = useState(null)
  const [name, setName] = useState('')
  const [channels, setChannels] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    let live = true
    adapter.readNotebook().then(data => {
      if (!live) return
      setDoc(data)
      setChannels((data.allowed_channels || []).join('\n'))
    }).catch(e => { if (live) setError(e.message) })
    return () => { live = false }
  }, [adapter])

  async function save(patch) {
    setBusy(true)
    setError('')
    try {
      setDoc(await adapter.changeNotebook(patch))
      return true
    } catch (e) {
      setError(e.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const doubted = doc ? doc.facts.filter(fact => fact.check?.state === 'doubt') : []

  return (
    <main className="space-y-5">
      <h1 className="text-4xl font-medium">You</h1>
      {error && <p role="alert" className={meta}>{error}</p>}
      {!doc && !error && <p role="status" className={meta}>Loading…</p>}
      {doc && <>
        <form className={panel} onSubmit={async e => {
          e.preventDefault()
          const list = [...new Set(channels.split('\n').map(s => s.trim()).filter(Boolean))]
          if (await save({ op: 'set_allowed_channels', channels: list })) setChannels(list.join('\n'))
        }}>
          <label className="block space-y-1">
            <span className="block font-medium">Allowed rooms</span>
            <span className={meta}>One room name per line. Only these rooms see Private facts. Filtering needs host support.</span>
            <textarea rows={2} className={control + ' block w-full'} value={channels} onChange={e => setChannels(e.target.value)} />
          </label>
          <button className={button} disabled={busy || channels === (doc.allowed_channels || []).join('\n')}>Save rooms</button>
        </form>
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
        <Facts facts={doc.facts} sections={doc.sections} save={save} busy={busy} allPrivate={doc.all_private !== false} />
        {doc.sections.map(section => (
          <Section key={section.id} section={section} save={save} busy={busy} />
        ))}
      </>}
    </main>
  )
}
