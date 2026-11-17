import { apiClient } from './client';
import type { CreateLetterRequest, Letter } from './types';

export async function createLetter(request: CreateLetterRequest): Promise<Letter> {
  const response = await apiClient.post<Letter>('/api/letters', request);
  return response.data;
}
