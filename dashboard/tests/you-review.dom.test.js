// @vitest-environment jsdom
// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
import { expect, it, vi } from 'vitest'
import { mount, click } from './helpers.jsx'
import manifest from '../you-manifest.js'

const fact = (id, extra) => ({
  id, section: 'about', fact: 'Fact ' + id + '.', quote: 'Quote ' + id + '.', status: 'automatic', private: true,
  said_on: '2026-10-01', source: { site: 'claude', title: 'A chat', conversation_id: 'c', message_id: 'm' }, ...extra,
})
const notebook = facts => ({ sections: [{ id: 'about', name: 'About me', starting_page: '' }], allowed_channels: [], facts })
const doubt = { state: 'doubt', why: 'No.', checked_on: '2026-10-02' }
const panel = (el, id) => el.querySelector(`section[aria-labelledby="${id}"]`)
const shown = (el, id) => [...(panel(el, id)?.querySelectorAll('li') || [])]
  .map(li => li.textContent.match(/Fact (\w)\./)[1]).join('')

async function show(facts, changeNotebook = vi.fn()) {
  manifest.setup({ adapter: { readNotebook: async () => notebook(facts), changeNotebook } })
  const { default: You } = await manifest.routes[0].load()
  return mount(You)
}

it('keeps unreviewed facts under To review until Approve, and doubted ones under To check only', async () => {
  const done = fact('b', { reviewed_on: '2026-10-02' })
  const doubted = fact('c', { check: doubt })
  const changeNotebook = vi.fn(async () => notebook([fact('a', { reviewed_on: '2026-10-03' }), done, doubted]))
  const { el, unmount } = await show([fact('a'), done, doubted], changeNotebook)
  try {
    expect(panel(el, 'to-review').querySelector('h2').textContent).toBe('To review · 1')
    expect([shown(el, 'to-check'), shown(el, 'to-review'), shown(el, 'facts')]).toEqual(['c', 'a', 'b'])
    expect([...panel(el, 'to-review').querySelectorAll('button')].map(b => b.textContent))
      .toEqual(['Approve', 'Edit', 'Remove'])
    expect(panel(el, 'to-review').querySelector('input[role="switch"]')).not.toBeNull()
    expect(panel(el, 'to-review').querySelector('select[aria-label="Move fact to section"]')).not.toBeNull()
    expect(panel(el, 'facts').textContent).not.toContain('Approve')
    await click(panel(el, 'to-review'), 'Approve')
    expect(changeNotebook).toHaveBeenCalledWith({ op: 'approve_fact', id: 'a' })
    expect(panel(el, 'to-review')).toBeNull()
    expect(shown(el, 'facts')).toBe('ab')
  } finally {
    await unmount()
    el.remove()
  }
})

it('lists an approved fact that is later doubted under To check only', async () => {
  const { el, unmount } = await show([fact('a', { reviewed_on: '2026-10-02', check: doubt })])
  try {
    expect([shown(el, 'to-check'), shown(el, 'to-review'), shown(el, 'facts')]).toEqual(['a', '', ''])
    expect(panel(el, 'facts').textContent).toContain('No facts to show.')
  } finally {
    await unmount()
    el.remove()
  }
})

it('says so in Facts when nothing is reviewed yet', async () => {
  const { el, unmount } = await show([fact('a')])
  try {
    expect(panel(el, 'facts').textContent).toContain('No reviewed facts yet. Approve facts in To review to see them here.')
  } finally {
    await unmount()
    el.remove()
  }
})
