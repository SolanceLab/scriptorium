// @vitest-environment jsdom
// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
import { expect, it, vi } from 'vitest'
import { act } from 'react'
import { mount } from './helpers.jsx'
import manifest from '../you-manifest.js'

const fact = (id, extra) => ({
  id, section: 'about', fact: 'Fact ' + id + '.', quote: 'Quote ' + id + '.', status: 'automatic', private: true,
  recorded_on: '2026-10-09',
  source: { site: 'claude', title: 'Chat ' + id, conversation_id: 'c-' + id, message_id: 'm' }, ...extra,
})
const notebook = {
  sections: [{ id: 'about', name: 'About me', starting_page: '' }, { id: 'work', name: 'Work', starting_page: '' }],
  allowed_channels: [],
  facts: [
    fact('a', { said_on: '2026-10-02' }),
    fact('b', { said_on: '2026-10-01', section: 'work', private: false,
      source: { site: 'chatgpt', title: 'Chat b', conversation_id: 'c-b', message_id: 'm' } }),
    // No said_on: ordered by the day it was recorded.
    fact('c', { check: { state: 'doubt', why: 'No.', checked_on: '2026-10-03' },
      source: { site: 'grok', title: 'Chat c', conversation_id: 'c-c', message_id: 'm' } }),
  ],
}

const list = el => el.querySelector('section[aria-labelledby="facts"]')
const shown = el => [...list(el).querySelectorAll('li')].map(li => li.textContent.match(/Fact (\w)\./)[1]).join('')

async function choose(el, label, value) {
  const select = el.querySelector(`select[aria-label="${label}"]`)
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set.call(select, value)
    select.dispatchEvent(new Event('change', { bubbles: true }))
  })
}

async function show(changeNotebook = vi.fn()) {
  manifest.setup({ adapter: { readNotebook: async () => notebook, changeNotebook } })
  const { default: You } = await manifest.routes[0].load()
  return mount(You)
}

it('filters by category, To check and visibility, and orders by date', async () => {
  const { el, unmount } = await show()
  try {
    expect(shown(el)).toBe('cab')
    await choose(el, 'Order facts', 'oldest')
    expect(shown(el)).toBe('bac')
    await choose(el, 'Filter by category', 'section:work')
    expect(shown(el)).toBe('b')
    await choose(el, 'Filter by category', 'check')
    expect(shown(el)).toBe('c')
    await choose(el, 'Filter by category', 'all')
    await choose(el, 'Filter by visibility', 'public')
    expect(shown(el)).toBe('b')
    await choose(el, 'Filter by visibility', 'private')
    expect(shown(el)).toBe('ac')
    expect(list(el).textContent).toContain('Category: About me')
  } finally {
    await unmount()
    el.remove()
  }
})

it('switches a fact through set_private and links its chat', async () => {
  const changeNotebook = vi.fn(async patch => ({
    ...notebook, facts: notebook.facts.map(f => f.id === patch.id ? { ...f, private: patch.private } : f),
  }))
  const { el, unmount } = await show(changeNotebook)
  try {
    const row = id => [...list(el).querySelectorAll('li')].find(li => li.textContent.includes('Fact ' + id + '.'))
    const toggle = id => row(id).querySelector('input[role="switch"]')
    expect([toggle('a').checked, toggle('a').parentElement.textContent]).toEqual([true, 'Private'])
    expect([toggle('b').checked, toggle('b').parentElement.textContent]).toEqual([false, 'Public'])
    await act(async () => { toggle('a').click() })
    expect(changeNotebook).toHaveBeenLastCalledWith({ op: 'set_private', id: 'a', private: false })
    expect(toggle('a').parentElement.textContent).toBe('Public')
    await act(async () => { toggle('b').click() })
    expect(changeNotebook).toHaveBeenLastCalledWith({ op: 'set_private', id: 'b', private: true })

    const link = row('a').querySelector('a')
    expect([link.getAttribute('href'), link.getAttribute('rel'), link.getAttribute('target'), link.textContent])
      .toEqual(['https://claude.ai/chat/c-a', 'noopener noreferrer', '_blank', 'Chat a'])
    expect(row('b').querySelector('a').getAttribute('href')).toBe('https://chatgpt.com/c/c-b')
    expect(row('c').querySelector('a')).toBeNull()
    expect(row('c').textContent).toContain('Chat c')
    expect(el.querySelector('input[type="checkbox"]:not([role="switch"])')).toBeNull()
  } finally {
    await unmount()
    el.remove()
  }
})

it('renders Allowed rooms and saves allowed_channels', async () => {
  const changeNotebook = vi.fn(async patch => ({
    ...notebook,
    allowed_channels: patch.channels,
  }))
  const { el, unmount } = await show(changeNotebook)
  try {
    expect(el.textContent).toContain('Allowed rooms')
    const box = [...el.querySelectorAll('label')].find(l => l.textContent.includes('Allowed rooms')).querySelector('textarea')
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(box, 'desktop\nstudy\ndesktop')
      box.dispatchEvent(new Event('input', { bubbles: true }))
    })
    const btn = [...el.querySelectorAll('button')].find(b => b.textContent === 'Save rooms')
    await act(async () => { btn.click() })
    expect(changeNotebook).toHaveBeenCalledWith({ op: 'set_allowed_channels', channels: ['desktop', 'study'] })
  } finally {
    await unmount()
    el.remove()
  }
})
