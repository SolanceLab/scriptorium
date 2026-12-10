// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
// The example host splits card notes when it starts (the real engine, temp folders).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdirSync, mkdtempSync, writeFileSync, rmSync, readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { splitNotes, startLocalHost, loadPeople } from '../example-host/serve.mjs'

const NOTES = '2026-03-04 moved house\nlikes tea\n'

function folders(t) {
  const dir = mkdtempSync(join(tmpdir(), 'people-split-'))
  t.after(() => rmSync(dir, { recursive: true, force: true }))
  const cards = join(dir, 'cards'); const out = join(dir, 'out')
  mkdirSync(cards)
  const card = join(cards, 'person-alma.json')
  const write = () => writeFileSync(card, JSON.stringify({ title: 'Alma (person card)', notes: NOTES }))
  write()
  const read = (p) => JSON.parse(readFileSync(p, 'utf8'))
  return { cards, out, write, notes: () => read(card).notes, facts: () => read(join(out, 'facts', 'alma.json')), factsPath: join(out, 'facts', 'alma.json') }
}

test('start splits the notes, clears them after the check, and a second start adds nothing', async (t) => {
  const f = folders(t)
  for (let i = 0; i < 2; i++) {
    const server = await startLocalHost({ cards: f.cards, out: f.out }, 0)
    server.close()
    assert.equal(f.notes(), '')
    assert.deepEqual(f.facts().map((x) => [x.fact, x.origin, x.author, x.private]),
      [['2026-03-04 moved house', 'authored', 'owner', true], ['likes tea', 'authored', 'owner', true]])
    assert.equal((await loadPeople(f.cards, f.out))[0].authored_text, '2026-03-04 moved house\nlikes tea')
  }
})

test('a failed check keeps the notes and logs the card', async (t) => {
  const f = folders(t)
  assert.equal(await splitNotes({ cards: f.cards, out: f.out }), true)
  // A saved item that no longer matches its line: the check after reading back must fail.
  const facts = f.facts()
  facts[1].fact = 'likes te'
  writeFileSync(f.factsPath, JSON.stringify(facts))
  f.write()
  const logged = []
  assert.equal(await splitNotes({ cards: f.cards, out: f.out, log: (m) => logged.push(m) }), false)
  assert.equal(f.notes(), NOTES)
  assert.match(logged.join('\n'), /alma keeps its notes/)
})
