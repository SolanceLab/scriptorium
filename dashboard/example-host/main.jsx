// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
import { useState, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import manifest from '../manifest.js'
import you from '../you-manifest.js'
import { createLocalFilesAdapter, LOCAL_CAPABILITIES } from '../adapters/local-files.js'

// The page talks to its own address under /api; serve.mjs answers from your card files, the nightly folder and the engine.
const modules = [manifest, you]
const roomsPageUrl = document.querySelector('meta[name="rooms-page-url"]')?.getAttribute('content') || undefined
const host = { adapter: createLocalFilesAdapter({ baseUrl: '/api', rooms: Boolean(roomsPageUrl), roomsPageUrl }), labels: {}, capabilities: LOCAL_CAPABILITIES }
for (const module of modules) module.setup(host)
const current = window.location.pathname === '/you' ? you : manifest
document.title = current.label

function Shell() {
  const [Page, setPage] = useState(null)
  useEffect(() => {
    let live = true
    current.routes[0].load().then((m) => { if (live) setPage(() => m.default) })
    return () => { live = false }
  }, [])
  return <div className="max-w-5xl mx-auto px-4 sm:px-8 py-8">
    <nav aria-label="Dashboard" className="mb-6 flex gap-4 border-b border-[color:var(--rule-mid)]">
      {modules.map(module => (
        <a key={module.id} href={'/' + module.nav.items[0].path} aria-current={current === module ? 'page' : undefined}
          className="inline-flex min-h-[44px] items-center px-3 text-sm text-[color:var(--page-dim)] aria-[current=page]:text-[color:var(--page)]">
          {module.label}
        </a>
      ))}
    </nav>
    {Page ? <Page /> : null}
  </div>
}

createRoot(document.getElementById('root')).render(<Shell />)
