// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
// The host contract for the People page. A host calls setHost({ adapter, labels })
// once (the manifest's setup(host) does it) before the page renders. See HOST.md.

export const DEFAULT_LABELS = {
  titleLead: 'Your',
  titleEmphasis: 'people',
  subtitle: "Who's in your world, and who's around them.",
  dateExample: 'met them',
}

export const DEFAULT_CAPABILITIES = { editCards: true, links: true }

/**
 * @typedef {Object} PeopleAdapter  every method returns a Promise; see HOST.md for shapes
 * @property {() => Promise<{people: Object[]}>} listPeople
 * @property {(payload: Object) => Promise<any>} createPerson
 * @property {(id: string, patch: Object) => Promise<any>} updatePerson
 * @property {(id: string) => Promise<{person: Object}>} deletePerson
 * @property {(id: string) => Promise<{links: Object[]}>} listLinks
 * @property {(id: string, link: {other_id: string, relation: string, inverse_relation?: string}) => Promise<any>} addLink
 * @property {(linkId: string) => Promise<any>} removeLink
 * @property {() => Promise<{suggestions: Object[]}>} listSuggestions
 * @property {(id: string, decision: 'accept'|'dismiss') => Promise<any>} decideSuggestion
 * @property {(personId: string) => Promise<{facts: Object[]}>} listFacts
 * @property {(id: string, text: string) => Promise<any>} editFact
 * @property {(id: string) => Promise<any>} removeFact
 * @property {(id: string, value: boolean) => Promise<any>} [setFactPrivate]  optional, with setPersonPrivate
 * @property {(personId: string, value: boolean) => Promise<any>} [setPersonPrivate]  optional: the card's one switch
 * @property {(personId: string, text: string) => Promise<any>} [addFact]  optional: a note typed by the owner
 * @property {(personId: string, facts: Object[]) => Promise<any>} [restoreFacts]  optional: Undo's second try adds only the missing items
 * @property {(messageId: string) => any} [openMessage]  optional: show the whole chat message behind a quote
 */

const METHODS = ['listPeople', 'createPerson', 'updatePerson', 'deletePerson', 'listLinks', 'addLink', 'removeLink',
  'listSuggestions', 'decideSuggestion', 'listFacts', 'editFact', 'removeFact']

// Optional: the Private switches on a card. See HOST.md.
export const PRIVACY_METHODS = ['setFactPrivate', 'setPersonPrivate']

// Optional: the Allowed rooms grid on the You page (all three or none). See HOST.md.
export const ROOM_METHODS = ['listRooms', 'setRoomPrivate', 'clearOldNames']

/** Checks the optional rooms methods on a You (or shared) adapter. */
export function checkRoomsAdapter(adapter) {
  if (!adapter || typeof adapter !== 'object') return
  const present = ROOM_METHODS.filter((m) => typeof adapter[m] === 'function')
  if (present.length > 0 && present.length < ROOM_METHODS.length) {
    const missing = ROOM_METHODS.filter((m) => !present.includes(m))
    throw new Error('Rooms adapter is missing: ' + missing.join(', '))
  }
  if (adapter.roomsPageUrl !== undefined && typeof adapter.roomsPageUrl !== 'string') {
    throw new Error('Rooms adapter roomsPageUrl must be a string.')
  }
}

/** Checks a You module host ({ adapter, roomsPageUrl? }). */
export function checkYouHost(host) {
  if (typeof host?.adapter?.readNotebook !== 'function' || typeof host.adapter.changeNotebook !== 'function') {
    throw new Error('The You adapter needs readNotebook and changeNotebook.')
  }
  checkRoomsAdapter(host.adapter)
  if (host.roomsPageUrl !== undefined && typeof host.roomsPageUrl !== 'string') {
    throw new Error('You host roomsPageUrl must be a string.')
  }
  return host
}

let current = null

/** @param {{adapter: PeopleAdapter, labels?: Object, capabilities?: {editCards?: boolean, links?: boolean}}} host */
export function setHost(host) {
  if (!host || typeof host !== 'object' || !host.adapter) {
    throw new Error('setHost needs { adapter, labels? } — the People module has no connection without an adapter.')
  }
  const missing = METHODS.filter((m) => typeof host.adapter[m] !== 'function')
  if (missing.length) throw new Error('People adapter is missing: ' + missing.join(', '))
  // The privacy pair is optional (a host without it shows no Private switches), but one without the other is a mistake.
  const privacy = PRIVACY_METHODS.filter((m) => typeof host.adapter[m] === 'function')
  if (privacy.length === 1) throw new Error('People adapter is missing: ' + PRIVACY_METHODS.find((m) => !privacy.includes(m)))
  checkRoomsAdapter(host.adapter)
  // capabilities is optional; a host that omits it (or a key) gets everything on.
  current = { ...host, labels: { ...DEFAULT_LABELS, ...(host.labels || {}) }, capabilities: { ...DEFAULT_CAPABILITIES, ...(host.capabilities || {}) } }
  return current
}

/** React hook: the host the module was given. Throws if setHost was never called. */
export function useHost() {
  if (!current) {
    throw new Error('People module: no host set. Call manifest.setup(host) or setHost({ adapter, labels }) before rendering the page.')
  }
  return current
}

/** For tests: forget the current host. */
export function resetHost() {
  current = null
}
