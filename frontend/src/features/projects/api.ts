import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiDelete, apiGet, apiPatch, apiPost } from '@/lib/api-client'
import {
  projectDocumentSchema,
  projectDocumentsSchema,
  projectSchema,
  projectsSchema,
  repositoriesSchema,
  type ProjectBody,
} from './schemas'

/** Every projects query sits under this key. */
export const PROJECTS_KEY = 'projects'
const WORKING_POLL_MS = 5_000

export function useProjectsQuery() {
  return useQuery({
    queryKey: [PROJECTS_KEY, 'list'],
    queryFn: ({ signal }) => apiGet('/api/projects', projectsSchema, signal),
    staleTime: 15_000,
    // The agent works in the background; ask again until it is done.
    refetchInterval: ({ state }) =>
      state.data?.some((project) => project.working) ? WORKING_POLL_MS : false,
  })
}

export function useDocumentsQuery(projectId: string, latest: string) {
  return useQuery({
    // `latest` changes when a version arrives or is decided.
    queryKey: [PROJECTS_KEY, 'documents', projectId, latest],
    queryFn: ({ signal }) =>
      apiGet(`/api/projects/${projectId}/documents`, projectDocumentsSchema, signal),
    placeholderData: (previous) => previous,
  })
}

export function useDocumentQuery(documentId: string) {
  return useQuery({
    queryKey: [PROJECTS_KEY, 'document', documentId],
    queryFn: ({ signal }) =>
      apiGet(`/api/projects/documents/${documentId}`, projectDocumentSchema, signal),
    // GitHub's reason is shown at once instead of after three tries.
    retry: false,
  })
}

export function useSaveResponseMutation() {
  const onSuccess = useInvalidateProjects()
  return useMutation({
    mutationFn: ({ id, response_md }: { id: string; response_md: string }) =>
      apiPatch(`/api/projects/documents/${id}/response`, { response_md }, projectDocumentSchema),
    onSuccess,
  })
}

export function useRepositoriesQuery() {
  return useQuery({
    queryKey: ['integrations', 'repositories'],
    queryFn: ({ signal }) =>
      apiGet('/api/integrations/github/repositories', repositoriesSchema, signal),
    staleTime: 60_000,
    retry: false,
  })
}

/** Goals and finances may show the project, and a finished one may ask. */
function useInvalidateProjects() {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: ['briefing-proposals'] })
    void queryClient.invalidateQueries({ queryKey: ['dashboard'] })
    return queryClient.invalidateQueries({ queryKey: [PROJECTS_KEY] })
  }
}

export function useCreateProjectMutation() {
  const onSuccess = useInvalidateProjects()
  return useMutation({
    mutationFn: (body: Partial<ProjectBody>) => apiPost('/api/projects', body, projectSchema),
    onSuccess,
  })
}

export function useUpdateProjectMutation() {
  const onSuccess = useInvalidateProjects()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: Partial<ProjectBody> }) =>
      apiPatch(`/api/projects/${id}`, body, projectSchema),
    onSuccess,
  })
}

export function useDeleteProjectMutation() {
  const onSuccess = useInvalidateProjects()
  return useMutation({
    mutationFn: (id: string) => apiDelete(`/api/projects/${id}`),
    onSuccess,
  })
}

export function useOrderWorkMutation() {
  const onSuccess = useInvalidateProjects()
  return useMutation({
    mutationFn: ({ id, ...body }: { id: string; request: string }) =>
      apiPost(`/api/projects/${id}/work`, body, projectSchema),
    onSuccess,
  })
}
