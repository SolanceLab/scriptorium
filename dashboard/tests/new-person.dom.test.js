// @vitest-environment jsdom
// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
import { beforeEach, expect, it } from 'vitest'
import { resetHost, setHost } from '../host.js'
import { ANN, mount, fakeAdapter, click } from './helpers.jsx'
import People from '../pages/People.jsx'

beforeEach(() => { document.body.innerHTML = ''; resetHost() })

const fact = (n) => ({ fact: `Fact ${n}.`, quote: `quote ${n}`, said_on: '2026-04-03', conversation_id: 'c1' })
const NEW = { id: 5, n: 5, kind: 'person', person_id: 'nate', person_name: 'Nate', mentions: 4, status: 'pending',
  value: { name: 'Nate', facts: [fact(1), fact(2), fact(3), fact(4)] } }

it('shows a new person, and Add card puts the card in the list', async () => {
  let added = false
  const adapter = fakeAdapter({
    listSuggestions: async () => ({ suggestions: [NEW] }),
    listPeople: async () => ({ people: added ? [ANN, { ...ANN, id: 'nate', name: 'Nate' }] : [ANN] }),
    decideSuggestion: async () => { added = true },
  })
  setHost({ adapter })
  const { el } = await mount(People)
  for (const text of ['New person', 'Nate', 'Mentioned in 4 notes', 'Fact 3.', 'quote 3', 'Dismiss', '1 of 1 person shown']) expect(el.textContent).toContain(text)
  expect(el.textContent).not.toContain('Fact 4.')
  await click(el, 'Add card')
  expect(el.textContent).toContain('2 of 2 people shown')
  expect(el.textContent).not.toContain('New person')
})
