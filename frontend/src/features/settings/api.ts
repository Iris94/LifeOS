import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiDelete, apiGet, apiPatch, apiPost } from '@/lib/api-client'
import {
  agentSchema,
  agentsSchema,
  domainsSchema,
  importConversationResultSchema,
  providersSchema,
  providerSchema,
  testConnectionSchema,
  type Agent,
  type CreateAgentBody,
  type CreateProviderBody,
  type DomainOption,
  type ImportConversationBody,
  type ImportConversationResult,
  type Provider,
  type TestConnectionResult,
  type UpdateAgentBody,
  type UpdateProviderBody,
} from './schemas'

export function useProvidersQuery() {
  return useQuery<Provider[]>({
    queryKey: ['providers'],
    queryFn: ({ signal }) => apiGet('/api/providers', providersSchema, signal),
    staleTime: 60_000,
  })
}

export function useCreateProviderMutation() {
  const queryClient = useQueryClient()
  return useMutation<Provider, Error, CreateProviderBody>({
    mutationFn: (body) => apiPost('/api/providers', body, providerSchema),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['providers'] }),
  })
}

export function useUpdateProviderMutation() {
  const queryClient = useQueryClient()
  return useMutation<Provider, Error, { id: string; body: UpdateProviderBody }>({
    mutationFn: ({ id, body }) => apiPatch(`/api/providers/${id}`, body, providerSchema),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['providers'] }),
  })
}

export function useDeleteProviderMutation() {
  const queryClient = useQueryClient()
  return useMutation<void, Error, string>({
    mutationFn: (id) => apiDelete(`/api/providers/${id}`),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['providers'] }),
  })
}

export function useTestProviderMutation() {
  return useMutation<TestConnectionResult, Error, string>({
    mutationFn: (id) => apiPost(`/api/providers/${id}/test`, {}, testConnectionSchema),
  })
}

/** A test request that never reached the provider, in the shape of a result. */
export function failedTest(providerId: string, error: Error): TestConnectionResult {
  return { ok: false, provider_id: providerId, model: '', latency_ms: null, error: error.message }
}

export function useAgentsQuery() {
  return useQuery<Agent[]>({
    queryKey: ['agents'],
    queryFn: ({ signal }) => apiGet('/api/agents', agentsSchema, signal),
    staleTime: 60_000,
  })
}

export function useDomainsQuery() {
  return useQuery<DomainOption[]>({
    queryKey: ['domains'],
    queryFn: ({ signal }) => apiGet('/api/domains', domainsSchema, signal),
    staleTime: 60_000,
  })
}

export function useCreateAgentMutation() {
  const queryClient = useQueryClient()
  return useMutation<Agent, Error, CreateAgentBody>({
    mutationFn: (body) => apiPost('/api/agents', body, agentSchema),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['agents'] }),
  })
}

export function useDeleteAgentMutation() {
  const queryClient = useQueryClient()
  return useMutation<void, Error, string>({
    mutationFn: (slug) => apiDelete(`/api/agents/${slug}`),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['agents'] }),
  })
}

export function useImportConversationMutation() {
  const queryClient = useQueryClient()
  return useMutation<ImportConversationResult, Error, ImportConversationBody>({
    mutationFn: (body) => apiPost('/api/import/conversation', body, importConversationResultSchema),
    onSuccess: () => {
      // Extracted items land as pending proposals on the Overview.
      void queryClient.invalidateQueries({ queryKey: ['briefing-proposals'] })
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })
}

export function useUpdateAgentMutation() {
  const queryClient = useQueryClient()
  return useMutation<Agent, Error, { slug: string; body: UpdateAgentBody }>({
    mutationFn: ({ slug, body }) => apiPatch(`/api/agents/${slug}`, body, agentSchema),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['agents'] }),
  })
}
