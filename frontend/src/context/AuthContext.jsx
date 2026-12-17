import { useCallback, useEffect, useState } from 'react'
import { authApi, setUnauthorizedHandler, tokenStorage } from '../services/api'
import { AuthContext } from './authContextValue'

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [initializing, setInitializing] = useState(() => Boolean(tokenStorage.get()))
  const [authNotice, setAuthNotice] = useState('')

  const logout = useCallback((notice = '') => {
    tokenStorage.clear()
    setUser(null)
    setAuthNotice(notice)
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setUser(null)
      setAuthNotice('Your session expired or is no longer valid. Please sign in again.')
    })
    return () => setUnauthorizedHandler(null)
  }, [])

  useEffect(() => {
    const existingToken = tokenStorage.get()
    if (!existingToken) {
      return
    }
    let cancelled = false
    authApi
      .me()
      .then((profile) => {
        if (!cancelled) {
          setUser(profile)
        }
      })
      .catch(() => {
        if (!cancelled) {
          tokenStorage.clear()
          setUser(null)
        }
      })
      .finally(() => {
        if (!cancelled) {
          setInitializing(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  const login = useCallback(async ({ email, password }) => {
    const data = await authApi.login({ email, password })
    tokenStorage.set(data.access_token)
    setUser(data.user)
    setAuthNotice('')
    return data.user
  }, [])

  const register = useCallback(async ({ email, password, fullName }) => {
    const data = await authApi.register({ email, password, fullName })
    tokenStorage.set(data.access_token)
    setUser(data.user)
    setAuthNotice('')
    return data.user
  }, [])

  const refreshProfile = useCallback(async () => {
    const profile = await authApi.me()
    setUser(profile)
    return profile
  }, [])

  const updateProfile = useCallback(async ({ fullName }) => {
    const updated = await authApi.updateProfile({ fullName })
    setUser(updated)
    return updated
  }, [])

  const clearNotice = useCallback(() => setAuthNotice(''), [])

  return (
    <AuthContext.Provider
      value={{
        user,
        initializing,
        isAuthenticated: Boolean(user),
        authNotice,
        login,
        register,
        logout,
        refreshProfile,
        updateProfile,
        clearNotice,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}
