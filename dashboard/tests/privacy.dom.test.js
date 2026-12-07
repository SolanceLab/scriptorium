// @vitest-environment jsdom
// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
// Private facts: the card's one switch, each fact's switch, and the You page's switch. A small stateful host stands in
// for the files, so "reload" is a fresh mount reading what the host saved.
import { beforeEach, expect, it, vi, describe } from 'vitest'
import { act } from 'react'
import { resetHost, setHost } from '../host.js'
import { ANN, mount, fakeAdapter, click } from './helpers.jsx'
import People from '../pages/People.jsx'
import manifest from '../you-manifest.js'

beforeEach(() => { document.body.innerHTML = ''; resetHost() })

async function flip(input) {
  await act(async () => { input.click() })
  await act(async () => {})
}

// Types into a React-controlled input.
async function type(input, text) {
  const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set
  await act(async () => { set.call(input, text); input.dispatchEvent(new Event('input', { bubbles: true })) })
}

// The counts a host sends with each person, like the example host: how many facts and how many private.
const withCounts = (db) => ({ ...structuredClone(db.person), fact_count: db.facts.length,
  private_count: db.facts.filter((f) => f.private !== false).length })

function peopleStore(person = {}) {
  // f1 has no flag (an existing card): it reads as private.
  const db = {
    person: { ...ANN, ...person, aka: ['Al'], pronouns: 'she/her', accounts: [{ platform: 'telegram', handle: '@alma' }], discord_ids: ['418273650192837465'] },
    facts: [
      { id: 'f1', fact: 'Likes tea.', said_on: '2026-10-01', source: 'chat 1' },
      { id: 'f2', fact: 'Moved to Porto.', said_on: '2026-10-02', source: 'chat 2', private: false },
    ],
  }
  const adapter = fakeAdapter({
    listPeople: vi.fn(async () => ({ people: [withCounts(db)] })),
    listFacts: vi.fn(async () => ({ facts: structuredClone(db.facts) })),
    setFactPrivate: vi.fn(async (id, value) => { db.facts.find((f) => f.id === id).private = value; return {} }),
    setPersonPrivate: vi.fn(async (id, value) => {
      db.person.all_private = value
      for (const f of db.facts) f.private = value
      return {}
    }),
    addFact: vi.fn(async (id, text) => {
      db.facts.push({ id: 'f' + (db.facts.length + 1), fact: text, said_on: '2026-12-07', source: 'added by hand',
        private: db.person.all_private !== false })
      return {}
    }),
  })
  return { db, adapter }
}

const cardSwitch = (el) => el.querySelector('input[role="switch"][aria-label^="All facts about"]')
const factSwitch = (el, text) => el.querySelector(`input[role="switch"][aria-label="Private: ${text}"]`)

describe('People: private facts', () => {
  it('a card without a saved default shows All private; unflagged facts read private; the line counts what differs', async () => {
    const { adapter } = peopleStore()
    setHost({ adapter })
    const { el } = await mount(People)
    expect(cardSwitch(el).checked).toBe(true)
    expect(el.textContent).toContain('All private')
    expect(el.textContent).toContain('New facts start private. 1 of 2 facts is shared.')   // before the facts are opened
    expect(adapter.listFacts).not.toHaveBeenCalled()
    await click(el, 'Found in chats')
    expect(factSwitch(el, 'Likes tea.').checked).toBe(true)
    expect(factSwitch(el, 'Moved to Porto.').checked).toBe(false)
    expect(el.textContent).toContain('1 of 2 facts is shared.')
  })

  it('the card switch sets every fact and the saved default, and survives a reload', async () => {
    const { db, adapter } = peopleStore()
    setHost({ adapter })
    const first = await mount(People)
    await click(first.el, 'Found in chats')
    await flip(cardSwitch(first.el))
    expect(adapter.setPersonPrivate).toHaveBeenCalledWith('p1', false)
    expect(first.el.textContent).toContain('All shared')
    expect(first.el.textContent).toContain('New facts start shared. 0 of 2 facts are private.')
    expect(factSwitch(first.el, 'Likes tea.').checked).toBe(false)
    await first.unmount()
    document.body.innerHTML = ''

    expect(db.person.all_private).toBe(false)
    const again = await mount(People)
    expect(cardSwitch(again.el).checked).toBe(false)
    expect(again.el.textContent).toContain('New facts start shared. 0 of 2 facts are private.')   // on load
    await click(again.el, 'Found in chats')
    expect(factSwitch(again.el, 'Moved to Porto.').checked).toBe(false)
  })

  it('the card switch reads the facts again after its write, even with an older read still in flight', async () => {
    const { db, adapter } = peopleStore()
    let release
    const real = adapter.listFacts.getMockImplementation()
    adapter.listFacts.mockImplementationOnce(async () => {
      const old = structuredClone(db.facts)          // read before the switch...
      await new Promise((r) => { release = r })      // ...and lands after it
      return { facts: old }
    })
    adapter.listFacts.mockImplementation(real)
    setHost({ adapter })
    const { el } = await mount(People)
    await click(el, 'Found in chats')               // the slow read starts
    await flip(cardSwitch(el))                      // all shared, then a fresh read
    await act(async () => { release() })
    await act(async () => {})
    expect(adapter.listFacts).toHaveBeenCalledTimes(2)
    expect(factSwitch(el, 'Likes tea.').checked).toBe(false)
    expect(el.textContent).toContain('New facts start shared. 0 of 2 facts are private.')
  })

  it('a card switch with the facts never opened still reads them after the write', async () => {
    const { adapter } = peopleStore()
    setHost({ adapter })
    const { el } = await mount(People)
    await flip(cardSwitch(el))
    expect(adapter.listFacts).toHaveBeenCalledTimes(1)
    expect(el.textContent).toContain('New facts start shared. 0 of 2 facts are private.')
  })

  for (const [shared, word] of [[false, 'private'], [true, 'shared']]) {
    it(`a fact added by hand starts ${word} when the card says ${word}`, async () => {
      const { db, adapter } = peopleStore(shared ? { all_private: false } : {})
      setHost({ adapter })
      const { el } = await mount(People)
      await click(el, 'Found in chats')
      await type(el.querySelector('input[aria-label="Add a fact"]'), 'Plays the cello.')
      await click(el, 'Add')
      expect(adapter.addFact).toHaveBeenCalledWith('p1', 'Plays the cello.')
      expect(db.facts.at(-1).private).toBe(!shared)
      expect(factSwitch(el, 'Plays the cello.').checked).toBe(!shared)
      expect(el.querySelector('input[aria-label="Add a fact"]').value).toBe('')
    })
  }

  it('Enter pressed twice while a fact is being added adds it once', async () => {
    const { db, adapter } = peopleStore()
    let release
    const real = adapter.addFact.getMockImplementation()
    adapter.addFact.mockImplementationOnce(async (...a) => { await new Promise((r) => { release = r }); return real(...a) })
    setHost({ adapter })
    const { el } = await mount(People)
    await click(el, 'Found in chats')
    const input = el.querySelector('input[aria-label="Add a fact"]')
    await type(input, 'Plays the cello.')
    const enter = () => input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
    await act(async () => { enter(); enter() })   // the second Enter lands before any render
    await act(async () => { enter() })
    await act(async () => { release() })
    await act(async () => {})
    expect(adapter.addFact).toHaveBeenCalledTimes(1)
    expect(db.facts.filter((f) => f.fact === 'Plays the cello.').length).toBe(1)
  })

  it('the card switch updates the private count, so the line is right even when the facts cannot be read', async () => {
    const { adapter } = peopleStore()
    adapter.listFacts.mockImplementation(async () => { throw new Error('offline') })
    setHost({ adapter })
    const { el } = await mount(People)
    expect(el.textContent).toContain('New facts start private. 1 of 2 facts is shared.')
    await flip(cardSwitch(el))
    expect(el.textContent).toContain('New facts start shared. 0 of 2 facts are private.')
    await flip(cardSwitch(el))
    expect(el.textContent).toContain('New facts start private. 0 of 2 facts are shared.')
  })

  it('one fact can still be flipped after the card switch, and the count follows', async () => {
    const { adapter } = peopleStore()
    setHost({ adapter })
    const { el } = await mount(People)
    await click(el, 'Found in chats')
    await flip(cardSwitch(el))                      // all shared
    await flip(factSwitch(el, 'Likes tea.'))        // this one private again
    expect(adapter.setFactPrivate).toHaveBeenCalledWith('f1', true)
    expect(factSwitch(el, 'Likes tea.').checked).toBe(true)
    expect(cardSwitch(el).checked).toBe(false)
    expect(el.textContent).toContain('1 of 2 facts is private.')
  })

  it('identity fields show with the always-readable note and carry no switch', async () => {
    const { adapter } = peopleStore()
    setHost({ adapter })
    const { el } = await mount(People)
    expect(el.textContent).toContain('always readable, so every room knows who is speaking')
    expect(el.textContent).toContain('Nickname')
    expect(el.textContent).toContain('@alma')
    expect(el.textContent).toContain('418273650192837465')
    expect(el.querySelectorAll('input[role="switch"]').length).toBe(1)   // only the card switch until facts open
  })

  it('a host without the privacy methods shows no switches', async () => {
    setHost({ adapter: fakeAdapter() })
    const { el } = await mount(People)
    await click(el, 'Found in chats')
    expect(el.querySelector('input[role="switch"]')).toBe(null)
    expect(el.querySelector('input[aria-label="Add a fact"]')).toBe(null)
    expect(el.textContent).not.toContain('always readable')
  })

  it('a host with only one privacy method is refused', () => {
    expect(() => setHost({ adapter: fakeAdapter({ setFactPrivate: async () => ({}) }) })).toThrow(/setPersonPrivate/)
  })
})

function youStore() {
  const db = {
    sections: [{ id: 'about', name: 'About me', starting_page: '' }],
    allowed_channels: [],
    facts: ['a', 'b', 'c'].map((k, i) => ({
      id: k, section: 'about', fact: 'Fact ' + k + '.', quote: 'q', said_on: '2026-10-0' + (i + 1), status: 'automatic',
      private: k !== 'c', source: { site: 'claude', title: 'A chat', conversation_id: 'c1', message_id: 'm' + k },
    })),
  }
  const view = () => structuredClone(db)
  const changeNotebook = vi.fn(async (patch) => {
    if (patch.op === 'set_all_private') {
      db.all_private = patch.private
      for (const f of db.facts) f.private = patch.private
    } else if (patch.op === 'set_private') {
      db.facts.find((f) => f.id === patch.id).private = patch.private
    }
    return view()
  })
  return { db, adapter: { readNotebook: async () => view(), changeNotebook } }
}

describe('You: all-facts switch', () => {
  const youSwitch = (el) => el.querySelector('input[role="switch"][aria-label="All your facts private"]')
  const factToggle = (el, id) => [...el.querySelectorAll('li')].find((li) => li.textContent.includes('Fact ' + id + '.'))
    .querySelector('input[role="switch"]')

  async function mountYou(adapter) {
    manifest.setup({ adapter })
    const { default: You } = await manifest.routes[0].load()
    return mount(You)
  }

  it('starts All private with no saved default and counts the facts that differ', async () => {
    const { adapter } = youStore()
    const { el, unmount } = await mountYou(adapter)
    try {
      expect(youSwitch(el).checked).toBe(true)
      expect(el.textContent).toContain('All private')
      expect(el.textContent).toContain('New facts start private. 1 of 3 facts is shared.')
    } finally { await unmount() }
  })

  it('flips every fact and the default, keeps a single override, and survives a reload', async () => {
    const { db, adapter } = youStore()
    const first = await mountYou(adapter)
    await flip(youSwitch(first.el))
    expect(adapter.changeNotebook).toHaveBeenCalledWith({ op: 'set_all_private', private: false })
    expect(first.el.textContent).toContain('All shared')
    expect(first.el.textContent).toContain('New facts start shared. 0 of 3 facts are private.')
    await flip(factToggle(first.el, 'a'))
    expect(adapter.changeNotebook).toHaveBeenLastCalledWith({ op: 'set_private', id: 'a', private: true })
    expect(first.el.textContent).toContain('1 of 3 facts is private.')
    await first.unmount()
    document.body.innerHTML = ''

    expect(db.all_private).toBe(false)
    const again = await mountYou(adapter)
    try {
      expect(youSwitch(again.el).checked).toBe(false)
      expect(factToggle(again.el, 'a').checked).toBe(true)
      expect(factToggle(again.el, 'b').checked).toBe(false)
      expect(again.el.textContent).toContain('1 of 3 facts is private.')
    } finally { await again.unmount() }
  })
})
