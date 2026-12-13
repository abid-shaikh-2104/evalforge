import { useCallback, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'

import { fetchMe, loginUser, registerUser, startDemoSession } from '../services/api'
import type { User } from '../types/api'
import { AuthContext, TOKEN_STORAGE_KEY } from './context'
import type { AuthContextValue } from './context'

function readStoredToken(): string | null {
  if (typeof window === 'undefined') {
    return null
  }
  return window.localStorage.getItem(TOKEN_STORAGE_KEY)
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(readStoredToken)
  const [user, setUser] = useState<User | null>(null)
  const [isDemo, setIsDemo] = useState(false)

  useEffect(() => {
    if (token === null) {
      return
    }

    let cancelled = false

    fetchMe(token)
      .then((current) => {
        if (!cancelled) {
          setUser(current)
          setIsDemo(current.is_demo)
        }
      })
      .catch(() => {
        if (cancelled) {
          return
        }
        window.localStorage.removeItem(TOKEN_STORAGE_KEY)
        setToken(null)
        setUser(null)
        setIsDemo(false)
      })

    return () => {
      cancelled = true
    }
  }, [token])

  const applyToken = useCallback((nextToken: string, demo: boolean) => {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, nextToken)
    setIsDemo(demo)
    setToken(nextToken)
  }, [])

  const login = useCallback(
    async (email: string, password: string) => {
      const result = await loginUser({ email, password })
      applyToken(result.access_token, false)
    },
    [applyToken],
  )

  const register = useCallback(
    async (email: string, password: string, fullName?: string) => {
      await registerUser({ email, password, full_name: fullName })
      const result = await loginUser({ email, password })
      applyToken(result.access_token, false)
    },
    [applyToken],
  )

  const startDemo = useCallback(async () => {
    const result = await startDemoSession()
    applyToken(result.access_token, true)
  }, [applyToken])

  const logout = useCallback(() => {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY)
    setToken(null)
    setUser(null)
    setIsDemo(false)
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      token,
      user,
      isDemo,
      isLoading: token !== null && user === null,
      login,
      register,
      startDemo,
      logout,
    }),
    [token, user, isDemo, login, register, startDemo, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
