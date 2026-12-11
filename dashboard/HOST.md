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
in one write. A fact with no `reviewed_on` is unreviewed;
`{ op: 'approve_fact', id }` and `{ op: 'keep_fact', id }` set it to today's date.
A host's recall filter reads the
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
| `listPeople()` | `{ people: [{ id, name, ..., links, all_private?, fact_count?, private_count? }] }`, every person with their `links` included (the House sends `limit=500&include_links=1`). `all_private` is the card's saved default for new facts (true when missing); `fact_count` and `private_count`, when sent, let the card switch show how many facts differ before the facts are opened. `authored_text` is the text of the card's authored items, joined; the roster search reads it, so a host that stores notes as items must send it |
| `createPerson(payload)` | the created person. The same payload the form sends (name, kind, circles, discord_ids, accounts, dates, ...). Undo of a delete sends the removed record plus `confirm_new: true`, and `facts`: the removed card's items. Save every one under the new person with all its fields (new ids are fine), and return the person with its new `id`. The page then reads them back with `listFacts`; until all are there with the same `fact`, `origin`, `author`, `said_on`, `quote`, `message_ids` and `private`, it keeps its copy and offers "Try again". "Try again" never deletes anything. It adds only the items the card does not have, matched by `fact`, `origin`, `author`, `said_on`, `quote` and `message_ids` (so a note removed or edited since comes back), and leaves the rest as they are. It needs `restoreFacts` for that. If the card is no longer in `listPeople`, it is created again, once |
| `updatePerson(id, patch)` | the updated person. The form sends circles, discord_ids, accounts and dates only when they changed |
| `deletePerson(id)` | `{ person, facts? }`, the row that was deleted and its items. The page keeps them for Undo (without `facts` here, it uses what `listFacts` returned just before the delete) |
| `listLinks(id)` | `{ links: [{ id, relation, other_id, other?: { name } }] }` |
| `addLink(id, { other_id, relation, inverse_relation? })` | the created link |
| `removeLink(linkId)` | anything |
| `listSuggestions()` | `{ suggestions: [...] }`, pending ones only. If this fails the roster still shows |
| `decideSuggestion(id, 'accept' \| 'dismiss')` | anything. After `accept` the page calls `listPeople()` again |
| `listFacts(personId)` | `{ facts: [{ id, fact, said_on, source?, quote?, status?, private, origin?, author?, message_ids? }] }`. A fact without `private` is private; see "Items on a card" |
| `editFact(id, text)` | anything. Saves the edited text |
| `removeFact(id)` | anything |
| `setFactPrivate(id, value)` *(optional)* | anything. Sets one fact's `private` flag (`true` or `false`) |
| `setPersonPrivate(personId, value)` *(optional)* | anything. The card's one switch: sets every fact of that person to `value` and saves `value` as the card's default for new facts, in one change |
| `addFact(personId, text)` *(optional)* | anything. Saves a note the owner typed as an authored item: `origin: 'authored'`, `author: 'owner'`, `said_on` today (set by the host), `private` the card's saved default, `fact` word for word. A host without it shows no "Add a note" box |
| `restoreFacts(personId, facts)` *(optional)* | anything. Used by "Try again" after an Undo: adds these items to an existing card with all their fields (new ids are fine). Save them exactly: an item saved with different words stays on the card, and the next try adds it again |
| `openMessage(messageId)` *(optional)* | anything. Shows the whole chat message behind an item. With it, an opened quote also has "Open the full message"; without it, only the quote |

### Items on a card

A card's facts are items, shown in two sections, newest first by `said_on`. An item with no `said_on` (or an empty one) shows as
"undated". It sorts with the oldest date listed above it (at the top when there is none), so undated items keep their
order.

| Field | Meaning |
|---|---|
| `origin` | `'chats'` or `'authored'`. Missing means `'chats'` |
| `author` | authored items only: the writing agent's id, or `'owner'`. Shown as "by ..." |
| `said_on` | `YYYY-MM-DD`, or empty for an old note with no date. New items get the day they are written |

For "by ...", the page uses `labels.ownerName` for the owner (default `you`) and `labels.agents[id]` for an agent
(default: the id). A chats item has a "from the chat" button that opens its saved `quote`. An authored item's `fact`
has no length cap and may have several lines; its `quote` may be empty.

The page no longer writes a card's `notes` text. A person that still carries `notes` shows it read only as
"Not yet split" (a host that derives that text from something else sends `notes_derived: true`, and it shows as "Notes").

### Splitting old notes (file hosts)

```
python3 -m engine.notes_split --cards-dir people
python3 -m engine.notes_split --cards-dir people --out elsewhere
python3 -m engine.notes_split --cards-dir people --dry-run
```

Code only, no model. Each dated line, and each other unindented line, becomes a private authored item of the owner;
undated indented and bulleted lines stay with the item above. A line with no leading date and no single date inside it stays undated. The items are appended to `facts/<key>.json` in `--out`
(default: `found`, next to the cards folder) and read back,
and the card's `notes` is cleared only when they give the original text exactly (each item keeps the line breaks around
it in `lead` and `sep`). A card that fails keeps its notes and is reported. Running it again adds nothing twice. The
example host runs it every time it starts.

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
