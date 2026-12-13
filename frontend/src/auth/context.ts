import { createContext, useContext } from 'react'

import type { User } from '../types/api'

export const TOKEN_STORAGE_KEY = 'evalforge.token'

export interface AuthContextValue {
  token: string | null
  user: User | null
  isDemo: boolean
  isLoading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string, fullName?: string) => Promise<void>
  startDemo: () => Promise<void>
  logout: () => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (context === null) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}
