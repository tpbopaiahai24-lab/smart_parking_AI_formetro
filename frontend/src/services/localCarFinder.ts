export type LocalCarRecord = {
  id: string; created_at: string; facility: string; level: string; space: string; notes: string
  photo: Blob | null; away_steps: number | null; away_heading: number | null
}
const DB_NAME = 'smartpark-local-car-finder'
const STORE = 'saved-cars'
function db() {
  return new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 1)
    request.onupgradeneeded = () => request.result.createObjectStore(STORE, { keyPath: 'id' })
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}
async function transact<T>(mode: IDBTransactionMode, action: (store: IDBObjectStore) => IDBRequest<T>) {
  const connection = await db()
  return new Promise<T>((resolve, reject) => {
    const tx = connection.transaction(STORE, mode)
    const request = action(tx.objectStore(STORE))
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
    tx.oncomplete = () => connection.close()
    tx.onerror = () => { connection.close(); reject(tx.error) }
    tx.onabort = () => { connection.close(); reject(tx.error) }
  })
}
export const listLocalCars = () => transact<LocalCarRecord[]>('readonly', store => store.getAll())
export const saveLocalCar = (record: LocalCarRecord) => transact<IDBValidKey>('readwrite', store => store.put(record))
export const deleteLocalCar = (id: string) => transact<undefined>('readwrite', store => store.delete(id))
export const clearLocalCars = () => transact<undefined>('readwrite', store => store.clear())
export async function purgeExpiredLocalCars(days: number) {
  const records = await listLocalCars()
  const cutoff = Date.now() - days * 86400000
  const expired = records.filter(record => Date.parse(record.created_at) < cutoff)
  await Promise.all(expired.map(record => deleteLocalCar(record.id)))
  return expired.length
}
