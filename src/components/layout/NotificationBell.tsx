import { useState } from 'react';
import Dropdown from 'react-bootstrap/Dropdown';
import { useNavigate } from 'react-router-dom';
import { useNotifications } from '../../hooks/useNotifications';
import { notificationService } from '../../services/api/notificationService';
import { Notification } from '../../types/notification';

export function NotificationBell() {
  const navigate = useNavigate();
  const { notifications, unreadCount, loading, error, refresh, removeReadNotification } = useNotifications();
  const [show, setShow] = useState(false);
  const [openingId, setOpeningId] = useState<number | null>(null);
  const [readError, setReadError] = useState('');

  async function openNotification(notification: Notification) {
    if (openingId !== null) return;
    setReadError('');
    setOpeningId(notification.id);
    const result = await notificationService.markRead(notification.id);
    setOpeningId(null);
    if (!result.success) {
      setReadError('Unable to mark the notification as read. Try again.');
      return;
    }
    removeReadNotification(notification.id);
    setShow(false);
    navigate(`/issues/${encodeURIComponent(notification.issue_id)}`, {
      state: { openMessages: notification.type === 'chat_message' }
    });
  }

  return (
    <Dropdown
      align="end"
      autoClose="outside"
      show={show}
      onToggle={(nextShow) => {
        setShow(nextShow);
        if (nextShow) void refresh();
      }}
    >
      <Dropdown.Toggle
        id="notification-bell"
        variant="light"
        className="notification-bell-toggle rounded-circle p-2 text-dark border-0"
        aria-label={`Notifications, ${unreadCount} unread`}
      >
        <span
          className={`notification-bell-icon${unreadCount > 0 ? ' has-unread' : ''}`}
          aria-hidden="true"
        >
          <i className="bi bi-bell-fill" />
          {unreadCount > 0 && (
            <span className={`notification-bell-count${unreadCount > 9 ? ' notification-bell-count-compact' : ''}`}>
              {unreadCount > 99 ? '99+' : unreadCount}
            </span>
          )}
        </span>
      </Dropdown.Toggle>
      <Dropdown.Menu style={{ width: 'min(20rem, 85vw)', maxHeight: '65vh', overflowY: 'auto' }}>
        <Dropdown.Header>Notifications</Dropdown.Header>
        {(error || readError) && <div role="status" className="px-3 py-2 small text-danger">{readError || error}</div>}
        {loading && <div className="px-3 py-2 small text-muted">Loading notifications…</div>}
        {!loading && !error && notifications.length === 0 && (
          <div className="px-3 py-2 small text-muted">No unread notifications.</div>
        )}
        {notifications.map((notification) => (
          <Dropdown.Item
            as="button"
            key={notification.id}
            className="text-wrap py-2"
            disabled={openingId !== null}
            onClick={() => void openNotification(notification)}
          >
            <span className="fw-semibold">
              {notification.type === 'chat_message' ? 'New issue message' : 'Issue assignment updated'}
              <span className="visually-hidden"> (unread)</span>
            </span>
            <time className="d-block small text-muted" dateTime={notification.created_at}>
              {new Date(notification.created_at).toLocaleString()}
            </time>
          </Dropdown.Item>
        ))}
      </Dropdown.Menu>
    </Dropdown>
  );
}
