// @vitest-environment jsdom
// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
import { beforeEach, expect, it, vi, describe } from 'vitest'
import { act } from 'react'
import { resetHost, setHost } from '../host.js'
import { ANN, mount, fakeAdapter, click } from './helpers.jsx'
import People from '../pages/People.jsx'
import { createLocalFilesAdapter } from '../adapters/local-files.js'

beforeEach(() => { document.body.innerHTML = ''; resetHost() })

const ITEMS = [
  { id: 'c1', fact: 'Keeps bees.', quote: 'I keep bees', said_on: '2026-10-01', source: 'chat 1', message_ids: ['m1'] },
  { id: 'a1', fact: 'Older note.', said_on: '2026-09-01', origin: 'authored', author: 'owner' },
  { id: 'a2', fact: 'Newer note.', said_on: '2026-10-05', origin: 'authored', author: 'agent_7' },
  { id: 'a3', fact: 'Unnamed note.', said_on: '2026-08-01', origin: 'authored', author: 'agent_9' },
]

const adapterWith = (over = {}) => fakeAdapter({
  listPeople: vi.fn(async () => ({ people: [ANN] })),
  listFacts: vi.fn(async () => ({ facts: ITEMS })),
  ...over,
})
const section = (el, name) => el.querySelector(`section[aria-label="${name}"]`)
const quoteButton = (el) => [...el.querySelectorAll('button')].find((b) => b.textContent.trim() === 'from the chat')

async function open(adapter, labels) {
  setHost({ adapter, labels })
  const { el } = await mount(People)
  await click(el, 'Facts')
  return el
}

describe('card items', () => {
  it('shows every item in one list, said_on then created_at newest first, undated last', async () => {
    const items = [
      { id: 'u1', fact: 'Undated.', origin: 'authored', created_at: '2026-11-01' },
      { id: 'c1', fact: 'Chat in May.', said_on: '2026-05-01', created_at: '2026-05-02' },
      { id: 'a1', fact: 'Note in October.', said_on: '2026-10-01', origin: 'authored', created_at: '2026-10-01' },
      { id: 'a2', fact: 'Later note in May.', said_on: '2026-05-01', origin: 'authored', created_at: '2026-05-03' },
    ]
    const el = await open(adapterWith({ listFacts: vi.fn(async () => ({ facts: items })) }))
    expect(el.querySelectorAll('section')).toHaveLength(1)
    const text = section(el, 'Facts').textContent
    const at = ['Note in October.', 'Later note in May.', 'Chat in May.', 'Undated.'].map((t) => text.indexOf(t))
    expect(at.every((i) => i >= 0)).toBe(true)
    expect(at).toEqual([...at].sort((a, b) => a - b))
  })

  it('says under each item where it came from', async () => {
    const items = [
      ...ITEMS,
      { id: 'a4', fact: 'No writer known.', origin: 'authored', author: 'unknown' },
      { id: 'a5', fact: 'No writer given.', said_on: '2026-07-01', origin: 'authored' },
    ]
    const el = await open(adapterWith({ listFacts: vi.fn(async () => ({ facts: items })) }), { ownerName: 'Maya', agents: { agent_7: 'Ada' } })
    const lines = [...section(el, 'Facts').querySelectorAll('p')].map((p) => p.textContent)
    expect(lines).toEqual(expect.arrayContaining([
      'Written by you · 2026-09-01', 'Written by Ada · 2026-10-05', 'Written by unknown · 2026-08-01',
      'Written by unknown · 2026-07-01', 'Written by unknown', 'From the chat on 2026-10-01',
    ]))
    expect([...el.querySelectorAll('button')].filter((b) => b.textContent.trim() === 'from the chat')).toHaveLength(1)
  })

  it('the quote opens and closes with a button, and is not a hover title', async () => {
    const el = await open(adapterWith())
    expect(el.textContent).not.toContain('I keep bees')
    expect(el.querySelector('[title*="I keep bees"]')).toBeNull()
    expect(quoteButton(el).getAttribute('aria-expanded')).toBe('false')
    expect(quoteButton(el).className).toContain('min-h-[44px]')
    await click(el, 'from the chat')
    expect(el.textContent).toContain('“I keep bees”')
    expect(el.textContent).not.toContain('Open the full message')
    await click(el, 'from the chat')
    expect(el.textContent).not.toContain('I keep bees')
  })

  it('a host with openMessage gets a link to the full message', async () => {
    const openMessage = vi.fn()
    const el = await open(adapterWith({ openMessage }))
    await click(el, 'from the chat')
    await click(el, 'Open the full message')
    expect(openMessage).toHaveBeenCalledWith('m1')
  })

  it('old notes show read only as Not yet split, and the form has no notes box', async () => {
    const adapter = adapterWith({ listPeople: vi.fn(async () => ({ people: [{ ...ANN, notes: 'An old block.' }] })) })
    setHost({ adapter })
    const { el } = await mount(People)
    await click(el, 'Not yet split')
    expect(el.textContent).toContain('An old block.')
    expect(el.querySelector('textarea')).toBeNull()
    await click(el, 'Edit')
    expect(el.textContent).not.toContain('Anything worth holding')
    await click(el, 'Save changes')
    expect(adapter.updatePerson.mock.calls[0][1]).not.toHaveProperty('notes')
  })

  it('Add a note goes through addFact, which the file host posts for an authored item', async () => {
    const fetchImpl = vi.fn(async (u) => ({ ok: true, status: 200, json: async () => (u.startsWith('/api/people') ? { people: [ANN] } : u.startsWith('/api/suggestions') ? { suggestions: [] } : { facts: [] }) }))
    const el = await open(createLocalFilesAdapter({ fetchImpl }))
    const input = el.querySelector('input[placeholder="Add a note"]')
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, 'Plays the cello.')
      input.dispatchEvent(new Event('input', { bubbles: true }))
    })
    await click(el, 'Add a note')
    const post = fetchImpl.mock.calls.find(([, i]) => i?.method === 'POST')
    expect([post[0], JSON.parse(post[1].body)]).toEqual(['/api/facts', { person: 'p1', fact: 'Plays the cello.' }])
  })

  it('a pasted note keeps its lines and spaces', async () => {
    const addFact = vi.fn(async () => ({}))
    const el = await open(adapterWith({ addFact }))
    const paste = new Event('paste', { bubbles: true, cancelable: true })
    paste.clipboardData = { getData: () => '  first\r\nsecond\n' }
    await act(async () => { el.querySelector('input[placeholder="Add a note"]').dispatchEvent(paste) })
    expect(el.querySelector('textarea').value).toBe('  first\nsecond\n')
    await click(el, 'Add a note')
    expect(addFact).toHaveBeenCalledWith('p1', '  first\nsecond\n')
  })

  it('Undo keeps the items when the delete does not hand them back, and says if they were not restored', async () => {
    const listFacts = vi.fn(async (id) => ({ facts: id === 'p9' ? [] : ITEMS }))
    const adapter = adapterWith({ listFacts, deletePerson: vi.fn(async () => ({ person: ANN })), createPerson: vi.fn(async () => ({ id: 'p9' })) })
    setHost({ adapter })
    const { el } = await mount(People)
    await click(el, 'Remove')
    await click(el, 'Remove Alma')
    await click(el, 'Undo')
    expect(adapter.createPerson.mock.calls[0][0].facts).toEqual(ITEMS)
    expect(el.textContent).toContain('4 of their 4 notes were not restored')
    // The card is not in the list: the second try makes it again from the copy, once, and deletes nothing.
    await click(el, 'Try again')
    expect(adapter.createPerson).toHaveBeenCalledTimes(2)
    expect(adapter.createPerson.mock.calls[1][0].facts).toEqual(ITEMS)
    await click(el, 'Try again')
    expect(adapter.createPerson).toHaveBeenCalledTimes(2)
    expect(adapter.deletePerson).toHaveBeenCalledTimes(1)
    expect(el.textContent).toContain('Try again')
  })

  it('the held copy is let go once the items are back', async () => {
    let back = []
    const listFacts = vi.fn(async (id) => ({ facts: id === 'p9' ? back : ITEMS }))
    const listPeople = vi.fn(async () => ({ people: [ANN, { ...ANN, id: 'p9' }] }))
    setHost({ adapter: adapterWith({ listFacts, listPeople, createPerson: vi.fn(async () => ({ id: 'p9' })) }) })
    const { el } = await mount(People)
    await click(el, 'Remove')
    await click(el, 'Remove Alma')
    await click(el, 'Undo')
    back = ITEMS
    await click(el, 'Try again')
    expect(el.textContent).not.toContain('Try again')
  })

  it('search finds a note added after the roster loaded', async () => {
    const items = []
    const addFact = vi.fn(async (id, fact) => { items.push({ id: 'n1', fact, origin: 'authored', said_on: '2026-10-01' }) })
    const el = await open(adapterWith({ addFact, listFacts: vi.fn(async () => ({ facts: [...items] })) }))
    const type = (input, value) => act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, value)
      input.dispatchEvent(new Event('input', { bubbles: true }))
    })
    await type(el.querySelector('input[placeholder="Add a note"]'), 'Plays the cello.')
    await click(el, 'Add a note')
    await type(el.querySelector('input[placeholder^="Search"]'), 'cello')
    expect(el.textContent).toContain('Alma')
  })

  it('search finds a card by the words of its notes', async () => {
    setHost({ adapter: adapterWith({ listPeople: vi.fn(async () => ({ people: [{ ...ANN, authored_text: 'plays the cello' }] })) }) })
    const { el } = await mount(People)
    const input = el.querySelector('input[placeholder^="Search"]')
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, 'cello')
      input.dispatchEvent(new Event('input', { bubbles: true }))
    })
    expect(el.textContent).toContain('Alma')
  })

  it('undated notes go last and keep the order the host sent', async () => {
    const items = [
      { id: 'u1', fact: 'First undated.', said_on: '', origin: 'authored' },
      { id: 'd1', fact: 'April note.', said_on: '2026-04-01', origin: 'authored' },
      { id: 'u2', fact: 'Second undated.', origin: 'authored' },
      { id: 'd2', fact: 'May note.', said_on: '2026-05-01', origin: 'authored' },
    ]
    const el = await open(adapterWith({ listFacts: vi.fn(async () => ({ facts: items })) }))
    const text = section(el, 'Facts').textContent
    const at = ['May note.', 'April note.', 'First undated.', 'Second undated.'].map((t) => text.indexOf(t))
    expect(at).toEqual([...at].sort((a, b) => a - b))
  })

  // A host whose restored card is `card`; `restore` decides what createPerson saves.
  async function undoWith(restore, original = ITEMS, over = () => ({})) {
    const card = { items: null }   // null until Undo has made it
    const adapter = adapterWith({
      listPeople: vi.fn(async () => ({ people: [card.items ? { ...ANN, id: 'p9' } : ANN] })),
      listFacts: vi.fn(async (id) => ({ facts: id === 'p9' ? card.items.map((f) => ({ ...f })) : original })),
      deletePerson: vi.fn(async () => ({ person: ANN })),
      createPerson: vi.fn(async (p) => { card.items = restore(p.facts); return { id: 'p9' } }),
      ...over(card),
    })
    setHost({ adapter })
    const { el } = await mount(People)
    await click(el, 'Remove')
    await click(el, 'Remove Alma')
    await click(el, 'Undo')
    return { el, adapter, card }
  }
  const shared = ITEMS.map((f) => ({ ...f, private: false }))
  const newIds = (items) => items.map((f) => ({ ...f, id: 'new-' + f.id }))

  it('new ids alone count as restored', async () => {
    const { el } = await undoWith(newIds)
    expect(el.textContent).not.toContain('Try again')
  })

  it.each([
    ['fact', 'Other words.'], ['origin', 'authored'], ['said_on', '2020-01-01'],
    ['quote', ''], ['message_ids', []], ['private', false],
  ])('a restored item with a different %s keeps the copy', async (field, value) => {
    const { el } = await undoWith((items) => items.map((f, i) => (i === 0 ? { ...f, [field]: value } : f)))
    expect(el.textContent).toContain('1 of their 4 notes were not restored')
    expect(el.textContent).toContain('Try again')
  })

  it('a restored note with a different author keeps the copy', async () => {
    const { el } = await undoWith((items) => items.map((f) => (f.id === 'a2' ? { ...f, author: 'owner' } : f)))
    expect(el.textContent).toContain('Try again')
  })

  it('removing a half-restored card keeps the privacy set since the first try', async () => {
    const { el, adapter, card } = await undoWith((items) => newIds(items.slice(0, 1)), shared)
    card.items[0].private = true
    await click(el, 'Remove')
    await click(el, 'Remove Alma')
    await click(el, 'Undo')
    expect(adapter.createPerson.mock.calls[1][0].facts.map((f) => [f.fact, f.private]))
      .toEqual(shared.map((f, i) => [f.fact, i === 0]))
  })

  it('a chat item made private stays private when an authored note has the same words', async () => {
    const twins = [
      { id: 'a1', fact: 'Keeps bees.', origin: 'authored', author: 'owner', private: false },
      { ...ITEMS[0], private: false },
    ]
    const { el, adapter, card } = await undoWith((items) => newIds(items.slice(1)), twins)
    card.items[0].private = true
    await click(el, 'Remove')
    await click(el, 'Remove Alma')
    await click(el, 'Undo')
    expect(adapter.createPerson.mock.calls[1][0].facts.map((f) => [f.id, f.private])).toEqual([['a1', false], ['c1', true]])
  })

  const dropStop = (items) => newIds(items).map((f) => ({ ...f, fact: f.fact.replace('Keeps bees.', 'Keeps bees') }))

  // A host that can add items to a card that is already there. The delete spies prove a retry removes nothing.
  const adding = (card) => ({
    restoreFacts: vi.fn(async (id, facts) => { card.items.push(...newIds(facts)) }),
    removeFact: vi.fn(async () => {}),
    removeLink: vi.fn(async () => {}),
  })
  const noDeletes = (adapter) => {
    expect(adapter.deletePerson).toHaveBeenCalledTimes(1)   // the owner's own Remove
    expect(adapter.removeFact).not.toHaveBeenCalled()
    expect(adapter.removeLink).not.toHaveBeenCalled()
  }

  it('Try again adds only the missing items, with the copy\'s Private, and leaves the rest', async () => {
    const { el, adapter, card } = await undoWith((items) => newIds(items.slice(0, 2)), shared, adding)
    card.items[0].private = true
    await click(el, 'Try again')
    expect(adapter.restoreFacts.mock.calls[0][1].map((f) => [f.id, f.private])).toEqual([['a2', false], ['a3', false]])
    expect(card.items.map((f) => [f.fact, f.private])).toEqual(shared.map((f, i) => [f.fact, i === 0]))
    expect(el.textContent).not.toContain('Try again')
    expect(adapter.createPerson).toHaveBeenCalledTimes(1)
    noDeletes(adapter)
  })

  it('a second retry adds nothing', async () => {
    let saves = true
    const { el, adapter, card } = await undoWith((items) => newIds(items.slice(0, 2)), shared, (c) => ({
      ...adding(c),
      // The items are saved, but the first answer is lost on the way back.
      restoreFacts: vi.fn(async (id, facts) => { c.items.push(...newIds(facts)); if (saves) { saves = false; throw new Error('lost') } }),
    }))
    await click(el, 'Try again')
    expect(el.textContent).toContain('Try again')
    await click(el, 'Try again')
    expect(adapter.restoreFacts).toHaveBeenCalledTimes(1)
    expect(card.items).toHaveLength(4)
    expect(el.textContent).not.toContain('Try again')
    noDeletes(adapter)
  })

  it.each([['with', adding], ['without', () => ({})]])('%s restoreFacts, the owner\'s replacement note with the same words and day is left as it is', async (_, over) => {
    const original = [{ ...ITEMS[1], said_on: '2026-12-10', private: false }]
    const { el, adapter, card } = await undoWith((items) => newIds(items).map((f) => ({ ...f, private: true })), original, over)
    card.items = [{ ...original[0], id: 'n1' }]
    await click(el, 'Try again')
    expect(card.items).toEqual([{ ...original[0], id: 'n1' }])
    expect(el.textContent).not.toContain('Try again')
    expect(adapter.createPerson).toHaveBeenCalledTimes(1)
    expect(adapter.deletePerson).toHaveBeenCalledTimes(1)
  })

  it('two held copies of one note add nothing beside a private one on the card', async () => {
    const twins = [{ ...ITEMS[1], private: true }, { ...ITEMS[1], id: 'a9', private: false }]
    const { el, adapter, card } = await undoWith((items) => newIds(items.slice(0, 1)), twins, adding)
    await click(el, 'Try again')
    expect(adapter.restoreFacts).not.toHaveBeenCalled()
    expect(card.items.map((f) => f.private)).toEqual([true])
    expect(el.textContent).not.toContain('now shared')
    noDeletes(adapter)
  })

  it('a relation present before and after the first try is not touched', async () => {
    const links = [{ id: 'l1', other_id: 'p2', relation: 'friend' }]
    const people = [{ ...ANN, id: 'p9', links }]
    const { el, adapter } = await undoWith((items) => newIds(items.slice(0, 2)), ITEMS, (card) => ({
      ...adding(card), listPeople: vi.fn(async () => ({ people: card.items ? people : [ANN] })),
    }))
    await click(el, 'Try again')
    expect(people[0].links).toEqual(links)
    expect(adapter.createPerson).toHaveBeenCalledTimes(1)
    noDeletes(adapter)
  })

  it('without restoreFacts, Try again keeps the card and the copy, and says why', async () => {
    const { el, adapter } = await undoWith((items) => newIds(items.slice(0, 2)))
    await click(el, 'Try again')
    expect(el.textContent).toContain("can't add notes")
    expect(el.textContent).toContain('Try again')
    expect(adapter.createPerson).toHaveBeenCalledTimes(1)
    expect(adapter.deletePerson).toHaveBeenCalledTimes(1)
  })

  it('a host that changes the words keeps the copy and nothing is taken off', async () => {
    const { el, adapter } = await undoWith(dropStop, ITEMS, (card) => ({
      ...adding(card), restoreFacts: vi.fn(async (id, facts) => { card.items.push(...dropStop(facts)) }),
    }))
    await click(el, 'Try again')
    expect(el.textContent).toContain('1 of their 4 notes were not restored')
    noDeletes(adapter)
  })

  it('Try again says when a private note is shared on the card', async () => {
    const { el } = await undoWith((items) => newIds(items).map((f) => ({ ...f, private: false })), [ITEMS[1]])
    await click(el, 'Try again')
    expect(el.textContent).toContain('1 that was private is now shared')
  })

  it('Undo sends the removed items back, not an empty notes text', async () => {
    const adapter = adapterWith({ deletePerson: vi.fn(async () => ({ person: { ...ANN, notes: '' }, facts: ITEMS })) })
    setHost({ adapter })
    const { el } = await mount(People)
    await click(el, 'Remove')
    await click(el, 'Remove Alma')
    await click(el, 'Undo')
    const payload = adapter.createPerson.mock.calls[0][0]
    expect(payload.facts).toEqual(ITEMS)
    expect(payload).not.toHaveProperty('notes')
  })
})
