import { all, get } from '../client'
import type { Disaster, Readings, Snapshot } from '@/types/models'
export const events = (signal: AbortSignal) => all<Disaster>('/events', {}, signal)
export const snapshots = (id: string, signal: AbortSignal) =>
  all<Snapshot>('/events/' + id + '/snapshots', {}, signal)
export function read<K extends keyof Readings>(
  id: string,
  snapshot: string,
  kind: K,
  signal: AbortSignal,
) {
  return get<Readings[K]>('/events/' + id + '/' + kind, { snapshot_id: snapshot }, signal)
}
