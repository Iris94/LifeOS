import type { ZodType } from 'zod'

const BASE_URL = import.meta.env.VITE_API_URL ?? ''

async function parseJson(response: Response): Promise<unknown> {
  if (!response.ok) {
    throw new Error(`API request failed with status ${response.status}`)
  }
  return response.json()
}

/** GET helper. Validates the response with the given zod schema when provided. */
export async function apiGet<T>(
  path: string,
  schema?: ZodType<T>,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, {
    headers: { Accept: 'application/json' },
    signal,
  })
  const json = await parseJson(response)
  return schema ? schema.parse(json) : (json as T)
}

/** POST helper with a JSON body. Validates the response when a schema is given. */
export async function apiPost<TBody, TResponse>(
  path: string,
  body: TBody,
  schema?: ZodType<TResponse>,
): Promise<TResponse> {
  const response = await fetch(`${BASE_URL}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(body),
  })
  const json = await parseJson(response)
  return schema ? schema.parse(json) : (json as TResponse)
}
