import { useCallback, useState } from 'react'

/** State kept in this browser. Falls back to memory when storage is blocked. */
export function useStored<T>(key: string, initial: T) {
  const [value, setValue] = useState<T>(() => {
    try {
      const saved = localStorage.getItem(key)
      return saved === null ? initial : (JSON.parse(saved) as T)
    } catch {
      return initial
    }
  })
  const store = useCallback(
    (next: T) => {
      setValue(next)
      try {
        localStorage.setItem(key, JSON.stringify(next))
      } catch {
        // Private windows may refuse storage. The choice still holds until reload.
      }
    },
    [key],
  )
  return [value, store] as const
}
