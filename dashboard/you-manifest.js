// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
let adapter

export function useYouAdapter() {
  if (!adapter) throw new Error('Set up the You module before rendering it.')
  return adapter
}

export default {
  id: 'you',
  label: 'You',
  description: 'Your starting page and facts from your chats.',
  nav: { items: [{ path: 'you', label: 'You' }] },
  routes: [{ path: 'you', load: () => import('./pages/You.jsx') }],
  defaultEnabled: true,
  setup(host) {
    if (typeof host?.adapter?.readNotebook !== 'function' || typeof host.adapter.changeNotebook !== 'function') {
      throw new Error('The You adapter needs readNotebook and changeNotebook.')
    }
    adapter = host.adapter
  },
}
