// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
import { checkYouHost } from './host.js'

let current = null

export function useYouAdapter() {
  if (!current) throw new Error('Set up the You module before rendering it.')
  return current.adapter
}

export function useYouHost() {
  if (!current) throw new Error('Set up the You module before rendering it.')
  return current
}

export default {
  id: 'you',
  label: 'You',
  description: 'Your starting page and facts from your chats.',
  nav: { items: [{ path: 'you', label: 'You' }] },
  routes: [{ path: 'you', load: () => import('./pages/You.jsx') }],
  defaultEnabled: true,
  setup(host) {
    current = checkYouHost(host)
  },
}
