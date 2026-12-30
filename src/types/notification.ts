export interface Notification {
  id: number;
  actor_id: number;
  issue_id: string;
  message_id: number | null;
  type: 'chat_message' | 'issue_assigned';
  created_at: string;
  read_at: string | null;
}
