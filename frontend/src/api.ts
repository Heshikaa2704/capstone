export class ApiError extends Error {
  status: number

  constructor(status: number) {
    super('Request failed')
    this.status = status
  }
}

export async function apiRequest<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  const url = new URL(path, window.location.origin)
  const allowed = ['/auth', '/devices', '/analytics', '/alerts']
  if (url.origin !== window.location.origin || !allowed.some((prefix) => url.pathname === prefix || url.pathname.startsWith(`${prefix}/`))) {
    throw new Error('Invalid API endpoint')
  }
  const headers = new Headers(options.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch(url, { ...options, headers, credentials: 'omit', redirect: 'error', cache: 'no-store' })
  if (!response.ok) throw new ApiError(response.status)
  return response.json() as Promise<T>
}