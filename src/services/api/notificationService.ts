import { Notification } from '../../types/notification';
import { apiClient, buildApiUrl, getAuthHeaders } from './apiClient';

const path = '/notifications';

export const notificationService = {
  list: () => apiClient.get<Notification[]>(path),
  unreadCount: () => apiClient.get<{ unread_count: number }>(`${path}/unread-count`),
  markRead: (id: number) => apiClient.patch(`${path}/${id}/read`),
  markAssignmentRead: (issueId: string) =>
    apiClient.post(`${path}/issues/${encodeURIComponent(issueId)}/assignment-read`),
  markChatRead: (issueId: string, messageIds: number[]) =>
    apiClient.post(`${path}/issues/${encodeURIComponent(issueId)}/chat-read`, {
      message_ids: messageIds
    })
};

export async function streamNotificationUpdates(signal: AbortSignal, onUpdate: () => void) {
  const response = await fetch(buildApiUrl(`${path}/events`), {
    headers: getAuthHeaders({ Accept: 'text/event-stream' }),
    signal
  });
  if (!response.ok || !response.body || !response.headers.get('content-type')?.includes('text/event-stream')) {
    throw new Error('Unable to connect to the notification stream.');
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = '';
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) return;
      pending += value;
      const frames = pending.split(/\r?\n\r?\n/);
      pending = frames.pop() ?? '';
      if (frames.some((frame) => /^event:[ \t]*notifications_updated\r?$/m.test(frame))) {
        onUpdate();
      }
    }
  } finally {
    reader.releaseLock();
  }
}
