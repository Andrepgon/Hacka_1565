// Preparo do vitest: liga os matchers do jest-dom e limpa o DOM e o localStorage depois de cada teste.
import '@testing-library/jest-dom/vitest'
import { afterEach } from 'vitest'
import { cleanup } from '@testing-library/react'

afterEach(() => {
  cleanup()
  try {
    localStorage.clear()
  } catch {
    // ambiente sem localStorage
  }
})
