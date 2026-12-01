import { ChatbotAskRequest, ChatbotAskResponse } from '../../types/clinical';
import { apiClient } from './client';

export interface PersistedChatMessage {
  id: number;
  patient_id: string;
  role: 'user' | 'assistant';
  text: string;
  source: 'gemini' | 'fallback';
  red_flag_detected: boolean;
  created_at: string;
}

export const chatbotService = {
  async ask(payload: ChatbotAskRequest): Promise<ChatbotAskResponse> {
    const response = await apiClient.post<ChatbotAskResponse>(
      '/api/v1/chatbot/ask',
      payload,
      { timeout: 25000 }
    );
    return response.data;
  },

  async getHistory(patientId: string): Promise<PersistedChatMessage[]> {
    const response = await apiClient.get<PersistedChatMessage[]>(
      `/api/v1/chatbot/history/${patientId}`
    );
    return response.data;
  },

  async clearHistory(patientId: string): Promise<void> {
    await apiClient.delete(`/api/v1/chatbot/history/${patientId}`);
  },
};
