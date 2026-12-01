import { AtomListResponse, ResourceAtomResponse } from '../../types/clinical';
import { apiClient } from './client';

export interface DictionaryFilterParams {
  suggested_level?: number;
  target_phoneme?: string;
  semantic_category?: string;
  template?: string;
  hardware?: string;
  target_metric?: string;
  limit?: number;
  offset?: number;
}

export const dictionaryService = {
  async listAtoms(params?: DictionaryFilterParams): Promise<AtomListResponse> {
    const response = await apiClient.get<AtomListResponse>('/api/v1/dictionary/atoms', {
      params,
    });
    return response.data;
  },

  async getAtom(atomId: string): Promise<ResourceAtomResponse> {
    const response = await apiClient.get<ResourceAtomResponse>(
      `/api/v1/dictionary/atoms/${atomId}`
    );
    return response.data;
  },
};
