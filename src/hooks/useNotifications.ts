import { useCallback, useEffect, useRef, useState } from 'react';
import { notificationService, streamNotificationUpdates } from '../services/api/notificationService';
import { Notification } from '../types/notification';

export function useNotifications() {
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const requestVersion = useRef(0);

  const refresh = useCallback(async () => {
    const version = ++requestVersion.current;
    const [list, count] = await Promise.all([notificationService.list(), notificationService.unreadCount()]);
    if (version !== requestVersion.current) return;
    if (list.success && list.data) setNotifications(list.data.filter((item) => item.read_at === null));
    if (count.success && count.data) setUnreadCount(count.data.unread_count);
    setError(list.success && count.success ? '' : 'Unable to refresh notifications.');
    setLoading(false);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let reconnectTimer: ReturnType<typeof setTimeout>;
    const connect = () => {
      void refresh();
      void streamNotificationUpdates(controller.signal, refresh)
        .catch(() => undefined)
        .finally(() => {
          if (!controller.signal.aborted) reconnectTimer = setTimeout(connect, 3000);
        });
    };
    connect();
    return () => {
      controller.abort();
      clearTimeout(reconnectTimer);
      requestVersion.current++;
    };
  }, [refresh]);

  function removeReadNotification(id: number) {
    setNotifications((items) => items.filter((item) => item.id !== id));
    void refresh();
  }

  return { notifications, unreadCount, loading, error, refresh, removeReadNotification };
}
