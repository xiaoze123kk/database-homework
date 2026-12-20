import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  ArrowUpRight,
  Bell,
  CalendarDays,
  CalendarPlus,
  Check,
  CheckCircle2,
  Clock3,
  DoorOpen,
  Info,
  MapPin,
  UserRound,
  UsersRound,
  X,
} from 'lucide-react';
import { api, errorMessage } from '../api';
import { useAuth } from '../auth';
import { useToast } from '../components/Toast';
import {
  Avatar,
  Badge,
  EmptyState,
  ErrorBlock,
  LoadingBlock,
  Spinner,
} from '../components/ui';
import {
  formatDuration,
  formatMonthDay,
  formatRange,
  formatTime,
  inviteMeta,
  relativeTime,
  stateMeta,
} from '../utils';

function greetingForNow() {
  const hour = new Date(Date.now() + 8 * 3600 * 1000).getUTCHours();
  if (hour < 6) return '夜深了';
  if (hour < 11) return '早上好';
  if (hour < 13) return '中午好';
  if (hour < 18) return '下午好';
  return '晚上好';
}

function dateBits(value) {
  const text = formatMonthDay(value);
  const [month = '', dayText = ''] = text.split('月');
  const weekday = formatMonthDay(value, { weekday: true }).split(' · ')[1] || '';
  return { month, day: dayText.replace('日', ''), weekday };
}

function relativeDayLabel(value, now) {
  const target = formatMonthDay(value);
  if (target === formatMonthDay(now)) return '今天';
  if (target === formatMonthDay(new Date(now.getTime() + 86400000))) return '明天';
  const bits = dateBits(value);
  return `${bits.month}月${bits.day}日`;
}

export default function DashboardPage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyKey, setBusyKey] = useState('');
  const [selectedId, setSelectedId] = useState(null);
  const isAdmin = user?.role === 'admin';

  const load = useCallback(async (initial = false) => {
    if (initial) setLoading(true);
    try {
      const result = await api('/dashboard');
      setData(result);
      setSelectedId((current) => {
        const items = result.next_meetings || [];
        if (current && items.some((item) => item.id === current)) return current;
        return items[0]?.id ?? null;
      });
      setError('');
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load(true);
  }, [load]);

  async function respond(meetingId, status) {
    setBusyKey(`${meetingId}-${status}`);
    try {
      await api(`/meetings/${meetingId}/respond`, { method: 'POST', body: { status } });
      toast(status === 'accepted' ? '已接受会议邀请' : '已婉拒本次会议邀请', 'success');
      window.dispatchEvent(new Event('notifications:refresh'));
      await load();
    } catch (err) {
      toast(errorMessage(err), 'error');
    } finally {
      setBusyKey('');
    }
  }

  if (loading) {
    return (
      <div className="page-stack dashboard-page">
        <div className="skeleton skeleton-heading" />
        <div className="skeleton skeleton-ledger" />
        <div className="dash-grid">
          <div className="skeleton skeleton-panel" />
          <div className="skeleton skeleton-ticket" />
        </div>
      </div>
    );
  }
  if (error && !data) return <ErrorBlock message={error} onRetry={() => load(true)} />;
  if (!data) return <LoadingBlock />;

  const {
    summary,
    next_meetings: nextMeetings,
    pending_invitations: pendingInvitations,
    recent_notifications: recentNotes,
  } = data;
  const now = new Date();
  const selectedMeeting = nextMeetings.find((item) => item.id === selectedId) || nextMeetings[0] || null;

  const metrics = isAdmin
    ? [
        { label: '今日会议', value: summary.today_meeting_count, note: '今天的会议安排', to: '/meetings', tone: 'cobalt' },
        { label: '即将召开', value: summary.upcoming_count, note: '尚未结束的有效会议', to: '/meetings', tone: 'jade' },
        {
          label: '在岗员工',
          value: summary.active_employee_count,
          note: `${summary.active_room_count} 间会议室可用`,
          to: '/organization',
          tone: 'amber',
        },
        { label: '待我确认', value: summary.pending_invitation_count, note: '收到的会议邀请', to: '/meetings?scope=participated', tone: 'signal' },
      ]
    : [
        { label: '待我确认', value: summary.pending_invitation_count, note: '需要回复的邀请', to: '/meetings?scope=participated', tone: 'signal' },
        { label: '即将开始', value: summary.upcoming_count, note: '进行中与未开始', to: '/meetings', tone: 'cobalt' },
        { label: '我组织的会议', value: summary.organized_count, note: '当前有效会议', to: '/meetings?scope=organized', tone: 'jade' },
        { label: '未读消息', value: summary.unread_notifications, note: '邀请与变更通知', to: '/notifications', tone: 'amber' },
      ];

  const selectedMeta = selectedMeeting ? stateMeta(selectedMeeting.state) : null;
  const selectedInvite = selectedMeeting?.my_invitation_status ? inviteMeta(selectedMeeting.my_invitation_status) : null;
  const selectedBits = selectedMeeting ? dateBits(selectedMeeting.start_time) : null;
  const acceptedPercent = selectedMeeting?.invitee_count
    ? Math.min(100, Math.round((selectedMeeting.accepted_count / selectedMeeting.invitee_count) * 100))
    : 0;

  return (
    <div className="page-stack dashboard-page">
      <header className="dash-header">
        <div className="dash-header-copy">
          <div className="dash-kicker">
            <span aria-hidden="true" />
            {formatMonthDay(now, { weekday: true })}
          </div>
          <h1>
            {greetingForNow()}，{user?.name}
          </h1>
          <p>
            {isAdmin
              ? `今天有 ${summary.today_meeting_count} 场会议，${summary.active_room_count} 间会议室可用。`
              : `今天有 ${summary.today_meeting_count} 场会议${
                  summary.pending_invitation_count
                    ? `，${summary.pending_invitation_count} 条邀请等你确认。`
                    : '，没有待确认的邀请。'
                }`}
          </p>
        </div>
        <Link to="/meetings/new" className="btn btn-primary">
          <CalendarPlus size={18} /> 发起会议
        </Link>
      </header>

      <section className="overview-ledger" aria-label="数据概览">
        {metrics.map((item) => (
          <Link to={item.to} className={`ledger-item ledger-item-${item.tone}`} key={item.label}>
            <span className="ledger-label">{item.label}</span>
            <div className="ledger-value">
              <strong>{item.value}</strong>
              <ArrowUpRight size={17} aria-hidden="true" />
            </div>
            <span className="ledger-note">{item.note}</span>
          </Link>
        ))}
      </section>

      <div className="dash-grid">
        <div className="dash-main">
          <section className="panel schedule-board" aria-labelledby="schedule-title">
            <div className="panel-heading">
              <div>
                <h2 id="schedule-title">接下来的日程</h2>
                <p>点选一场会议，查看完整信息</p>
              </div>
              <Link to="/meetings" className="text-link">
                全部会议 <ArrowRight size={15} />
              </Link>
            </div>

            {nextMeetings.length === 0 ? (
              <EmptyState
                icon={CalendarDays}
                title="暂时没有即将召开的会议"
                description="可以开始安排下一场讨论。"
                action={
                  <Link to="/meetings/new" className="btn btn-primary btn-sm">
                    <CalendarPlus size={16} /> 发起会议
                  </Link>
                }
              />
            ) : (
              <ol className="schedule-rail">
                {nextMeetings.map((item) => {
                  const sm = stateMeta(item.state);
                  const im = item.my_invitation_status ? inviteMeta(item.my_invitation_status) : null;
                  const active = selectedMeeting?.id === item.id;
                  const hasFlags = item.my_relation === 'organizer' || im || item.can_check_in;
                  return (
                    <li key={item.id}>
                      <button
                        type="button"
                        className={`schedule-slot ${active ? 'schedule-slot-active' : ''}`}
                        onClick={() => setSelectedId(item.id)}
                        aria-pressed={active}
                      >
                        <span className="slot-time">
                          <strong>{formatTime(item.start_time)}</strong>
                          <span>{relativeDayLabel(item.start_time, now)}</span>
                        </span>
                        <span className={`slot-mark slot-mark-${item.state}`} aria-hidden="true" />
                        <span className="slot-card">
                          <span className="slot-head">
                            <strong>{item.title}</strong>
                            <Badge tone={sm.tone}>{sm.label}</Badge>
                          </span>
                          <span className="slot-meta">
                            <span>
                              <MapPin size={14} /> {item.room_name}
                            </span>
                            <span>
                              <UsersRound size={14} />
                              {item.invitee_count > 0
                                ? `${item.accepted_count}/${item.invitee_count} 人已接受`
                                : '尚未邀请参会人'}
                            </span>
                          </span>
                          {hasFlags && (
                            <span className="slot-flags">
                              {item.my_relation === 'organizer' && <span className="soft-tag soft-tag-owner">我组织的</span>}
                              {im && <span className="soft-tag">我的邀请 · {im.label}</span>}
                              {item.can_check_in && (
                                <span className="soft-tag soft-tag-checkin">
                                  <span className="pulse-dot" /> 可签到
                                </span>
                              )}
                            </span>
                          )}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ol>
            )}

            <Link to="/meetings/new" className="schedule-new">
              <span>
                <CalendarPlus size={17} /> 安排一场新会议
              </span>
              <ArrowRight size={16} />
            </Link>
          </section>

          <section className="panel pending-panel" aria-labelledby="pending-title">
            <div className="panel-heading">
              <div>
                <h2 id="pending-title">
                  待确认邀请
                  {pendingInvitations.length > 0 && <span className="count-chip">{pendingInvitations.length}</span>}
                </h2>
                <p>回复后，组织者会立即看到结果</p>
              </div>
              <Link to="/meetings?scope=participated" className="text-link">
                我参与的会议 <ArrowRight size={15} />
              </Link>
            </div>
            {pendingInvitations.length === 0 ? (
              <div className="inline-empty">
                <span className="inline-empty-icon">
                  <CheckCircle2 size={18} />
                </span>
                <div>
                  <strong>所有邀请都已处理</strong>
                  <small>需要确认的会议邀请会出现在这里。</small>
                </div>
              </div>
            ) : (
              <ul className="invite-list">
                {pendingInvitations.map((item) => {
                  const bits = dateBits(item.start_time);
                  return (
                    <li className="invite-row" key={item.id}>
                      <div className="invite-date">
                        <strong>{bits.day}</strong>
                        <small>{bits.month}月</small>
                      </div>
                      <div className="invite-info">
                        <Link to={`/meetings/${item.id}`}>{item.title}</Link>
                        <span>
                          {formatRange(item.start_time, item.end_time)} · {item.room_name}
                        </span>
                        <small>
                          由 {item.organizer_name} 邀请 · {item.organizer_department}
                        </small>
                      </div>
                      <div className="invite-actions">
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          disabled={Boolean(busyKey)}
                          onClick={() => respond(item.id, 'declined')}
                        >
                          {busyKey === `${item.id}-declined` ? <Spinner size={15} /> : <X size={15} />} 婉拒
                        </button>
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          disabled={Boolean(busyKey)}
                          onClick={() => respond(item.id, 'accepted')}
                        >
                          {busyKey === `${item.id}-accepted` ? <Spinner size={15} /> : <Check size={15} />} 接受
                        </button>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </div>

        <aside className="dash-aside">
          {selectedMeeting ? (
            <article className={`meeting-ticket ticket-${selectedMeeting.state}`} aria-label="选中的会议">
              <div className="ticket-stub">
                <span className="ticket-stub-label">{relativeDayLabel(selectedMeeting.start_time, now)}</span>
                <div className="ticket-date">
                  <span>{selectedBits.month}月</span>
                  <strong>{selectedBits.day}</strong>
                  <small>{selectedBits.weekday}</small>
                </div>
                <div className="ticket-time-range">
                  <strong>{formatTime(selectedMeeting.start_time)}</strong>
                  <span>至 {formatTime(selectedMeeting.end_time)}</span>
                </div>
                <span className="ticket-serial">NO.{String(selectedMeeting.id).padStart(4, '0')}</span>
              </div>

              <div className="ticket-body">
                <div className="ticket-badges">
                  <Badge tone={selectedMeta.tone} dot>
                    {selectedMeta.label}
                  </Badge>
                  {selectedInvite && (
                    <Badge tone={selectedInvite.tone} dot>
                      {selectedInvite.label}
                    </Badge>
                  )}
                  {selectedMeeting.my_relation === 'organizer' && <span className="soft-tag soft-tag-owner">我组织的</span>}
                </div>

                <h2>{selectedMeeting.title}</h2>

                <dl className="ticket-facts">
                  <div>
                    <dt>
                      <Clock3 size={15} /> 时间
                    </dt>
                    <dd>
                      <strong>{formatMonthDay(selectedMeeting.start_time, { weekday: true })}</strong>
                      <small>
                        {formatTime(selectedMeeting.start_time)} – {formatTime(selectedMeeting.end_time)} ·{' '}
                        {formatDuration(selectedMeeting.start_time, selectedMeeting.end_time)}
                      </small>
                    </dd>
                  </div>
                  <div>
                    <dt>
                      <MapPin size={15} /> 地点
                    </dt>
                    <dd>
                      <strong>{selectedMeeting.room_name}</strong>
                      <small>
                        {selectedMeeting.room_location}
                        {selectedMeeting.room_capacity ? ` · 可容纳 ${selectedMeeting.room_capacity} 人` : ''}
                      </small>
                    </dd>
                  </div>
                  <div>
                    <dt>
                      <UserRound size={15} /> 组织者
                    </dt>
                    <dd className="ticket-organizer">
                      <Avatar name={selectedMeeting.organizer_name} size="xs" />
                      <span>
                        <strong>{selectedMeeting.organizer_name}</strong>
                        <small>{selectedMeeting.organizer_department || '系统管理员'}</small>
                      </span>
                    </dd>
                  </div>
                </dl>

                <div className="ticket-response">
                  <div className="ticket-response-head">
                    <span>参会确认</span>
                    <strong>
                      {selectedMeeting.accepted_count} / {selectedMeeting.invitee_count || 0}
                      <small> 人已接受</small>
                    </strong>
                  </div>
                  <div className="progress-track" aria-hidden="true">
                    <span style={{ width: `${acceptedPercent}%` }} />
                  </div>
                </div>

                {selectedMeeting.my_invitation_status === 'pending' && (
                  <p className="ticket-note">
                    <Info size={15} /> 这场会议还等你确认，可在「待确认邀请」中直接回复。
                  </p>
                )}

                <div className="ticket-actions">
                  {selectedMeeting.can_check_in && (
                    <Link to={`/meetings/${selectedMeeting.id}`} className="btn btn-gold">
                      去签到 <ArrowRight size={16} />
                    </Link>
                  )}
                  <Link to={`/meetings/${selectedMeeting.id}`} className="btn btn-primary">
                    查看会议详情 <ArrowRight size={16} />
                  </Link>
                </div>
              </div>
            </article>
          ) : (
            <div className="panel next-empty">
              <EmptyState
                icon={CalendarDays}
                title="暂无即将召开的会议"
                description="发起一场会议后，这里会显示最近的一场安排。"
              />
            </div>
          )}

          <section className="panel notes-panel" aria-labelledby="notes-title">
            <div className="panel-heading">
              <div>
                <h2 id="notes-title">最近消息</h2>
              </div>
              <Link to="/notifications" className="text-link">
                全部 <ArrowRight size={14} />
              </Link>
            </div>
            {recentNotes.length === 0 ? (
              <div className="inline-empty">
                <span className="inline-empty-icon">
                  <Bell size={18} />
                </span>
                <div>
                  <strong>暂无消息</strong>
                  <small>会议邀请与变更通知会出现在这里。</small>
                </div>
              </div>
            ) : (
              <ul className="mini-note-list">
                {recentNotes.slice(0, 4).map((note) => (
                  <li key={note.id}>
                    <Link to="/notifications" className={`mini-note ${!note.is_read ? 'mini-note-unread' : ''}`}>
                      <span className={`note-dot note-dot-${note.type}`} />
                      <span className="mini-note-copy">
                        <strong>{note.title}</strong>
                        <small>{relativeTime(note.created_at)}</small>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {isAdmin && (
            <section className="quick-manage">
              <span className="quick-manage-label">管理入口</span>
              <div className="quick-manage-grid">
                <Link to="/organization">
                  <UsersRound size={17} /> 组织与员工
                </Link>
                <Link to="/rooms">
                  <DoorOpen size={17} /> 会议室管理
                </Link>
              </div>
            </section>
          )}
        </aside>
      </div>
    </div>
  );
}
