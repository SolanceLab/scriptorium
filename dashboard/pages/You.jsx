// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
import { useState, useEffect } from 'react'
import { useYouAdapter } from '../you-manifest.js'

const meta = 'text-sm text-[color:var(--page-dim)] break-words'
const button = 'min-h-[44px] px-3 text-sm text-[color:var(--gold-text)] hover:underline disabled:opacity-50'
const panel = 'space-y-4 rounded-lg border border-[color:var(--rule-mid)] bg-[color:var(--ink-deep)] p-4 sm:p-5'
const control = 'min-h-[44px] min-w-0 max-w-full rounded border border-[color:var(--rule-strong)] bg-[color:var(--ink)] px-3 py-2 text-base'

function Fact({ fact, sections, save, busy }) {
  const [draft, setDraft] = useState(null)
  const [removing, setRemoving] = useState(false)
  const { source } = fact
  return (
    <li className="space-y-2 border-t border-[color:var(--rule-mid)] pt-3">
      <p className={meta}>
        {fact.said_on ? <time dateTime={fact.said_on}>{fact.said_on}</time> : (
          <>Saved <time dateTime={fact.recorded_on}>{fact.recorded_on}</time> · Chat date unavailable</>
        )}
        {' · '}{source.site}{' · '}{source.title || source.conversation_id}
        {' · '}{fact.status === 'automatic' ? 'Automatic' : 'Edited'}
      </p>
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
      <details className={meta}>
        <summary className="flex min-h-[44px] cursor-pointer items-center">Source quote</summary>
        <blockquote className="whitespace-pre-wrap">{fact.quote}</blockquote>
        <p>Chat {source.conversation_id} · Message {source.message_id}</p>
      </details>
      {draft === null && (
        <div className="flex flex-wrap items-center gap-2">
          <button className={button} onClick={() => setDraft(fact.fact)}>Edit</button>
          <button className={button} disabled={busy} onClick={() => {
            if (removing) save({ op: 'remove_fact', id: fact.id })
            else setRemoving(true)
          }}>{removing ? 'Confirm removal' : 'Remove'}</button>
          {removing && <button className={button} onClick={() => setRemoving(false)}>Cancel</button>}
          <select aria-label="Move fact to section" className={control + ' max-w-full'} value="" disabled={busy}
            onChange={e => save({ op: 'move_fact', id: fact.id, section: e.target.value })}>
            <option value="" disabled>Move to…</option>
            {sections.filter(s => s.id !== fact.section).map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </div>
      )}
    </li>
  )
}

function Section({ section, facts, sections, save, busy }) {
  const [name, setName] = useState(section.name)
  const [text, setText] = useState(section.starting_page)
  return (
    <section className={panel}>
      <h2 className="break-words text-xl font-medium">{section.name}</h2>
      <div className="flex flex-wrap items-center gap-3">
        <form className="flex flex-wrap gap-2" onSubmit={e => {
          e.preventDefault()
          save({ op: 'update_section', id: section.id, name })
        }}>
          <input aria-label={'Name for ' + section.name} className={control} value={name} onChange={e => setName(e.target.value)} />
          <button className={button} disabled={busy || !name.trim() || name.trim() === section.name}>Rename</button>
        </form>
        <label className="flex min-h-[44px] items-center gap-2 text-sm">
          <input type="checkbox" checked={section.private} disabled={busy || section.id === 'private'}
            onChange={e => save({ op: 'update_section', id: section.id, private: e.target.checked })} />
          {section.id === 'private' ? 'Always private' : 'Private'}
        </label>
      </div>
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
      {facts.length > 0 && <ul className="space-y-3">{facts.map(fact => (
        <Fact key={fact.id} fact={fact} sections={sections} save={save} busy={busy} />
      ))}</ul>}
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
      setChannels(data.excluded_channels.join('\n'))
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

  return (
    <main className="space-y-5">
      <h1 className="text-4xl font-medium">You</h1>
      {error && <p role="alert" className={meta}>{error}</p>}
      {!doc && !error && <p role="status" className={meta}>Loading…</p>}
      {doc && <>
        <form className={panel} onSubmit={async e => {
          e.preventDefault()
          const list = [...new Set(channels.split('\n').map(s => s.trim()).filter(Boolean))]
          if (await save({ op: 'set_excluded_channels', channels: list })) setChannels(list.join('\n'))
        }}>
          <label className="block space-y-1">
            <span className="block font-medium">Excluded channels</span>
            <span className={meta}>One channel name per line. Filtering needs host support.</span>
            <textarea rows={2} className={control + ' block w-full'} value={channels} onChange={e => setChannels(e.target.value)} />
          </label>
          <button className={button} disabled={busy || channels === doc.excluded_channels.join('\n')}>Save channels</button>
        </form>
        <form className="flex flex-wrap gap-2" onSubmit={async e => {
          e.preventDefault()
          if (await save({ op: 'add_section', name })) setName('')
        }}>
          <input aria-label="New section name" placeholder="Section name" className={control} value={name} onChange={e => setName(e.target.value)} />
          <button className={button} disabled={busy || !name.trim()}>Add section</button>
        </form>
        {doc.sections.map(section => (
          <Section key={section.id} section={section} facts={doc.facts.filter(fact => fact.section === section.id)}
            sections={doc.sections} save={save} busy={busy} />
        ))}
      </>}
    </main>
  )
}
