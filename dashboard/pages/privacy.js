// Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
// Shared by People and You: a fact without a flag is private, and the line under the one switch.

export const isPrivate = (fact) => fact.private !== false

/**
 * "New facts start private. 1 of 3 facts is shared." The count is the facts that differ from the saved default:
 * from the loaded facts, or, before they are loaded, from the host's counts ({ fact_count, private_count }).
 */
export function allSwitchLine(facts, allPrivate, counts) {
  const start = 'Flips every fact at once. New facts start ' + (allPrivate ? 'private.' : 'shared.')
  let total, differ
  if (Array.isArray(facts)) {
    total = facts.length
    differ = facts.filter((f) => isPrivate(f) !== allPrivate).length
  } else if (counts && Number.isInteger(counts.fact_count) && Number.isInteger(counts.private_count)) {
    total = counts.fact_count
    differ = allPrivate ? total - counts.private_count : counts.private_count
  } else return start
  const other = allPrivate ? 'shared' : 'private'
  return `${start} ${differ} of ${total} ${total === 1 ? 'fact' : 'facts'} ${differ === 1 ? 'is' : 'are'} ${other}.`
}
