import type { ZodType } from 'zod'

const BASE_URL = import.meta.env.VITE_API_URL ?? ''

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
  const headers: Record<string, string> = { Accept: 'application/json' }
  const init: RequestInit = { method, headers, signal: options.signal }
  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    init.body = JSON.stringify(options.body)
  }
  const response = await fetch(`${BASE_URL}${path}`, init)
  return parseJson(response)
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
