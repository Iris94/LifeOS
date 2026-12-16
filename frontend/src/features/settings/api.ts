import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiDelete, apiGet, apiPatch, apiPost } from '@/lib/api-client'
import {
  agentSchema,
  agentsSchema,
  providersSchema,
  providerSchema,
  testConnectionSchema,
  type Agent,
  type CreateProviderBody,
  type Provider,
  type TestConnectionResult,
  type UpdateAgentBody,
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

export function useAgentsQuery() {
  return useQuery<Agent[]>({
    queryKey: ['agents'],
    queryFn: ({ signal }) => apiGet('/api/agents', agentsSchema, signal),
    staleTime: 60_000,
  })
}

export function useUpdateAgentMutation() {
  const queryClient = useQueryClient()
  return useMutation<Agent, Error, { slug: string; body: UpdateAgentBody }>({
    mutationFn: ({ slug, body }) => apiPatch(`/api/agents/${slug}`, body, agentSchema),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['agents'] }),
  })
}
