import { apiClient } from './client';
import type { Relationship, RelationshipRequest } from './types';

/** GET /api/devices/{device_id}/relationships: 내 우체통에서 편지를 주고받는 상대들 */
export async function fetchRelationships(deviceId: string): Promise<Relationship[]> {
  const response = await apiClient.get<{ relationships: Relationship[] }>(
    `/api/devices/${encodeURIComponent(deviceId)}/relationships`,
  );
  return response.data.relationships;
}

export async function createRelationship(deviceId: string, request: RelationshipRequest): Promise<Relationship> {
  const response = await apiClient.post<Relationship>(
    `/api/devices/${encodeURIComponent(deviceId)}/relationships`,
    request,
  );
  return response.data;
}

export async function updateRelationship(id: number, request: RelationshipRequest): Promise<Relationship> {
  const response = await apiClient.put<Relationship>(`/api/relationships/${id}`, request);
  return response.data;
}

export async function deleteRelationship(id: number): Promise<void> {
  await apiClient.delete(`/api/relationships/${id}`);
}
