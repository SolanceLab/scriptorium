// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
// A person's notes grow by prepending dated entries ("[2026-10-14] ...") at the
// top, so the newest — including corrections — sit first and the original,
// undated text sits last. For reading, show them newest first by date, and the
// original text last. Display only: the stored notes are never reordered.
const DATED = /^\s*\[\d{4}-\d{2}-\d{2}\]/

export function notesNewestFirst(notes) {
  if (!notes || !notes.trim()) return ''
  const lines = notes.split('\n')
  const head = []
  const entries = []
  let afterBlank = false
  for (const line of lines) {
    if (DATED.test(line)) { entries.push([line]); afterBlank = false }
    else if (entries.length && !afterBlank) {
      if (!line.trim()) afterBlank = true
      else entries[entries.length - 1].push(line)
    } else if (line.trim() || head.length) head.push(line)
  }
  // Same-day entries keep stored order: a prepended line sits above older ones, so it is newer.
  const ordered = entries
    .map((e, i) => ({ text: e.join('\n').trimEnd(), date: e[0].trim().slice(1, 11), i }))
    .sort((a, b) => (a.date === b.date ? a.i - b.i : a.date < b.date ? 1 : -1))
    .map(e => e.text)
  const original = head.join('\n').trim()
  return [...ordered, ...(original ? [original] : [])].join('\n\n')
}

// A card's items: authored (written by the owner or an agent) or found in chats. An item with no origin is from chats.
export const isAuthored = (item) => item.origin === 'authored'

// Newest first by said_on. An undated item sorts with the oldest date listed above it, so it never passes another
// undated item; with no date above it, it stays at the top. Equal dates keep the order the host sent.
export function itemsNewestFirst(items) {
  let oldest = ''
  const dated = items.map((item) => {
    const date = String(item.said_on || '')
    if (date && (!oldest || date < oldest)) oldest = date
    return { item, date: date || oldest }
  })
  // Array sort is stable, so equal dates stay as they came.
  const sorted = dated.filter((d) => d.date).sort((a, b) => (a.date === b.date ? 0 : a.date < b.date ? 1 : -1))
  return [...dated.filter((d) => !d.date), ...sorted].map((d) => d.item)
}

// "by <name>": the owner's display name, else the agent's name when the host gave one, else its id.
export function authorName(item, labels = {}) {
  const author = item.author || 'owner'
  if (author === 'owner') return labels.ownerName || 'you'
  return (labels.agents && labels.agents[author]) || author
}
