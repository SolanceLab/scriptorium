// @vitest-environment jsdom
// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
import { expect, it, vi } from 'vitest'
import { mount, click } from './helpers.jsx'
import manifest from '../you-manifest.js'

const fact = check => ({
  id: 'f1', section: 'about', fact: 'Feels settled.', quote: 'I lost my footing.',
  said_on: '2026-10-01', status: 'automatic', check,
  source: { site: 'claude', title: 'A chat', conversation_id: 'c1', message_id: 'm1' },
})
const notebook = check => ({
  sections: [{ id: 'about', name: 'About me', private: false, starting_page: '' }],
  allowed_channels: [],
  facts: [fact(check)],
})
const panel = el => el.querySelector('section[aria-labelledby="to-check"]')

async function show(check, changeNotebook = vi.fn()) {
  manifest.setup({ adapter: { readNotebook: async () => notebook(check), changeNotebook } })
  const { default: You } = await manifest.routes[0].load()
  return mount(You)
}

it('lists a doubted fact under To check, and Keep takes it off the list', async () => {
  const changeNotebook = vi.fn(async () => notebook({ state: 'ok', why: 'kept by you', checked_on: '2026-10-02' }))
  const { el, unmount } = await show({ state: 'doubt', why: 'The quote says the opposite.', checked_on: '2026-10-02' }, changeNotebook)
  try {
    const text = panel(el).textContent
    for (const part of ['To check', 'Feels settled.', 'I lost my footing.', 'The quote says the opposite.']) {
      expect(text).toContain(part)
    }
    expect([...panel(el).querySelectorAll('button')].map(b => b.textContent)).toEqual(['Keep', 'Edit', 'Remove'])
    expect(el.textContent).toContain('Automatic · to check')
    await click(panel(el), 'Keep')
    expect(changeNotebook).toHaveBeenCalledWith({ op: 'keep_fact', id: 'f1' })
    expect(panel(el)).toBeNull()
    expect(el.textContent).not.toContain('to check')
    expect(el.textContent).toContain('Feels settled.')
  } finally {
    await unmount()
    el.remove()
  }
})

it('shows no panel when no fact is doubted', async () => {
  for (const check of [undefined, { state: 'ok', why: 'Same meaning.', checked_on: '2026-10-02' }]) {
    const { el, unmount } = await show(check)
    try {
      expect(el.textContent).toContain('Feels settled.')
      expect(panel(el)).toBeNull()
      expect(el.textContent).not.toContain('To check')
    } finally {
      await unmount()
      el.remove()
    }
  }
})
