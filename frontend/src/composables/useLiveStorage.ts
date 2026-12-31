import type {
  CreateTripFromRecordingPayload,
  LiveRecordingSession,
  LiveReportCreatePayload,
} from '@/types'
import { isTauri } from '@/utils/platform'

const DB_NAME = 'tripmaker_live_v1'
const SESSION_STORE = 'live_session'
const PENDING_TRIPS_STORE = 'live_pending_trips'
const PENDING_REPORTS_STORE = 'live_pending_reports'
const ACTIVE_SESSION_KEY = 'active'

export interface PendingLiveTripItem {
  id: string
  createdAt: string
  payload: CreateTripFromRecordingPayload
}

export interface PendingLiveReportItem {
  id: string
  createdAt: string
  payload: LiveReportCreatePayload
}

interface SqliteDb {
  execute: (query: string, bindValues?: unknown[]) => Promise<unknown>
  select: <T>(query: string, bindValues?: unknown[]) => Promise<T>
}

let sqliteInstance: SqliteDb | null = null
let idbPromise: Promise<IDBDatabase> | null = null

// In-memory fallback if IndexedDB is unavailable (e.g., restricted private contexts)
let memorySession: LiveRecordingSession | null = null
const memoryTrips = new Map<string, PendingLiveTripItem>()
const memoryReports = new Map<string, PendingLiveReportItem>()

function hasIndexedDb(): boolean {
  return typeof indexedDB !== 'undefined'
}

async function getSqlite(): Promise<SqliteDb> {
  if (sqliteInstance) return sqliteInstance
  const { default: Database } = await import('@tauri-apps/plugin-sql')
  const db = await Database.load('sqlite:tripmaker.db')
  await db.execute(
    `CREATE TABLE IF NOT EXISTS live_session (
      key TEXT PRIMARY KEY,
      json TEXT NOT NULL,
      updated_at TEXT NOT NULL
    )`,
  )
  await db.execute(
    `CREATE TABLE IF NOT EXISTS live_pending_trips (
      id TEXT PRIMARY KEY,
      json TEXT NOT NULL,
      created_at TEXT NOT NULL
    )`,
  )
  await db.execute(
    `CREATE TABLE IF NOT EXISTS live_pending_reports (
      id TEXT PRIMARY KEY,
      json TEXT NOT NULL,
      created_at TEXT NOT NULL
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
      if (!db.objectStoreNames.contains(SESSION_STORE)) {
        db.createObjectStore(SESSION_STORE, { keyPath: 'key' })
      }
      if (!db.objectStoreNames.contains(PENDING_TRIPS_STORE)) {
        db.createObjectStore(PENDING_TRIPS_STORE, { keyPath: 'id' })
      }
      if (!db.objectStoreNames.contains(PENDING_REPORTS_STORE)) {
        db.createObjectStore(PENDING_REPORTS_STORE, { keyPath: 'id' })
      }
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
  return idbPromise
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

async function idbGetAll<T>(storeName: string): Promise<T[]> {
  const db = await getIdb()
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, 'readonly')
    const req = tx.objectStore(storeName).getAll()
    req.onsuccess = () => resolve(req.result as T[])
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

export function useLiveStorage() {
  async function saveActiveSession(session: LiveRecordingSession): Promise<void> {
    const serialized = JSON.stringify(session)
    const nowIso = new Date().toISOString()
    try {
      if (isTauri()) {
        const db = await getSqlite()
        await db.execute(
          `INSERT INTO live_session (key, json, updated_at)
           VALUES ($1, $2, $3)
           ON CONFLICT(key) DO UPDATE SET json = excluded.json, updated_at = excluded.updated_at`,
          [ACTIVE_SESSION_KEY, serialized, nowIso],
        )
        return
      }
      if (hasIndexedDb()) {
        await idbPut(SESSION_STORE, { key: ACTIVE_SESSION_KEY, json: serialized, updated_at: nowIso })
        return
      }
    } catch {
      // Fall through to memory store
    }
    memorySession = JSON.parse(serialized) as LiveRecordingSession
  }

  async function loadActiveSession(): Promise<LiveRecordingSession | null> {
    try {
      if (isTauri()) {
        const db = await getSqlite()
        const rows = await db.select<{ json: string }[]>(
          'SELECT json FROM live_session WHERE key = $1',
          [ACTIVE_SESSION_KEY],
        )
        return rows[0]?.json ? (JSON.parse(rows[0].json) as LiveRecordingSession) : null
      }
      if (hasIndexedDb()) {
        const row = await idbGet<{ key: string; json: string }>(SESSION_STORE, ACTIVE_SESSION_KEY)
        return row?.json ? (JSON.parse(row.json) as LiveRecordingSession) : null
      }
    } catch {
      // Fall through to memory store
    }
    return memorySession ? (JSON.parse(JSON.stringify(memorySession)) as LiveRecordingSession) : null
  }

  async function clearActiveSession(): Promise<void> {
    memorySession = null
    try {
      if (isTauri()) {
        const db = await getSqlite()
        await db.execute('DELETE FROM live_session WHERE key = $1', [ACTIVE_SESSION_KEY])
        return
      }
      if (hasIndexedDb()) {
        await idbDelete(SESSION_STORE, ACTIVE_SESSION_KEY)
      }
    } catch {
      // ignore
    }
  }

  async function enqueuePendingTrip(item: PendingLiveTripItem): Promise<void> {
    const serialized = JSON.stringify(item)
    try {
      if (isTauri()) {
        const db = await getSqlite()
        await db.execute(
          `INSERT INTO live_pending_trips (id, json, created_at)
           VALUES ($1, $2, $3)
           ON CONFLICT(id) DO UPDATE SET json = excluded.json, created_at = excluded.created_at`,
          [item.id, serialized, item.createdAt],
        )
        return
      }
      if (hasIndexedDb()) {
        await idbPut(PENDING_TRIPS_STORE, { id: item.id, json: serialized, created_at: item.createdAt })
        return
      }
    } catch {
      // Fall through to memory
    }
    memoryTrips.set(item.id, item)
  }

  async function listPendingTrips(): Promise<PendingLiveTripItem[]> {
    try {
      if (isTauri()) {
        const db = await getSqlite()
        const rows = await db.select<{ json: string }[]>(
          'SELECT json FROM live_pending_trips ORDER BY created_at ASC',
        )
        return rows.map((r) => JSON.parse(r.json) as PendingLiveTripItem)
      }
      if (hasIndexedDb()) {
        const rows = await idbGetAll<{ id: string; json: string; created_at: string }>(PENDING_TRIPS_STORE)
        return rows
          .sort((a, b) => a.created_at.localeCompare(b.created_at))
          .map((r) => JSON.parse(r.json) as PendingLiveTripItem)
      }
    } catch {
      // Fall through to memory
    }
    return Array.from(memoryTrips.values())
  }

  async function removePendingTrip(id: string): Promise<void> {
    memoryTrips.delete(id)
    try {
      if (isTauri()) {
        const db = await getSqlite()
        await db.execute('DELETE FROM live_pending_trips WHERE id = $1', [id])
        return
      }
      if (hasIndexedDb()) {
        await idbDelete(PENDING_TRIPS_STORE, id)
      }
    } catch {
      // ignore
    }
  }

  async function enqueuePendingReport(item: PendingLiveReportItem): Promise<void> {
    const serialized = JSON.stringify(item)
    try {
      if (isTauri()) {
        const db = await getSqlite()
        await db.execute(
          `INSERT INTO live_pending_reports (id, json, created_at)
           VALUES ($1, $2, $3)
           ON CONFLICT(id) DO UPDATE SET json = excluded.json, created_at = excluded.created_at`,
          [item.id, serialized, item.createdAt],
        )
        return
      }
      if (hasIndexedDb()) {
        await idbPut(PENDING_REPORTS_STORE, { id: item.id, json: serialized, created_at: item.createdAt })
        return
      }
    } catch {
      // Fall through to memory
    }
    memoryReports.set(item.id, item)
  }

  async function listPendingReports(): Promise<PendingLiveReportItem[]> {
    try {
      if (isTauri()) {
        const db = await getSqlite()
        const rows = await db.select<{ json: string }[]>(
          'SELECT json FROM live_pending_reports ORDER BY created_at ASC',
        )
        return rows.map((r) => JSON.parse(r.json) as PendingLiveReportItem)
      }
      if (hasIndexedDb()) {
        const rows = await idbGetAll<{ id: string; json: string; created_at: string }>(PENDING_REPORTS_STORE)
        return rows
          .sort((a, b) => a.created_at.localeCompare(b.created_at))
          .map((r) => JSON.parse(r.json) as PendingLiveReportItem)
      }
    } catch {
      // Fall through to memory
    }
    return Array.from(memoryReports.values())
  }

  async function removePendingReport(id: string): Promise<void> {
    memoryReports.delete(id)
    try {
      if (isTauri()) {
        const db = await getSqlite()
        await db.execute('DELETE FROM live_pending_reports WHERE id = $1', [id])
        return
      }
      if (hasIndexedDb()) {
        await idbDelete(PENDING_REPORTS_STORE, id)
      }
    } catch {
      // ignore
    }
  }

  return {
    saveActiveSession,
    loadActiveSession,
    clearActiveSession,
    enqueuePendingTrip,
    listPendingTrips,
    removePendingTrip,
    enqueuePendingReport,
    listPendingReports,
    removePendingReport,
  }
}
