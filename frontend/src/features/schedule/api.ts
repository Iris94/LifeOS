import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiDelete, apiGet, apiPatch, apiPost } from '@/lib/api-client'
import {
  scheduleEventSchema,
  scheduleEventsSchema,
  scheduleNoteSchema,
  scheduleNotesSchema,
  type ScheduleEvent,
  type ScheduleEventBody,
  type ScheduleNote,
} from './schemas'

export const EVENTS_KEY = 'schedule-events'
export const NOTES_KEY = 'schedule-notes'

export function useScheduleEventsQuery() {
  return useQuery<ScheduleEvent[]>({
    queryKey: [EVENTS_KEY],
    queryFn: ({ signal }) => apiGet('/api/schedule/events', scheduleEventsSchema, signal),
    staleTime: 30_000,
  })
}

export function useScheduleNotesQuery() {
  return useQuery<ScheduleNote[]>({
    queryKey: [NOTES_KEY],
    queryFn: ({ signal }) => apiGet('/api/schedule/notes', scheduleNotesSchema, signal),
    staleTime: 30_000,
  })
}

function useInvalidate(key: string) {
  const queryClient = useQueryClient()
  return () => void queryClient.invalidateQueries({ queryKey: [key] })
}

export function useCreateEventMutation() {
  const invalidate = useInvalidate(EVENTS_KEY)
  return useMutation<ScheduleEvent, Error, ScheduleEventBody>({
    mutationFn: (body) => apiPost('/api/schedule/events', body, scheduleEventSchema),
    onSuccess: invalidate,
  })
}

export function useUpdateEventMutation() {
  const invalidate = useInvalidate(EVENTS_KEY)
  return useMutation<ScheduleEvent, Error, { id: string; body: Partial<ScheduleEventBody> }>({
    mutationFn: ({ id, body }) => apiPatch(`/api/schedule/events/${id}`, body, scheduleEventSchema),
    onSuccess: invalidate,
  })
}

export function useDeleteEventMutation() {
  const invalidate = useInvalidate(EVENTS_KEY)
  return useMutation<void, Error, string>({
    mutationFn: (id) => apiDelete(`/api/schedule/events/${id}`),
    onSuccess: invalidate,
  })
}

export function useCompleteNoteMutation() {
  const invalidate = useInvalidate(NOTES_KEY)
  return useMutation<ScheduleNote, Error, string>({
    mutationFn: (id) => apiPatch(`/api/schedule/notes/${id}/done`, {}, scheduleNoteSchema),
    onSuccess: invalidate,
  })
}

export function useDeleteNoteMutation() {
  const invalidate = useInvalidate(NOTES_KEY)
  return useMutation<void, Error, string>({
    mutationFn: (id) => apiDelete(`/api/schedule/notes/${id}`),
    onSuccess: invalidate,
  })
}
