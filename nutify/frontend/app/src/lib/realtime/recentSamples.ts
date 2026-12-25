/** Live readings of the last minutes, so a chart opened later starts with what was really received. */

export type RecentSample = { at: number; data: Record<string, unknown> }

const KEEP_MS = 2 * 60_000
// Several components listen to the same updates.
const SAME_UPDATE_MS = 500

const samplesByTarget = new Map<string, RecentSample[]>()

function keyOf(targetId: number | null): string {
  return String(targetId ?? 'single')
}

export function recordSample(targetId: number | null, data: Record<string, unknown>) {
  const now = Date.now()
  const kept = (samplesByTarget.get(keyOf(targetId)) ?? []).filter((sample) => now - sample.at < KEEP_MS)
  const last = kept.at(-1)
  if (!last || now - last.at > SAME_UPDATE_MS) {
    kept.push({ at: now, data })
  }
  samplesByTarget.set(keyOf(targetId), kept)
}

export function recentSamples(targetId: number | null, durationMs: number): RecentSample[] {
  const since = Date.now() - durationMs
  return (samplesByTarget.get(keyOf(targetId)) ?? []).filter((sample) => sample.at >= since)
}
