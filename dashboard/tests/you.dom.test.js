// @vitest-environment jsdom
// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
import { expect, it, vi } from 'vitest'
import { act } from 'react'
import { mount, click } from './helpers.jsx'
import manifest from '../you-manifest.js'

it('shows a sourced automatic fact and saves a named starting page section', async () => {
  const section = { id: 'about', name: 'About me', private: false, starting_page: '' }
  const notebook = {
    sections: [section],
    excluded_channels: [],
    facts: [{
      id: 'f1', section: 'about', fact: 'Keeps bees.', quote: 'I keep bees.',
      said_on: '2026-10-01', status: 'automatic',
      source: { site: 'claude', title: 'A chat', conversation_id: 'c1', message_id: 'm1' },
    }],
  }
  const changeNotebook = vi.fn(async patch => ({
    ...notebook,
    sections: [{ ...section, starting_page: patch.text }],
  }))
  manifest.setup({ adapter: { readNotebook: async () => notebook, changeNotebook } })
  const { default: You } = await manifest.routes[0].load()
  const { el, unmount } = await mount(You)
  try {
    expect(el.textContent).toContain('2026-10-01 · claude · A chat · Automatic')
    const input = el.querySelector('textarea[aria-label="Starting page for About me"]')
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(input, 'My opening notes.')
      input.dispatchEvent(new Event('input', { bubbles: true }))
    })
    await click(el, 'Save starting page')
    expect(changeNotebook).toHaveBeenCalledWith({ op: 'save_starting_page', id: 'about', text: 'My opening notes.' })
    expect(el.querySelector('section form button:last-child').disabled).toBe(true)
  } finally {
    await unmount()
    el.remove()
  }
})
