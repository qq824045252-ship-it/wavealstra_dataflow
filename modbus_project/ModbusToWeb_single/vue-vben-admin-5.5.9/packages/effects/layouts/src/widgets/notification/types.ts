interface NotificationItem {
  avatar: string;
  date: string;
  id?: string;
  isRead?: boolean;
  level?: 'critical' | 'info' | 'success' | 'warning';
  message: string;
  title: string;
}

export type { NotificationItem };
