// @vitest-environment jsdom
// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
import { beforeEach, expect, it, vi, describe } from 'vitest'
import { act } from 'react'
import { mount, fakeAdapter, click } from './helpers.jsx'
import { resetHost, setHost } from '../host.js'
import manifest from '../you-manifest.js'

const ROOMS = [
  {
    id: 'r-local',
    name: 'Claude Code · Desk Mac',
    app: 'Claude Code',
    computer: 'Desk Mac',
    kind: 'local',
    private: true,
    last_seen: '2026-12-07T17:52:00+07:00',
    agents: [{ id: 'agt-1', name: 'Wren' }, { id: 'agt-2', name: 'Sable' }],
  },
  {
    id: 'r-remote',
    name: 'Phone via tunnel',
    app: 'Phone assistant',
    computer: '',
    kind: 'remote',
    private: false,
    last_seen: null,
    agents: [{ id: 'agt-3', name: 'Pip' }],
  },
]

const baseNotebook = (allowed_channels = []) => ({
  sections: [{ id: 'about', name: 'About me', starting_page: '' }],
  allowed_channels,
  all_private: true,
  facts: [{
    id: 'f1', section: 'about', fact: 'Keeps bees.', quote: 'I keep bees.',
    said_on: '2026-10-01', status: 'automatic', private: true,
    source: { site: 'claude', title: 'A chat', conversation_id: 'c1', message_id: 'm1' },
  }],
})

async function renderYou(adapterOverrides = {}, allowedChannels = []) {
  let doc = baseNotebook(allowedChannels)
  const changeNotebook = vi.fn(async patch => {
    if (patch.op === 'set_allowed_channels') doc = { ...doc, allowed_channels: patch.channels }
    return structuredClone(doc)
  })
  const adapter = {
    readNotebook: vi.fn(async () => structuredClone(doc)),
    changeNotebook,
    ...adapterOverrides,
  }
  manifest.setup({ adapter })
  const { default: You } = await manifest.routes[0].load()
  const mounted = await mount(You)
  return { ...mounted, adapter }
}

const section = el => el.querySelector('section[aria-labelledby="allowed-rooms"]')

beforeEach(() => { document.body.innerHTML = ''; resetHost() })

describe('You: Allowed rooms grid', () => {
  it('renders rooms in a compact multi-column grid with local/remote tags and footer link', async () => {
    const { el, unmount } = await renderYou({
      listRooms: vi.fn(async () => ({ rooms: structuredClone(ROOMS), old_names: [] })),
      setRoomPrivate: vi.fn(async (id, on) => ({ id, private: on })),
      clearOldNames: vi.fn(async () => ({})),
      roomsPageUrl: 'http://127.0.0.1:8765/antechamber/rooms/page',
    })
    try {
      const panel = section(el)
      const grid = panel.querySelector('ul')
      expect(grid.className).toContain('grid-cols-1')
      expect(grid.className).toContain('sm:grid-cols-2')
      expect(grid.className).toContain('lg:grid-cols-3')
      const items = [...grid.querySelectorAll('li')]
      expect(items.length).toBe(2)

      expect(items[0].textContent).toContain('Claude Code · Desk Mac')
      expect(items[0].textContent).toContain('local')
      expect(items[0].querySelector('input[type="checkbox"]').checked).toBe(true)

      expect(items[1].textContent).toContain('Phone via tunnel')
      expect(items[1].textContent).toContain('remote')
      expect(items[1].querySelector('input[type="checkbox"]').checked).toBe(false)

      expect(panel.textContent).toContain('To add a room, connect its app. Manage keys in Rooms.')
      const link = panel.querySelector('a')
      expect(link.textContent).toBe('Rooms')
      expect(link.getAttribute('href')).toBe('http://127.0.0.1:8765/antechamber/rooms/page')
    } finally { await unmount() }
  })

  it('renders Rooms as plain text under the grid when roomsPageUrl is omitted', async () => {
    const { el, unmount } = await renderYou({
      listRooms: vi.fn(async () => ({ rooms: structuredClone(ROOMS), old_names: [] })),
      setRoomPrivate: vi.fn(async (id, on) => ({ id, private: on })),
      clearOldNames: vi.fn(async () => ({})),
    })
    try {
      const panel = section(el)
      expect(panel.textContent).toContain('To add a room, connect its app. Manage keys in Rooms.')
      expect(panel.querySelector('a')).toBeNull()
    } finally { await unmount() }
  })

  it('ticking calls setRoomPrivate, keeps agents intact, and does not expand details', async () => {
    const setRoomPrivate = vi.fn(async (id, on) => ({ id, name: 'Phone via tunnel', app: 'Phone assistant', kind: 'remote', private: on }))
    const { el, unmount } = await renderYou({
      listRooms: vi.fn(async () => ({ rooms: structuredClone(ROOMS), old_names: [] })),
      setRoomPrivate,
      clearOldNames: vi.fn(async () => ({})),
    })
    try {
      const panel = section(el)
      const box = panel.querySelector('input[aria-label="Phone via tunnel: may see private facts"]')
      expect(box.checked).toBe(false)
      await act(async () => { box.click() })
      await act(async () => {})
      expect(setRoomPrivate).toHaveBeenCalledWith('r-remote', true)
      expect(box.checked).toBe(true)
      // Ticking never expands the details drawer.
      expect(panel.querySelector('#room-details-r-remote')).toBeNull()
      // Expanding afterwards still shows the original agents even though setRoomPrivate omitted them.
      const chevron = panel.querySelector('button[aria-label="Details for Phone via tunnel"]')
      await act(async () => { chevron.click() })
      expect(panel.querySelector('#room-details-r-remote').textContent).toContain('Agents: Pip')
    } finally { await unmount() }
  })

  it('reverts the tick and shows a plain error when setRoomPrivate fails', async () => {
    const setRoomPrivate = vi.fn(async () => { throw new Error('Engine refused the change') })
    const { el, unmount } = await renderYou({
      listRooms: vi.fn(async () => ({ rooms: structuredClone(ROOMS), old_names: [] })),
      setRoomPrivate,
      clearOldNames: vi.fn(async () => ({})),
    })
    try {
      const panel = section(el)
      const box = panel.querySelector('input[aria-label="Phone via tunnel: may see private facts"]')
      const localBox = panel.querySelector('input[aria-label="Claude Code · Desk Mac: may see private facts"]')
      await act(async () => { box.click() })
      await act(async () => {})
      expect(setRoomPrivate).toHaveBeenCalledWith('r-remote', true)
      expect(box.checked).toBe(false)
      expect(localBox.checked).toBe(true)
      const alert = panel.querySelector('[role="alert"]')
      expect(alert).not.toBeNull()
      expect(alert.textContent).toContain('Engine refused the change')
    } finally { await unmount() }
  })

  it('chevron expands details (app, computer, last seen, agents, remote warning) without ticking', async () => {
    const setRoomPrivate = vi.fn(async () => ({}))
    const { el, unmount } = await renderYou({
      listRooms: vi.fn(async () => ({ rooms: structuredClone(ROOMS), old_names: [] })),
      setRoomPrivate,
      clearOldNames: vi.fn(async () => ({})),
    })
    try {
      const panel = section(el)
      const localBtn = panel.querySelector('button[aria-label="Details for Claude Code · Desk Mac"]')
      const remoteBtn = panel.querySelector('button[aria-label="Details for Phone via tunnel"]')
      expect(localBtn.getAttribute('aria-expanded')).toBe('false')
      expect(panel.textContent).not.toContain('App: Claude Code')

      await act(async () => { localBtn.click() })
      expect(localBtn.getAttribute('aria-expanded')).toBe('true')
      const localDetails = panel.querySelector('#room-details-r-local').textContent
      expect(localDetails).toContain('App: Claude Code')
      expect(localDetails).toContain('Computer: Desk Mac')
      expect(localDetails).toContain('Last seen 7 Dec 2026, 17:52')
      expect(localDetails).toContain('Agents: Wren, Sable')
      expect(localDetails).not.toContain('Reached through your tunnel')

      await act(async () => { remoteBtn.click() })
      expect(remoteBtn.getAttribute('aria-expanded')).toBe('true')
      const remoteDetails = panel.querySelector('#room-details-r-remote').textContent
      expect(remoteDetails).toContain('App: Phone assistant')
      expect(remoteDetails).toContain('Not seen yet')
      expect(remoteDetails).toContain('Agents: Pip')
      expect(remoteDetails).toContain("Reached through your tunnel. Anyone holding this room's key could read what it reads.")

      // Clicking the same chevron collapses it again.
      await act(async () => { remoteBtn.click() })
      expect(remoteBtn.getAttribute('aria-expanded')).toBe('false')
      expect(panel.querySelector('#room-details-r-remote')).toBeNull()

      expect(setRoomPrivate).not.toHaveBeenCalled()
    } finally { await unmount() }
  })

  it('shows old typed names from engine and legacy notebook once, and clears both on Clear', async () => {
    const clearOldNames = vi.fn(async () => ({}))
    const { el, unmount, adapter } = await renderYou({
      listRooms: vi.fn(async () => ({ rooms: structuredClone(ROOMS), old_names: ['desktop', 'phone'] })),
      setRoomPrivate: vi.fn(async (id, on) => ({ id, private: on })),
      clearOldNames,
    }, ['study', 'desktop'])
    try {
      const panel = section(el)
      expect(panel.textContent).toContain('From your old list, not connected')
      // Deduplicated: desktop appears once alongside phone and study.
      const chips = [...panel.querySelectorAll('div.border-t li')].map(li => li.textContent)
      expect(chips).toEqual(['desktop', 'phone', 'study'])
      await click(panel, 'Clear')
      expect(clearOldNames).toHaveBeenCalledTimes(1)
      expect(adapter.changeNotebook).toHaveBeenCalledWith({ op: 'set_allowed_channels', channels: [] })
      expect(panel.textContent).not.toContain('From your old list, not connected')
    } finally { await unmount() }
  })

  it('degrades cleanly without listRooms and shows no grid', async () => {
    const { el, unmount } = await renderYou({}, ['legacy-room'])
    try {
      const panel = section(el)
      expect(panel.textContent).toContain('Rooms are managed by the engine')
      expect(panel.querySelector('input[type="checkbox"]')).toBeNull()
      expect(panel.querySelector('textarea')).toBeNull()
      expect(panel.textContent).toContain('From your old list, not connected')
      expect(panel.textContent).toContain('legacy-room')
    } finally { await unmount() }
  })

  it('shows empty and engine-down states while keeping the notebook facts visible', async () => {
    const empty = await renderYou({
      listRooms: vi.fn(async () => ({ rooms: [], old_names: [] })),
      setRoomPrivate: vi.fn(async () => ({})),
      clearOldNames: vi.fn(async () => ({})),
    })
    try {
      expect(section(empty.el).textContent).toContain('No rooms are connected yet.')
      expect(empty.el.textContent).toContain('Keeps bees.')
    } finally { await empty.unmount() }

    document.body.innerHTML = ''
    const down = await renderYou({
      listRooms: vi.fn(async () => { throw new Error('ECONNREFUSED') }),
      setRoomPrivate: vi.fn(async () => ({})),
      clearOldNames: vi.fn(async () => ({})),
    })
    try {
      expect(section(down.el).querySelector('[role="alert"]').textContent).toContain('Your engine is not answering')
      expect(down.el.textContent).toContain('Keeps bees.')
    } finally { await down.unmount() }
  })

  it('refuses a half-implemented rooms adapter in both you-manifest.setup and setHost', () => {
    expect(() => manifest.setup({
      adapter: { readNotebook: async () => ({}), changeNotebook: async () => ({}), listRooms: async () => ({}) },
    })).toThrow(/setRoomPrivate/)
    expect(() => manifest.setup({
      adapter: {
        readNotebook: async () => ({}), changeNotebook: async () => ({}),
        listRooms: async () => ({}), setRoomPrivate: async () => ({}), clearOldNames: async () => ({}),
        roomsPageUrl: 123,
      },
    })).toThrow(/roomsPageUrl/)
    expect(() => setHost({
      adapter: fakeAdapter({ listRooms: async () => ({}) }),
    })).toThrow(/setRoomPrivate/)
  })
})
