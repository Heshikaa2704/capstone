import { createContext, useContext, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { ApiError, apiRequest } from './api'

export type User = { id: number; username: string; role: 'admin' | 'viewer'; is_active: boolean; created_at: string }
type TokenResponse = { access_token: string; token_type: 'bearer' }
type Session = { token: string; user: User; controller: AbortController }
type AuthContextValue = {
  user: User | null
  login: (username: string, password: string) => Promise<void>
  logout: () => void
  request: <T>(path: string, options?: RequestInit) => Promise<T>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const session = useRef<Session | null>(null)
  const loginRequest = useRef<AbortController | null>(null)
  const generation = useRef(0)

  function logout() {
    generation.current += 1
    loginRequest.current?.abort()
    loginRequest.current = null
    session.current?.controller.abort()
    session.current = null
    setUser(null)
  }

  async function login(username: string, password: string) {
    loginRequest.current?.abort()
    const controller = new AbortController()
    loginRequest.current = controller
    const attempt = ++generation.current
    try {
      const token = await apiRequest<TokenResponse>('/auth/login', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }), signal: controller.signal,
      })
      const profile = await apiRequest<User>('/auth/me', { signal: controller.signal }, token.access_token)
      if (controller.signal.aborted || attempt !== generation.current) return
      session.current?.controller.abort()
      session.current = { token: token.access_token, user: profile, controller: new AbortController() }
      setUser(profile)
    } finally {
      if (loginRequest.current === controller) loginRequest.current = null
    }
  }

  async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
    const current = session.current
    if (!current) throw new ApiError(401)
    const signal = options.signal ? AbortSignal.any([current.controller.signal, options.signal]) : current.controller.signal
    try {
      const result = await apiRequest<T>(path, { ...options, signal }, current.token)
      if (signal.aborted) throw new DOMException('Request cancelled', 'AbortError')
      return result
    } catch (error) {
      if (error instanceof ApiError && error.status === 401 && session.current === current) logout()
      throw error
    }
  }

  useEffect(() => () => {
    generation.current += 1
    loginRequest.current?.abort()
    session.current?.controller.abort()
  }, [])

  return <AuthContext.Provider value={{ user, login, logout, request }}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('AuthProvider is required')
  return context
}