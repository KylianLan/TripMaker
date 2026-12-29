import { tripsApi } from '@/api/trips'
import { useOfflineStore, type CachedTripMeta } from '@/stores/offline'
import type { NavigationBundle, OfflineTripRecord, TripDetail, TripSummary } from '@/types'
import { isTauri } from '@/utils/platform'

const DB_NAME = 'tripmaker_offline_v1'
const TRIPS_STORE = 'offline_trips'
const META_STORE = 'meta'

interface SqliteDb {
  execute: (query: string, bindValues?: unknown[]) => Promise<unknown>
  select: <T>(query: string, bindValues?: unknown[]) => Promise<T>
}

let sqliteInstance: SqliteDb | null = null
let idbPromise: Promise<IDBDatabase> | null = null

async function getSqlite(): Promise<SqliteDb> {
  if (sqliteInstance) return sqliteInstance
  const { default: Database } = await import('@tauri-apps/plugin-sql')
  const db = await Database.load('sqlite:tripmaker.db')
  await db.execute(
    `CREATE TABLE IF NOT EXISTS offline_trips (
      id INTEGER PRIMARY KEY,
      json TEXT NOT NULL,
      updated_at TEXT NOT NULL,
      tiles_path TEXT
    )`,
  )
  await db.execute(
    `CREATE TABLE IF NOT EXISTS meta (
      key TEXT PRIMARY KEY,
      value TEXT
    )`,
  )
  sqliteInstance = db as unknown as SqliteDb
  return sqliteInstance
}

function getIdb(): Promise<IDBDatabase> {
  if (idbPromise) return idbPromise
  idbPromise = new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1)
    req.onupgradeneeded = () => {
      const db = req.result
      if (!db.objectStoreNames.contains(TRIPS_STORE)) {
        db.createObjectStore(TRIPS_STORE, { keyPath: 'id' })
      }
      if (!db.objectStoreNames.contains(META_STORE)) {
        db.createObjectStore(META_STORE, { keyPath: 'key' })
      }
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
  return idbPromise
}

async function idbGetAll<T>(storeName: string): Promise<T[]> {
  const db = await getIdb()
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, 'readonly')
    const req = tx.objectStore(storeName).getAll()
    req.onsuccess = () => resolve(req.result as T[])
    req.onerror = () => reject(req.error)
  })
}

async function idbGet<T>(storeName: string, key: IDBValidKey): Promise<T | undefined> {
  const db = await getIdb()
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, 'readonly')
    const req = tx.objectStore(storeName).get(key)
    req.onsuccess = () => resolve(req.result as T | undefined)
    req.onerror = () => reject(req.error)
  })
}

async function idbPut(storeName: string, value: unknown): Promise<void> {
  const db = await getIdb()
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, 'readwrite')
    tx.objectStore(storeName).put(value)
    tx.oncomplete = () => resolve()
    tx.onerror = () => reject(tx.error)
  })
}

async function idbDelete(storeName: string, key: IDBValidKey): Promise<void> {
  const db = await getIdb()
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, 'readwrite')
    tx.objectStore(storeName).delete(key)
    tx.oncomplete = () => resolve()
    tx.onerror = () => reject(tx.error)
  })
}

async function setMeta(key: string, value: string): Promise<void> {
  if (isTauri()) {
    const db = await getSqlite()
    await db.execute(
      'INSERT INTO meta (key, value) VALUES ($1, $2) ON CONFLICT(key) DO UPDATE SET value = excluded.value',
      [key, value],
    )
    return
  }
  await idbPut(META_STORE, { key, value })
}

async function getMeta(key: string): Promise<string | null> {
  if (isTauri()) {
    const db = await getSqlite()
    const rows = await db.select<{ value: string }[]>('SELECT value FROM meta WHERE key = $1', [key])
    return rows[0]?.value ?? null
  }
  const row = await idbGet<{ key: string; value: string }>(META_STORE, key)
  return row?.value ?? null
}

async function imageUrlToDataUrl(url: string): Promise<string | null> {
  try {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 5000)
    const res = await fetch(url, { signal: controller.signal })
    clearTimeout(timer)
    if (!res.ok) return null
    const blob = await res.blob()
    return await new Promise<string | null>((resolve) => {
      const reader = new FileReader()
      reader.onloadend = () => resolve(typeof reader.result === 'string' ? reader.result : null)
      reader.onerror = () => resolve(null)
      reader.readAsDataURL(blob)
    })
  } catch {
    return null
  }
}

export interface OfflinePayload {
  trip: TripDetail
  bundle?: NavigationBundle | null
}

function toMeta(record: OfflineTripRecord): CachedTripMeta | null {
  try {
    const parsed = JSON.parse(record.json) as OfflinePayload
    const t = parsed.trip
    if (!t) return null
    return {
      id: t.id,
      title: t.title,
      transport_mode: t.transport_mode,
      total_distance_meters: t.total_distance_meters,
      total_duration_seconds: t.total_duration_seconds,
      updated_at: record.updated_at,
      has_tiles: Boolean(record.tiles_path),
      tiles_path: record.tiles_path,
    }
  } catch {
    return null
  }
}

export function useOfflineSync() {
  const store = useOfflineStore()

  async function listOfflineRecords(): Promise<OfflineTripRecord[]> {
    try {
      if (isTauri()) {
        const db = await getSqlite()
        return await db.select<OfflineTripRecord[]>(
          'SELECT id, json, updated_at, tiles_path FROM offline_trips ORDER BY updated_at DESC',
        )
      }
      return await idbGetAll<OfflineTripRecord>(TRIPS_STORE)
    } catch {
      return []
    }
  }

  async function listOfflineTrips(): Promise<TripSummary[]> {
    const records = await listOfflineRecords()
    const metas: CachedTripMeta[] = []
    const summaries: TripSummary[] = []
    for (const r of records) {
      const meta = toMeta(r)
      if (meta) metas.push(meta)
      try {
        const parsed = JSON.parse(r.json) as OfflinePayload
        if (parsed.trip) summaries.push(parsed.trip)
      } catch {
        // ignore corrupted row
      }
    }
    store.setCachedTrips(metas)
    return summaries
  }

  async function getOfflineTrip(id: number): Promise<OfflinePayload & { tilesPath: string | null } | null> {
    try {
      let record: OfflineTripRecord | undefined
      if (isTauri()) {
        const db = await getSqlite()
        const rows = await db.select<OfflineTripRecord[]>(
          'SELECT id, json, updated_at, tiles_path FROM offline_trips WHERE id = $1',
          [id],
        )
        record = rows[0]
      } else {
        record = await idbGet<OfflineTripRecord>(TRIPS_STORE, id)
      }
      if (!record) return null
      const payload = JSON.parse(record.json) as OfflinePayload
      return { ...payload, tilesPath: record.tiles_path }
    } catch {
      return null
    }
  }

  async function isTripOffline(id: number): Promise<boolean> {
    if (store.isCached(id)) return true
    const rec = await getOfflineTrip(id)
    return Boolean(rec)
  }

  async function saveTilesFile(tripId: number, buffer: ArrayBuffer): Promise<string | null> {
    if (!isTauri()) return null
    try {
      const fs = await import('@tauri-apps/plugin-fs')
      const dir = 'tiles'
      await fs.mkdir(dir, { baseDir: fs.BaseDirectory.AppData, recursive: true })
      const relativePath = `${dir}/trip_${tripId}.pmtiles`
      await fs.writeFile(relativePath, new Uint8Array(buffer), {
        baseDir: fs.BaseDirectory.AppData,
      })
      return relativePath
    } catch {
      return null
    }
  }

  async function removeTilesFile(tilesPath: string | null): Promise<void> {
    if (!isTauri() || !tilesPath) return
    try {
      const fs = await import('@tauri-apps/plugin-fs')
      await fs.remove(tilesPath, { baseDir: fs.BaseDirectory.AppData })
    } catch {
      // ignore missing file
    }
  }

  async function downloadTrip(tripId: number): Promise<boolean> {
    store.markDownloading(tripId, true)
    try {
      const [detail, bundle] = await Promise.all([
        tripsApi.get(tripId),
        tripsApi.getNavigationBundle(tripId).catch(() => null),
      ])

      // Cache stop images as data URLs when possible (skip gracefully on CORS/network fail)
      const enrichedStops = await Promise.all(
        (detail.stops ?? []).map(async (stop) => {
          if (!stop.image_url || stop.image_url.startsWith('data:')) return stop
          const dataUrl = await imageUrlToDataUrl(stop.image_url)
          return dataUrl ? { ...stop, image_url: dataUrl } : stop
        }),
      )

      const tripToStore: TripDetail = {
        ...detail,
        stops: enrichedStops,
        valhalla_response: bundle?.valhalla_response ?? detail.valhalla_response ?? null,
        route_geojson: bundle?.route_geojson ?? detail.route_geojson ?? null,
      }

      // Download PMTiles archive for offline vector map (skip gracefully on 503/404)
      let tilesPath: string | null = null
      if (isTauri()) {
        try {
          const tilesBuffer = await tripsApi.downloadTiles(tripId)
          if (tilesBuffer && tilesBuffer.byteLength > 0) {
            tilesPath = await saveTilesFile(tripId, tilesBuffer)
          }
        } catch {
          tilesPath = null
        }
      }

      const record: OfflineTripRecord = {
        id: tripId,
        json: JSON.stringify({ trip: tripToStore, bundle } satisfies OfflinePayload),
        updated_at: detail.updated_at ?? new Date().toISOString(),
        tiles_path: tilesPath,
      }

      if (isTauri()) {
        const db = await getSqlite()
        await db.execute(
          `INSERT INTO offline_trips (id, json, updated_at, tiles_path)
           VALUES ($1, $2, $3, $4)
           ON CONFLICT(id) DO UPDATE SET
             json = excluded.json,
             updated_at = excluded.updated_at,
             tiles_path = COALESCE(excluded.tiles_path, offline_trips.tiles_path)`,
          [record.id, record.json, record.updated_at, record.tiles_path],
        )
      } else {
        await idbPut(TRIPS_STORE, record)
      }

      await listOfflineTrips()
      return true
    } finally {
      store.markDownloading(tripId, false)
    }
  }

  async function removeOfflineTrip(tripId: number): Promise<void> {
    const existing = await getOfflineTrip(tripId)
    if (existing?.tilesPath) {
      await removeTilesFile(existing.tilesPath)
    }
    if (isTauri()) {
      const db = await getSqlite()
      await db.execute('DELETE FROM offline_trips WHERE id = $1', [tripId])
    } else {
      await idbDelete(TRIPS_STORE, tripId)
    }
    await listOfflineTrips()
  }

  async function syncOffline(): Promise<void> {
    store.syncing = true
    try {
      const lastSync = (await getMeta('last_sync_at')) ?? undefined
      const updated = await tripsApi.list(lastSync)
      const existingRecords = await listOfflineRecords()
      const existingIds = new Set(existingRecords.map((r) => r.id))

      for (const t of updated) {
        const removed =
          Boolean(t.deleted_at) ||
          t.status === 'cancelled' ||
          t.status === 'completed' ||
          t.member_status === 'left' ||
          t.member_status === 'revoked'

        if (removed && existingIds.has(t.id)) {
          await removeOfflineTrip(t.id)
        } else if (!removed && existingIds.has(t.id)) {
          await downloadTrip(t.id).catch(() => {})
        }
      }

      const nowIso = new Date().toISOString()
      await setMeta('last_sync_at', nowIso)
      store.setLastSync(nowIso)
      await listOfflineTrips()
    } finally {
      store.syncing = false
    }
  }

  async function readTilesBuffer(tilesPath: string): Promise<ArrayBuffer | null> {
    if (!isTauri()) return null
    try {
      const fs = await import('@tauri-apps/plugin-fs')
      const bytes = await fs.readFile(tilesPath, { baseDir: fs.BaseDirectory.AppData })
      return bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength)
    } catch {
      return null
    }
  }

  return {
    listOfflineTrips,
    getOfflineTrip,
    downloadTrip,
    removeOfflineTrip,
    syncOffline,
    isTripOffline,
    readTilesBuffer,
  }
}
