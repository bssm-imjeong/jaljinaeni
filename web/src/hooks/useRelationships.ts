import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { retryUnlessClientError } from '../api/client';
import {
  createRelationship,
  deleteRelationship,
  fetchRelationships,
  updateRelationship,
} from '../api/relationships';
import type { RelationshipRequest } from '../api/types';

function relationshipsKey(deviceId: string) {
  return ['devices', deviceId, 'relationships'];
}

export function useRelationships(deviceId: string) {
  return useQuery({
    queryKey: relationshipsKey(deviceId),
    queryFn: () => fetchRelationships(deviceId),
    enabled: deviceId.length > 0,
    retry: retryUnlessClientError,
  });
}

/** 관계를 만들거나 고치거나 지운 뒤 목록을 다시 받는다. */
function useInvalidateRelationships(deviceId: string) {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: relationshipsKey(deviceId) });
}

export function useCreateRelationship(deviceId: string) {
  const invalidate = useInvalidateRelationships(deviceId);
  return useMutation({
    mutationFn: (request: RelationshipRequest) => createRelationship(deviceId, request),
    onSuccess: invalidate,
  });
}

export function useUpdateRelationship(deviceId: string) {
  const invalidate = useInvalidateRelationships(deviceId);
  return useMutation({
    mutationFn: ({ id, request }: { id: number; request: RelationshipRequest }) => updateRelationship(id, request),
    onSuccess: invalidate,
  });
}

export function useDeleteRelationship(deviceId: string) {
  const invalidate = useInvalidateRelationships(deviceId);
  return useMutation({
    mutationFn: deleteRelationship,
    onSuccess: invalidate,
  });
}
