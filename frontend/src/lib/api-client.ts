import type { ZodType } from 'zod'
import { getAccessToken, notifyUnauthorized } from './supabase'

const BASE_URL = import.meta.env.VITE_API_URL ?? ''

/** Supabase owner token when auth is configured; nothing in local dev. */
async function authHeaders(): Promise<Record<string, string>> {
  const token = await getAccessToken()
  return token ? { Authorization: `Bearer ${token}` } : {}
}

/** The reason the backend gave (FastAPI's `detail`), or just the status. */
async function errorMessage(response: Response): Promise<string> {
  const fallback = `API request failed with status ${response.status}`
  try {
    const { detail } = (await response.json()) as { detail?: unknown }
    if (typeof detail === 'string' && detail) return detail
    if (Array.isArray(detail) && typeof detail[0]?.msg === 'string') return detail[0].msg
  } catch {
    // Not JSON (a crashed or unreachable server): the status is all we have.
  }
  return fallback
}

async function parseJson(response: Response): Promise<unknown> {
  if (!response.ok) {
    // Expired/revoked session: let the AuthGate return to the login screen.
    if (response.status === 401) notifyUnauthorized()
    throw new Error(await errorMessage(response))
  }
  if (response.status === 204) {
    return undefined
  }
  return response.json()
}

interface RequestOptions {
  body?: unknown
  signal?: AbortSignal
}

async function request(method: string, path: string, options: RequestOptions = {}) {
  const headers: Record<string, string> = {
    Accept: 'application/json',
    ...(await authHeaders()),
  }
  const init: RequestInit = { method, headers, signal: options.signal }
  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    init.body = JSON.stringify(options.body)
  }
  const response = await fetch(`${BASE_URL}${path}`, init)
  return parseJson(response)
}

/** POST helper returning audio bytes (voice synthesis), same auth/errors. */
export async function apiPostAudio(path: string, body: unknown): Promise<Blob> {
  const response = await fetch(`${BASE_URL}${path}`, {
    method: 'POST',
    headers: {
      Accept: 'audio/mpeg',
      'Content-Type': 'application/json',
      ...(await authHeaders()),
    },
    body: JSON.stringify(body),
  })
  if (!response.ok) {
    if (response.status === 401) notifyUnauthorized()
    throw new Error(await errorMessage(response))
  }
  return response.blob()
}

/** POST a WAV recording as the request body, same auth/errors. */
export async function apiPostWav<T>(
  path: string,
  wav: Blob,
  schema: ZodType<T>,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'audio/wav',
      ...(await authHeaders()),
    },
    body: wav,
    signal,
  })
  return schema.parse(await parseJson(response))
}

/** GET helper. Validates the response with the given zod schema when provided. */
export async function apiGet<T>(
  path: string,
  schema?: ZodType<T>,
  signal?: AbortSignal,
): Promise<T> {
  const json = await request('GET', path, { signal })
  return schema ? schema.parse(json) : (json as T)
}

/** POST helper with a JSON body. Validates the response when a schema is given. */
export async function apiPost<TBody, TResponse>(
  path: string,
  body: TBody,
  schema?: ZodType<TResponse>,
): Promise<TResponse> {
  const json = await request('POST', path, { body })
  return schema ? schema.parse(json) : (json as TResponse)
}

/** PUT helper (full replacement of a workout template / log). */
export async function apiPut<TBody, TResponse>(
  path: string,
  body: TBody,
  schema?: ZodType<TResponse>,
): Promise<TResponse> {
  const json = await request('PUT', path, { body })
  return schema ? schema.parse(json) : (json as TResponse)
}

/** PATCH helper with a JSON body. Validates the response when a schema is given. */
export async function apiPatch<TBody, TResponse>(
  path: string,
  body: TBody,
  schema?: ZodType<TResponse>,
): Promise<TResponse> {
  const json = await request('PATCH', path, { body })
  return schema ? schema.parse(json) : (json as TResponse)
}

/** DELETE helper. Resolves with undefined on 204 No Content. */
export async function apiDelete(path: string): Promise<void> {
  await request('DELETE', path)
}

/**
 * POST a JSON body and stream newline-delimited JSON events back as they
 * arrive (chat phases). Each complete line is parsed and handed to
 * `onEvent`; a trailing partial line at EOF is flushed too.
 */
export async function apiPostStream<TBody, TEvent>(
  path: string,
  body: TBody,
  onEvent: (event: TEvent) => void,
): Promise<void> {
  const response = await fetch(`${BASE_URL}${path}`, {
    method: 'POST',
    headers: {
      Accept: 'application/x-ndjson',
      'Content-Type': 'application/json',
      ...(await authHeaders()),
    },
    body: JSON.stringify(body),
  })
  if (!response.ok) {
    if (response.status === 401) notifyUnauthorized()
    throw new Error(await errorMessage(response))
  }
  if (!response.body) {
    throw new Error('API stream response had no body')
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  const emitLine = (line: string) => {
    const trimmed = line.trim()
    if (trimmed) onEvent(JSON.parse(trimmed) as TEvent)
  }
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() ?? ''
    for (const line of lines) emitLine(line)
  }
  buffer += decoder.decode()
  emitLine(buffer)
}
