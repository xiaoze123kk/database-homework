import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Ban,
  Bell,
  BellOff,
  CalendarClock,
  CheckCheck,
  ChevronRight,
  Mail,
} from 'lucide-react';
import { api, errorMessage } from '../api';
import { useToast } from '../components/Toast';
import {
  EmptyState,
  ErrorBlock,
  PageHeader,
  Spinner,
} from '../components/ui';
import { cx, formatDateTime, relativeTime } from '../utils';

const TYPE_META = {
  invitation: { icon: Mail, className: 'note-type-invite', label: '会议邀请' },
  meeting_updated: { icon: CalendarClock, className: 'note-type-update', label: '安排变更' },
  meeting_cancelled: { icon: Ban, className: 'note-type-cancel', label: '会议取消' },
};

export default function NotificationsPage() {
  const navigate = useNavigate();
  const { toast } = useToast();
  const [items, setItems] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [filter, setFilter] = useState('all');
  const [busyKey, setBusyKey] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const result = await api('/notifications');
      setItems(result.items || []);
      setUnreadCount(result.unread_count || 0);
      setError('');
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const filtered = useMemo(
    () => (filter === 'unread' ? items.filter((item) => !item.is_read) : items),
    [items, filter],
  );

  async function markRead(item) {
    if (item.is_read) return;
    setBusyKey(`read-${item.id}`);
    try {
      const result = await api(`/notifications/${item.id}/read`, { method: 'POST' });
      setItems((previous) =>
        previous.map((note) => (note.id === item.id ? { ...note, is_read: true, read_at: new Date().toISOString() } : note)),
      );
      setUnreadCount(result.unread_count || 0);
      window.dispatchEvent(new Event('notifications:refresh'));
    } catch (err) {
      toast(errorMessage(err), 'error');
    } finally {
      setBusyKey('');
    }
  }

  async function openNotification(item) {
    if (!item.is_read) await markRead(item);
    if (item.meeting_id) navigate(`/meetings/${item.meeting_id}`);
  }

  async function markAllRead() {
    if (unreadCount === 0) return;
    setBusyKey('read-all');
    try {
      await api('/notifications/read-all', { method: 'POST' });
      const now = new Date().toISOString();
      setItems((previous) => previous.map((note) => ({ ...note, is_read: true, read_at: note.read_at || now })));
      setUnreadCount(0);
      toast('所有消息已标为已读', 'success');
      window.dispatchEvent(new Event('notifications:refresh'));
    } catch (err) {
      toast(errorMessage(err), 'error');
    } finally {
      setBusyKey('');
    }
  }

  return (
    <div className="page-stack notifications-page">
      <PageHeader
        eyebrow="INBOX"
        title="消息中心"
        subtitle="会议邀请、安排变更与取消通知都会汇集在这里，重要动态不再错过。"
        actions={
          <button
            type="button"
            className="btn btn-secondary"
            onClick={markAllRead}
            disabled={unreadCount === 0 || Boolean(busyKey)}
          >
            {busyKey === 'read-all' ? <Spinner size={16} /> : <CheckCheck size={17} />}
            全部标为已读
          </button>
        }
      />

      <div className="notifications-toolbar panel">
        <div className="tab-bar" role="tablist" aria-label="消息筛选">
          <button
            type="button"
            role="tab"
            aria-selected={filter === 'all'}
            className={cx('tab-button', filter === 'all' && 'tab-button-active')}
            onClick={() => setFilter('all')}
          >
            <Bell size={16} /> 全部消息
            <span className="tab-count">{items.length}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={filter === 'unread'}
            className={cx('tab-button', filter === 'unread' && 'tab-button-active')}
            onClick={() => setFilter('unread')}
          >
            <Mail size={16} /> 未读消息
            <span className={cx('tab-count', unreadCount > 0 && 'tab-count-alert')}>{unreadCount}</span>
          </button>
        </div>
        <span className="notifications-count-note">
          {unreadCount > 0 ? `还有 ${unreadCount} 条消息未读` : '所有消息均已阅读'}
        </span>
      </div>

      {loading ? (
        <div className="panel loading-block">
          <Spinner size={22} /> 正在加载消息…
        </div>
      ) : error ? (
        <div className="panel">
          <ErrorBlock message={error} onRetry={load} />
        </div>
      ) : filtered.length === 0 ? (
        <div className="panel">
          <EmptyState
            icon={filter === 'unread' ? BellOff : Bell}
            title={filter === 'unread' ? '没有未读消息' : '暂时没有消息'}
            description={
              filter === 'unread'
                ? '所有会议通知都已阅读，保持这份从容。'
                : '收到会议邀请、会议安排变更或取消通知时，会显示在这里。'
            }
            action={
              filter === 'unread' && items.length > 0 ? (
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setFilter('all')}>
                  查看全部消息
                </button>
              ) : null
            }
          />
        </div>
      ) : (
        <div className="notification-list">
          {filtered.map((item) => {
            const meta = TYPE_META[item.type] || TYPE_META.invitation;
            const Icon = meta.icon;
            return (
              <article
                key={item.id}
                className={cx('notification-item panel', !item.is_read && 'notification-item-unread')}
                onClick={() => openNotification(item)}
              >
                <span className={`notification-icon ${meta.className}`}>
                  <Icon size={21} />
                </span>
                <div className="notification-main">
                  <div className="notification-top">
                    <div className="notification-title-row">
                      {!item.is_read && <span className="unread-dot" aria-label="未读" />}
                      <h3>{item.title}</h3>
                      <span className="notification-type">{meta.label}</span>
                    </div>
                    <span className="notification-time" title={formatDateTime(item.created_at, { year: true })}>
                      {relativeTime(item.created_at)}
                    </span>
                  </div>
                  <p>{item.body}</p>
                  <div className="notification-bottom">
                    <span>{formatDateTime(item.created_at, { year: true, weekday: true })}</span>
                    {item.meeting_id && (
                      <button
                        type="button"
                        className="notification-link notification-link-btn"
                        onClick={(event) => {
                          event.stopPropagation();
                          openNotification(item);
                        }}
                      >
                        查看会议详情 <ChevronRight size={15} />
                      </button>
                    )}
                  </div>
                </div>
                {!item.is_read && (
                  <button
                    type="button"
                    className="btn btn-secondary btn-xs notification-read-btn"
                    onClick={(event) => {
                      event.stopPropagation();
                      markRead(item);
                    }}
                    disabled={busyKey === `read-${item.id}`}
                  >
                    {busyKey === `read-${item.id}` ? <Spinner size={13} /> : null} 标为已读
                  </button>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
