# People page: host contract

The companion You page has its own manifest at `dashboard/you-manifest.js` and
the route `you`. Its adapter implements `readNotebook()` and
`changeNotebook(patch)`, both returning `{ sections, facts, allowed_channels, all_private }`.
The example host registers both modules. Its You adapter calls `GET /api/you`
and `PATCH /api/you`, which use the same notebook store as the command line.
Each fact carries `private` (true or false; a fact without it is private), and
`{ op: 'set_private', id, private }` changes it. The notebook also returns
`all_private`, the saved default every writer gives a new fact (true when
missing); `{ op: 'set_all_private', private }` sets every fact and that default
in one write. A host's recall filter reads the
flag on the fact, not its section: sections only sort, and have no privacy of
their own. Starting pages carry no flag.

Allowed rooms live in the engine per room, not in the notebook. To show the
Allowed rooms grid on the You page, the You adapter also implements the three
rooms methods below (and optionally `roomsPageUrl`). The three methods come
together: a host with none of them shows the plain message "Rooms are managed by
the engine" and no grid, so older hosts keep working; `you-manifest.setup` and
`setHost` refuse a host that implements only some of them. Any old typed names
returned in `old_names` or still left in the notebook's `allowed_channels` are
shown once under "From your old list, not connected", grant nothing, and are
cleared when the owner clicks Clear.

### You rooms methods (optional, all three together)

| Member | Shape |
|---|---|
| `listRooms()` | `Promise<{ rooms: [{ id, name, app, computer, kind: 'local' \| 'remote', private, last_seen, agents: [{ id, name }] }], old_names: string[] }>` |
| `setRoomPrivate(id, on)` | `Promise<Object>` — sets whether room `id` may see private facts (`on` is boolean) and returns the updated room |
| `clearOldNames()` | `Promise<any>` — clears the engine's list of old typed room names |
| `roomsPageUrl` *(optional string)* | Link target for "Rooms" under the grid ("Manage keys in Rooms.") |

The example host supplies the three rooms methods and `roomsPageUrl: '/rooms'`
only when an engine URL is configured (`--rooms-url` or `ANTECHAMBER_URL`);
without one, the You page shows "Rooms are managed by the engine." When an
engine URL is set, it proxies the methods against the engine's local
`/antechamber/rooms` owner routes (`GET /antechamber/rooms`,
`GET /antechamber/rooms/old-names`, `POST /antechamber/rooms/private`,
`POST /antechamber/rooms/old-names/clear`), and serves `GET /rooms` (loopback
only) which requests a one-time page token (`POST /antechamber/rooms/page/token`
with the owner credential) and redirects to
`<engine>/antechamber/rooms/page#t=<token>`. A 401/403 response from the engine
(without `.auth = true`) tells the owner to start the dashboard with
`ANTECHAMBER_OWNER_CREDENTIAL` set, distinct from connection refused or timeout.

The People page is a dashboard module of the Scriptorium room. The host supplies login, look and the connection.

**Security is the host's.** The pages have no login and no access check of their own: they show whatever your adapter returns to whoever can open them. Put them behind your app's login, and keep the owner credential your adapter uses on your server, never in the browser. The example host is the safe default for people without an app; it answers only on this computer.

```js
import manifest from '<module>/dashboard/manifest.js'
manifest.setup({ adapter, labels, capabilities })   // once, before the page renders
```

`setup` calls `setHost` (host.js), which checks every adapter method exists. `useHost()` throws a clear error when no host was set. The page imports nothing from the host app.

## adapter (required)

Every method returns a Promise.

| Method | Returns |
|---|---|
| `listPeople()` | `{ people: [{ id, name, ..., links, all_private?, fact_count?, private_count? }] }`, every person with their `links` included (the House sends `limit=500&include_links=1`). `all_private` is the card's saved default for new facts (true when missing); `fact_count` and `private_count`, when sent, let the card switch show how many facts differ before the facts are opened |
| `createPerson(payload)` | the created person. The same payload the form sends (name, kind, notes, circles, discord_ids, accounts, dates, ...). Undo of a delete sends the removed record plus `confirm_new: true` |
| `updatePerson(id, patch)` | the updated person. The form sends circles, discord_ids, accounts and dates only when they changed |
| `deletePerson(id)` | `{ person }`, the row that was deleted (the page keeps it for Undo) |
| `listLinks(id)` | `{ links: [{ id, relation, other_id, other?: { name } }] }` |
| `addLink(id, { other_id, relation, inverse_relation? })` | the created link |
| `removeLink(linkId)` | anything |
| `listSuggestions()` | `{ suggestions: [...] }`, pending ones only. If this fails the roster still shows |
| `decideSuggestion(id, 'accept' \| 'dismiss')` | anything. After `accept` the page calls `listPeople()` again |
| `listFacts(personId)` | `{ facts: [{ id, fact, said_on, source?, quote?, status?, private }] }`. A fact without `private` is private |
| `editFact(id, text)` | anything. Saves the edited text |
| `removeFact(id)` | anything |
| `setFactPrivate(id, value)` *(optional)* | anything. Sets one fact's `private` flag (`true` or `false`) |
| `setPersonPrivate(personId, value)` *(optional)* | anything. The card's one switch: sets every fact of that person to `value` and saves `value` as the card's default for new facts, in one change |
| `addFact(personId, text)` *(optional)* | anything. Adds a fact typed by hand; it starts as the card's saved default. A host without it shows no Add box |

### Private facts on a card

Each fact from `listFacts` carries `private` (true or false); a fact without it is private. Each person from
`listPeople` carries `all_private`, the card's saved default for new facts (true when missing). Every writer that adds
a fact to a person gives it the card's saved default. A card's identity (name, nicknames, pronouns, accounts and chat
ids) has no flag and is always readable. The two privacy methods come as a pair: a host that has neither shows no
Private switches; `setHost` refuses a host with only one.

### Errors

An adapter may throw an Error with `.auth = true` meaning "not signed in". The page stays quiet on it (no banner). Any other Error shows its `message`.

## capabilities (optional)

A host whose adapter cannot edit cards says so, and the page hides what would fail. Both default to `true`, so a host that omits the field (the House's) shows everything.

| Capability | When `false` |
|---|---|
| `editCards` | no "+ Add person", no Edit or Remove on a card (the adapter's `createPerson`, `updatePerson`, `deletePerson` are never called; they must still exist and may throw) |
| `links` | the adapter's `addLink`, `removeLink` are never called; cards still show the relations they carry |

A suggestion may also have `kind: 'fact'` and `value: { fact, why }` (a fact the nightly run set aside for the owner to check, shown as "Check by hand"). `accept` puts the fact on the person; how is up to the host's own API. Without `kind`, a suggestion is a card field, as before.

A suggestion with `kind: 'person'` proposes someone who has no card: `person_name`, `mentions` (how many notes) and `value: { name, facts: [{ fact, quote, said_on, conversation_id }] }`. The page shows "New person" with up to 3 facts and the buttons Add card and Dismiss, which call `decideSuggestion` with `accept` and `dismiss`. `accept` creates the card.

Facts and suggestions (listing, accepting, editing, removing) are not affected.

## labels (optional)

Host-supplied wording; neutral defaults, so a stranger's host shows no House wording.

| Label | Default |
|---|---|
| `titleLead` | `Your` |
| `titleEmphasis` | `people` |
| `subtitle` | `Who's in your world, and who's around them.` |
| `dateExample` | `met them` (placeholder of the first date row) |

The heading renders `{titleLead} <em>{titleEmphasis}</em>`.
