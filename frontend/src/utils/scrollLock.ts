let lockCount = 0

function applyLock(): void {
  const value = lockCount > 0 ? 'hidden' : ''
  document.documentElement.style.overflow = value
  document.body.style.overflow = value
}

export function lockScroll(): void {
  lockCount += 1
  applyLock()
}

export function unlockScroll(): void {
  if (lockCount > 0) {
    lockCount -= 1
  }
  applyLock()
}
