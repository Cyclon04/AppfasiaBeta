import { apiClient } from './client';

export interface GuardianNotificationItem {
  notification_id: string;
  patient_id: string;
  category: string;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface NotificationListResponse {
  patient_id: string;
  unread_count: number;
  items: GuardianNotificationItem[];
}

export const notificationService = {
  async list(patientId: string): Promise<NotificationListResponse> {
    const res = await apiClient.get<NotificationListResponse>(
      `/api/v1/notifications/${patientId}`
    );
    return res.data;
  },

  async markRead(patientId: string, notificationId: string): Promise<GuardianNotificationItem> {
    const res = await apiClient.patch<GuardianNotificationItem>(
      `/api/v1/notifications/${patientId}/${notificationId}/read`
    );
    return res.data;
  },

  async markAllRead(patientId: string): Promise<void> {
    await apiClient.post(`/api/v1/notifications/${patientId}/read-all`);
  },
};
