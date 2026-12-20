import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  Ban,
  CalendarDays,
  Check,
  CheckCircle2,
  ClipboardList,
  Clock3,
  Copy,
  DoorOpen,
  FileText,
  Info,
  KeyRound,
  ListChecks,
  LockKeyhole,
  MapPin,
  Pencil,
  Plus,
  QrCode,
  ShieldCheck,
  UserCheck,
  UserMinus,
  UserRound,
  UsersRound,
  X,
} from 'lucide-react';
import { api, errorMessage } from '../api';
import { useAuth } from '../auth';
import { useToast } from '../components/Toast';
import ParticipantPicker from '../components/ParticipantPicker';
import MinutesModal from '../components/MinutesModal';
import {
  Avatar,
  Badge,
  ConfirmDialog,
  EmptyState,
  ErrorBlock,
  Modal,
  Spinner,
} from '../components/ui';
import {
  cx,
  formatDateTime,
  formatDuration,
  formatMonthDay,
  formatRange,
  formatTime,
  inviteMeta,
  relativeTime,
  stateMeta,
} from '../utils';

function splitLines(text) {
  return String(text || '')
    .split(/\r?\n/)
    .map((line) => line.replace(/^\s*(\d+[.、)）]|[-•·])\s*/, '').trim())
    .filter(Boolean);
}

function MinutesView({ minutes }) {
  const discussionLines = splitLines(minutes.discussion);
  const conclusionLines = splitLines(minutes.conclusions);
  return (
    <div className="minutes-view">
      <div className="minutes-meta">
        <span>
          <Avatar name={minutes.created_by_name} size="xs" /> 由 {minutes.created_by_name} 整理
        </span>
        <span>最近更新于 {relativeTime(minutes.updated_at)}</span>
      </div>
      <div className="minutes-block">
        <h4>会议内容</h4>
        <p className="prose-block">{minutes.content}</p>
      </div>
      <div className="minutes-two-col">
        <div className="minutes-block">
          <h4>讨论事项</h4>
          {discussionLines.length ? (
            <ul className="minutes-lines">
              {discussionLines.map((line, index) => (
                <li key={index}>{line}</li>
              ))}
            </ul>
          ) : (
            <p className="muted-text">暂未记录讨论事项</p>
          )}
        </div>
        <div className="minutes-block minutes-conclusions">
          <h4>会议结论</h4>
          {conclusionLines.length ? (
            <ul className="minutes-lines">
              {conclusionLines.map((line, index) => (
                <li key={index}>{line}</li>
              ))}
            </ul>
          ) : (
            <p className="muted-text">暂未记录会议结论</p>
          )}
        </div>
      </div>
      <div className="minutes-block">
        <h4>
          后续待办事项 <span className="count-chip">{minutes.action_items?.length || 0}</span>
        </h4>
        {minutes.action_items?.length ? (
          <div className="action-view-list">
            {minutes.action_items.map((item, index) => (
              <div className="action-view-item" key={item.id}>
                <span className="action-view-index">{String(index + 1).padStart(2, '0')}</span>
                <p>{item.content}</p>
                <div className="action-view-owner">
                  <Avatar name={item.owner_name} size="xs" />
                  <span>
                    <strong>{item.owner_name}</strong>
                    <small>{item.owner_department || item.owner_title || '责任人'}</small>
                  </span>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="muted-text">本次会议暂无后续待办事项</p>
        )}
      </div>
    </div>
  );
}

function CheckInModal({ open, onClose, meeting, onSuccess }) {
  const { toast } = useToast();
  const [code, setCode] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (open) {
      setCode('');
      setError('');
      setBusy(false);
    }
  }, [open]);

  async function handleSubmit(event) {
    event.preventDefault();
    if (!code || code.length < 6) {
      setError('请输入完整的签到码');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const result = await api('/check-ins', { method: 'POST', body: { code } });
      toast(result.message || '签到成功', 'success');
      onSuccess?.(result);
      onClose();
    } catch (err) {
      setError(errorMessage(err));
      if (err?.code === 'ALREADY_CHECKED_IN') onSuccess?.(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="会议签到"
      subtitle="请输入会议组织者提供的签到码"
      size="sm"
      closeDisabled={busy}
    >
      <form className="checkin-form" onSubmit={handleSubmit}>
        <div className="checkin-form-meeting">
          <span className="checkin-form-icon">
            <CalendarDays size={20} />
          </span>
          <div>
            <strong>{meeting.title}</strong>
            <small>
              {formatRange(meeting.start_time, meeting.end_time)} · {meeting.room_name}
            </small>
          </div>
        </div>
        <label htmlFor="checkin-code" className="field-label">
          签到码
        </label>
        <input
          id="checkin-code"
          className="checkin-code-input"
          type="text"
          inputMode="text"
          autoComplete="one-time-code"
          autoCapitalize="characters"
          spellCheck={false}
          maxLength={8}
          placeholder="请输入 8 位签到码"
          value={code}
          onChange={(event) => {
            setCode(event.target.value.toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 8));
            setError('');
          }}
          autoFocus
          disabled={busy}
        />
        <p className="checkin-form-hint">
          <Info size={14} /> 签到仅在会议开始前 30 分钟至会议结束前开放，且每位参会人只能签到一次。
        </p>
        {error && (
          <div className="form-alert" role="alert">
            {error}
          </div>
        )}
        <div className="checkin-form-actions">
          <button type="button" className="btn btn-secondary" onClick={onClose} disabled={busy}>
            取消
          </button>
          <button type="submit" className="btn btn-primary" disabled={busy || code.length < 6}>
            {busy ? <Spinner size={16} /> : <Check size={16} />} 确认签到
          </button>
        </div>
      </form>
    </Modal>
  );
}

export default function MeetingDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const { toast } = useToast();

  const [meeting, setMeeting] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [refreshTick, setRefreshTick] = useState(0);
  const [supportUsers, setSupportUsers] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [busyAction, setBusyAction] = useState('');
  const [cancelOpen, setCancelOpen] = useState(false);
  const [cancelBusy, setCancelBusy] = useState(false);
  const [checkInOpen, setCheckInOpen] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [addBusy, setAddBusy] = useState(false);
  const [removeTarget, setRemoveTarget] = useState(null);
  const [removeBusy, setRemoveBusy] = useState(false);
  const [minutesOpen, setMinutesOpen] = useState(false);

  useEffect(() => {
    setMeeting(null);
    setLoading(true);
    setRefreshTick(0);
  }, [id]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const result = await api(`/meetings/${id}`);
        if (active) {
          setMeeting(result);
          setLoadError('');
        }
      } catch (err) {
        if (active) setLoadError(errorMessage(err));
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [id, refreshTick]);

  useEffect(() => {
    let active = true;
    Promise.all([api('/users'), api('/departments')])
      .then(([userRes, deptRes]) => {
        if (!active) return;
        setSupportUsers(userRes.items || []);
        setDepartments(deptRes.items || []);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const refresh = useCallback(() => setRefreshTick((value) => value + 1), []);

  async function respond(status) {
    setBusyAction(status);
    try {
      const result = await api(`/meetings/${id}/respond`, { method: 'POST', body: { status } });
      setMeeting(result);
      toast(status === 'accepted' ? '已接受会议邀请' : '已婉拒本次会议邀请', 'success');
      window.dispatchEvent(new Event('notifications:refresh'));
    } catch (err) {
      toast(errorMessage(err), 'error');
      refresh();
    } finally {
      setBusyAction('');
    }
  }

  async function confirmCancel() {
    setCancelBusy(true);
    try {
      const result = await api(`/meetings/${id}/cancel`, { method: 'POST' });
      setMeeting(result);
      setCancelOpen(false);
      toast('会议已取消，已通知所有受邀人员并释放会议室', 'success');
      window.dispatchEvent(new Event('notifications:refresh'));
    } catch (err) {
      toast(errorMessage(err), 'error');
    } finally {
      setCancelBusy(false);
    }
  }

  async function copyCode() {
    if (!meeting?.check_in_code) return;
    try {
      await navigator.clipboard.writeText(meeting.check_in_code);
      toast('签到码已复制到剪贴板', 'success');
    } catch {
      toast('复制失败，请手动选择签到码', 'error');
    }
  }

  async function handleAddParticipants(ids) {
    setPickerOpen(false);
    if (!ids.length) return;
    setAddBusy(true);
    try {
      const result = await api(`/meetings/${id}/participants`, {
        method: 'POST',
        body: { user_ids: ids },
      });
      setMeeting(result);
      toast(`已添加 ${ids.length} 位参会人，并发送会议邀请`, 'success');
    } catch (err) {
      toast(errorMessage(err), 'error');
    } finally {
      setAddBusy(false);
    }
  }

  async function confirmRemove() {
    if (!removeTarget) return;
    setRemoveBusy(true);
    try {
      const result = await api(`/meetings/${id}/participants/${removeTarget.user_id}`, {
        method: 'DELETE',
      });
      setMeeting(result);
      toast(`已将 ${removeTarget.name} 移出参会名单`, 'success');
      setRemoveTarget(null);
    } catch (err) {
      toast(errorMessage(err), 'error');
    } finally {
      setRemoveBusy(false);
    }
  }

  const pickerUsers = useMemo(() => {
    if (!meeting) return [];
    const existing = new Set(meeting.participants.map((person) => person.user_id));
    return supportUsers.filter((person) => !existing.has(person.id));
  }, [meeting, supportUsers]);

  if (loading && !meeting) {
    return (
      <div className="page-stack">
        <div className="skeleton skeleton-heading" />
        <div className="panel skeleton skeleton-detail-hero" />
        <div className="detail-grid">
          <div className="skeleton skeleton-detail-main" />
          <div className="skeleton skeleton-detail-aside" />
        </div>
      </div>
    );
  }
  if (!meeting) {
    return (
      <div className="page-stack">
        <Link to="/meetings" className="back-link">
          <ArrowLeft size={16} /> 返回会议列表
        </Link>
        <div className="panel">
          <EmptyState
            icon={LockKeyhole}
            title="无法查看这场会议"
            description={loadError || '您没有权限访问这场会议，或会议已不存在。'}
            action={
              <Link to="/meetings" className="btn btn-secondary btn-sm">
                返回会议列表
              </Link>
            }
          />
        </div>
      </div>
    );
  }

  const sm = stateMeta(meeting.state);
  const im = inviteMeta(meeting.my_invitation_status);
  const isOrganizer = meeting.my_relation === 'organizer';
  const isManager = user?.role === 'admin' || isOrganizer;
  const isParticipant = Boolean(meeting.my_invitation_status);
  const permissions = meeting.permissions || {};
  const windowInfo = meeting.check_in_window || { state: 'closed', opens_at: '', closes_at: '' };
  const windowMeta =
    meeting.state === 'cancelled'
      ? { label: '已取消', tone: 'red' }
      : windowInfo.state === 'open'
        ? { label: '签到进行中', tone: 'amber' }
        : windowInfo.state === 'not_open'
          ? { label: '尚未开放', tone: 'slate' }
          : { label: meeting.state === 'ended' ? '已结束' : '已关闭', tone: 'slate' };
  const acceptedCount = meeting.accepted_count || 0;
  const checkedInCount = meeting.checked_in_count || 0;
  const attendanceRate = acceptedCount ? Math.min(100, Math.round((checkedInCount / acceptedCount) * 100)) : 0;
  const agendaLines = splitLines(meeting.agenda);
  const myCheckedIn = Boolean(meeting.my_checked_in_at);
  const participants = meeting.participants || [];

  return (
    <div className="page-stack meeting-detail-page">
      <div className="detail-nav-row">
        <Link to="/meetings" className="back-link">
          <ArrowLeft size={16} /> 返回会议列表
        </Link>
        <span className="detail-nav-id">会议编号 #{String(meeting.id).padStart(4, '0')}</span>
      </div>

      <section className="panel detail-hero">
        <div className="detail-hero-top">
          <div className="detail-hero-badges">
            <Badge tone={sm.tone} dot>
              {sm.label}
            </Badge>
            {isParticipant && (
              <Badge tone={im.tone} dot>
                我的邀请 · {im.label}
              </Badge>
            )}
            {isOrganizer && <span className="soft-tag soft-tag-owner">我组织的会议</span>}
            {meeting.has_minutes && (
              <span className="soft-tag">
                <ClipboardList size={13} /> 已归档纪要
              </span>
            )}
          </div>
          <div className="detail-hero-actions">
            {permissions.can_edit && (
              <Link to={`/meetings/${meeting.id}/edit`} className="btn btn-secondary btn-sm">
                <Pencil size={16} /> 编辑会议
              </Link>
            )}
            {permissions.can_cancel && (
              <button
                type="button"
                className="btn btn-danger-soft btn-sm"
                onClick={() => setCancelOpen(true)}
              >
                <Ban size={16} /> 取消会议
              </button>
            )}
          </div>
        </div>
        <h2>{meeting.title}</h2>
        <div className="detail-meta-grid">
          <div className="detail-meta-item">
            <span className="detail-meta-icon">
              <CalendarDays size={19} />
            </span>
            <div>
              <small>会议时间</small>
              <strong>{formatRange(meeting.start_time, meeting.end_time)}</strong>
              <span>时长 {formatDuration(meeting.start_time, meeting.end_time)}</span>
            </div>
          </div>
          <div className="detail-meta-item">
            <span className="detail-meta-icon">
              <DoorOpen size={19} />
            </span>
            <div>
              <small>会议地点</small>
              <strong>{meeting.room_name}</strong>
              <span>
                {meeting.room_location} · 可容纳 {meeting.room_capacity} 人
                {!meeting.room_is_active && ' · 已停用'}
              </span>
            </div>
          </div>
          <div className="detail-meta-item">
            <span className="detail-meta-icon">
              <UserRound size={19} />
            </span>
            <div>
              <small>会议组织者</small>
              <strong className="meta-with-avatar">
                <Avatar name={meeting.organizer_name} size="xs" /> {meeting.organizer_name}
              </strong>
              <span>
                {meeting.organizer_department || '系统管理员'}
                {meeting.organizer_title ? ` · ${meeting.organizer_title}` : ''}
              </span>
            </div>
          </div>
          <div className="detail-meta-item">
            <span className="detail-meta-icon">
              <UsersRound size={19} />
            </span>
            <div>
              <small>参会确认</small>
              <strong>
                {acceptedCount} / {meeting.invitee_count} 人已接受
              </strong>
              <span>
                待确认 {meeting.pending_count} · 已拒绝 {meeting.declined_count}
              </span>
            </div>
          </div>
        </div>
      </section>

      {meeting.state === 'cancelled' && (
        <div className="cancelled-banner" role="status">
          <span className="cancelled-banner-icon">
            <Ban size={19} />
          </span>
          <div>
            <strong>这场会议已取消</strong>
            <p>
              {meeting.cancelled_by_name ? `由 ${meeting.cancelled_by_name} 于 ${formatDateTime(meeting.cancelled_at)} 取消 · ` : ''}
              会议室预约已释放；会议历史、参会记录与签到记录均已保留。
            </p>
          </div>
        </div>
      )}

      <div className="detail-grid">
        <div className="detail-main">
          <section className="panel detail-section">
            <div className="detail-section-heading">
              <span className="detail-section-icon">
                <FileText size={19} />
              </span>
              <div>
                <h3>会议内容</h3>
                <p>了解本次会议的背景、目标与讨论重点</p>
              </div>
            </div>
            <p className={cx('prose-block detail-content-text', !meeting.content && 'muted-text')}>
              {meeting.content || '组织者暂未填写会议内容。'}
            </p>
            <div className="detail-agenda">
              <h4>
                <ListChecks size={17} /> 会议议程
              </h4>
              {agendaLines.length ? (
                <ol className="agenda-lines">
                  {agendaLines.map((line, index) => (
                    <li key={index}>
                      <span>{String(index + 1).padStart(2, '0')}</span>
                      <p>{line}</p>
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="muted-text">组织者暂未填写会议议程。</p>
              )}
            </div>
          </section>

          <section className="panel detail-section minutes-section">
            <div className="detail-section-heading minutes-heading">
              <span className="detail-section-icon detail-section-icon-gold">
                <ClipboardList size={19} />
              </span>
              <div>
                <h3>会议纪要</h3>
                <p>{meeting.minutes ? '决议与待办一目了然，方便会后回顾与跟进' : '会议结束后由组织者整理并发布'}</p>
              </div>
              {meeting.minutes && permissions.can_edit_minutes && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm minutes-edit-btn"
                  onClick={() => setMinutesOpen(true)}
                >
                  <Pencil size={15} /> 编辑纪要
                </button>
              )}
            </div>
            {meeting.minutes ? (
              <MinutesView minutes={meeting.minutes} />
            ) : permissions.can_edit_minutes ? (
              <div className="minutes-empty minutes-empty-action">
                <div className="minutes-empty-icon">
                  <ClipboardList size={24} />
                </div>
                <div>
                  <strong>会议已结束，整理一下会议纪要吧</strong>
                  <p>记录讨论事项、会议结论与后续待办，让会议成果真正落地。</p>
                </div>
                <button type="button" className="btn btn-primary" onClick={() => setMinutesOpen(true)}>
                  <Plus size={17} /> 撰写会议纪要
                </button>
              </div>
            ) : (
              <div className="minutes-empty">
                <div className="minutes-empty-icon">
                  {meeting.state === 'ended' ? <ClipboardList size={24} /> : <LockKeyhole size={23} />}
                </div>
                <div>
                  <strong>
                    {meeting.state === 'cancelled'
                      ? '会议已取消，不产生会议纪要'
                      : meeting.state === 'ended'
                        ? '组织者尚未发布会议纪要'
                        : '会议结束后可查看会议纪要'}
                  </strong>
                  <p>
                    {meeting.state === 'ended'
                      ? '会议纪要发布后会显示在这里，届时可查看讨论结论与待办事项。'
                      : '会议纪要由会议组织者在会议结束后整理，受邀参会人员均可查看。'}
                  </p>
                </div>
              </div>
            )}
          </section>

          <section className="panel detail-section participants-section">
            <div className="detail-section-heading participants-heading">
              <span className="detail-section-icon detail-section-icon-blue">
                <UsersRound size={19} />
              </span>
              <div>
                <h3>
                  参会人员 <span className="count-chip">{meeting.invitee_count}</span>
                </h3>
                <p>查看每位成员的邀请确认情况{isManager ? '与签到记录' : ''}</p>
              </div>
              {permissions.can_manage_participants && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm participants-add-btn"
                  onClick={() => setPickerOpen(true)}
                  disabled={addBusy}
                >
                  {addBusy ? <Spinner size={15} /> : <Plus size={15} />} 添加参会人
                </button>
              )}
            </div>
            {participants.length === 0 ? (
              <div className="inline-empty">
                <span className="inline-empty-icon">
                  <UsersRound size={18} />
                </span>
                <div>
                  <strong>暂未邀请参会人</strong>
                  <small>{permissions.can_manage_participants ? '点击右上角「添加参会人」，邀请员工或部门参加。' : '组织者尚未邀请参会人员。'}</small>
                </div>
              </div>
            ) : (
              <div className="participants-table-wrap">
                <table className="participants-table">
                  <thead>
                    <tr>
                      <th>参会人</th>
                      <th>邀请状态</th>
                      <th>回复时间</th>
                      {isManager && <th>签到时间</th>}
                      {permissions.can_manage_participants && <th className="align-right">操作</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {participants.map((person) => {
                      const pim = inviteMeta(person.invitation_status);
                      return (
                        <tr key={person.user_id} className={person.user_id === user.id ? 'participant-row-me' : ''}>
                          <td>
                            <div className="participant-person">
                              <Avatar name={person.name} size="sm" />
                              <div>
                                <strong>
                                  {person.name}
                                  {person.user_id === user.id && <em className="me-tag">我</em>}
                                  {person.role === 'admin' && <em className="role-tag">管理员</em>}
                                  {!person.is_active && <em className="inactive-tag">已停用</em>}
                                </strong>
                                <small>
                                  {person.department_name || '—'} · {person.title || '—'}
                                </small>
                              </div>
                            </div>
                          </td>
                          <td>
                            <Badge tone={pim.tone} dot>
                              {pim.label}
                            </Badge>
                          </td>
                          <td>
                            <span className="table-time">{person.responded_at ? formatDateTime(person.responded_at) : '—'}</span>
                          </td>
                          {isManager && (
                            <td>
                              {person.check_in_at ? (
                                <span className="checkin-time-yes">
                                  <CheckCircle2 size={15} /> {formatDateTime(person.check_in_at)}
                                </span>
                              ) : (
                                <span className="table-time muted-text">未签到</span>
                              )}
                            </td>
                          )}
                          {permissions.can_manage_participants && (
                            <td className="align-right">
                              <button
                                type="button"
                                className="icon-button table-remove-btn"
                                onClick={() => setRemoveTarget(person)}
                                title={`移除 ${person.name}`}
                                aria-label={`移除 ${person.name}`}
                                disabled={addBusy || removeBusy}
                              >
                                <UserMinus size={17} />
                              </button>
                            </td>
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>

        <aside className="detail-aside">
          {isParticipant && (
            <section className="panel aside-card my-participation-card">
              <div className="aside-card-heading">
                <span className="aside-card-icon">
                  <UserCheck size={19} />
                </span>
                <div>
                  <h3>我的参会</h3>
                  <p>确认邀请，安排你的参会时间</p>
                </div>
              </div>
              <div className="my-invite-status">
                <span>当前邀请状态</span>
                <Badge tone={im.tone} dot>
                  {im.label}
                </Badge>
              </div>

              {myCheckedIn && (
                <div className="checkin-success-box">
                  <span>
                    <CheckCircle2 size={20} />
                  </span>
                  <div>
                    <strong>已完成签到</strong>
                    <small>签到时间 {formatDateTime(meeting.my_checked_in_at)}</small>
                  </div>
                </div>
              )}

              {permissions.can_respond && (
                <>
                  <div className="respond-actions">
                    <button
                      type="button"
                      className="btn btn-primary"
                      onClick={() => respond('accepted')}
                      disabled={Boolean(busyAction) || meeting.my_invitation_status === 'accepted'}
                    >
                      {busyAction === 'accepted' ? <Spinner size={16} /> : <Check size={17} />}
                      {meeting.my_invitation_status === 'accepted' ? '已接受邀请' : '接受邀请'}
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary"
                      onClick={() => respond('declined')}
                      disabled={Boolean(busyAction) || meeting.my_invitation_status === 'declined'}
                    >
                      {busyAction === 'declined' ? <Spinner size={16} /> : <X size={16} />}
                      {meeting.my_invitation_status === 'declined' ? '已拒绝邀请' : '婉拒邀请'}
                    </button>
                  </div>
                  {meeting.my_invitation_status === 'accepted' && (
                    <p className="respond-note">如行程有变，可在会议结束前修改回复；签到完成后不可再更改。</p>
                  )}
                </>
              )}

              {permissions.can_check_in && (
                <button
                  type="button"
                  className="btn btn-gold btn-block checkin-cta"
                  onClick={() => setCheckInOpen(true)}
                >
                  <KeyRound size={17} /> 输入签到码签到
                </button>
              )}
              {meeting.state === 'scheduled' && meeting.my_invitation_status === 'accepted' && !myCheckedIn && windowInfo.state === 'not_open' && (
                <p className="aside-hint">
                  <Clock3 size={15} /> 签到将于 {formatDateTime(windowInfo.opens_at)} 开放
                </p>
              )}
              {meeting.state === 'scheduled' && meeting.my_invitation_status === 'accepted' && !myCheckedIn && windowInfo.state === 'closed' && (
                <p className="aside-hint">
                  <Info size={15} /> 本场会议的签到通道已关闭
                </p>
              )}
              {meeting.state === 'cancelled' && (
                <p className="aside-hint">
                  <Info size={15} /> 会议已取消，无需再确认参会
                </p>
              )}
            </section>
          )}

          {isManager && (
            <section className="panel aside-card checkin-manage-card">
              <div className="aside-card-heading">
                <span className="aside-card-icon aside-card-icon-gold">
                  <QrCode size={19} />
                </span>
                <div>
                  <h3>签到管理</h3>
                  <p>{isOrganizer ? '组织者可见签到码与实时签到情况' : '管理员视角 · 可查看签到码与签到情况'}</p>
                </div>
              </div>
              {meeting.check_in_code ? (
                <>
                  <div className="checkin-code-box">
                    <div>
                      <small>会议签到码</small>
                      <code>{meeting.check_in_code.replace(/(.{4})/g, '$1 ').trim()}</code>
                      <span>告知已接受邀请的参会人即可签到</span>
                    </div>
                    <button type="button" className="btn btn-light btn-sm" onClick={copyCode}>
                      <Copy size={15} /> 复制
                    </button>
                  </div>
                  <div className="checkin-window-row">
                    <Badge tone={windowMeta.tone} dot>
                      {windowMeta.label}
                    </Badge>
                    <span>
                      {formatDateTime(windowInfo.opens_at)} — {formatDateTime(windowInfo.closes_at)}
                    </span>
                  </div>
                  <div className="checkin-stat-row">
                    <div>
                      <strong>{acceptedCount}</strong>
                      <span>已接受邀请</span>
                    </div>
                    <div>
                      <strong>{checkedInCount}</strong>
                      <span>已签到</span>
                    </div>
                    <div>
                      <strong>{attendanceRate}%</strong>
                      <span>到会率</span>
                    </div>
                  </div>
                  <div className="progress-track" aria-hidden="true">
                    <span style={{ width: `${attendanceRate}%` }} />
                  </div>
                  <p className="checkin-rule-note">
                    <ShieldCheck size={15} /> 仅已接受邀请的参会人可使用签到码签到；会议开始前 30 分钟开放，会议结束时关闭。
                  </p>
                </>
              ) : (
                <div className="inline-empty">
                  <span className="inline-empty-icon">
                    <Ban size={18} />
                  </span>
                  <div>
                    <strong>会议已取消，签到通道关闭</strong>
                    <small>已产生的历史签到记录仍然保留，可在参会人员列表中查看。</small>
                  </div>
                </div>
              )}
            </section>
          )}

          {!isManager && isParticipant && (
            <section className="panel aside-card checkin-guide-card">
              <div className="aside-card-heading">
                <span className="aside-card-icon">
                  <Clock3 size={19} />
                </span>
                <div>
                  <h3>签到说明</h3>
                  <p>请在签到开放时间内完成自主签到</p>
                </div>
              </div>
              <div className="checkin-guide-steps">
                <div>
                  <span>1</span>
                  <p>
                    <strong>接受会议邀请</strong>
                    <small>只有已接受邀请的参会人可以签到</small>
                  </p>
                </div>
                <div>
                  <span>2</span>
                  <p>
                    <strong>在开放时间内输入签到码</strong>
                    <small>
                      {formatDateTime(windowInfo.opens_at)} — {formatDateTime(windowInfo.closes_at)}
                    </small>
                  </p>
                </div>
                <div>
                  <span>3</span>
                  <p>
                    <strong>完成签到</strong>
                    <small>系统自动记录实际签到时间，每人仅可签到一次</small>
                  </p>
                </div>
              </div>
              <div className="checkin-guide-note">
                <Info size={15} /> 签到码请向会议组织者获取。
              </div>
            </section>
          )}

          {!isParticipant && !isOrganizer && isManager && (
            <section className="panel aside-card role-note-card">
              <div className="aside-card-heading">
                <span className="aside-card-icon">
                  <ShieldCheck size={19} />
                </span>
                <div>
                  <h3>管理员视角</h3>
                  <p>你可以管理企业内的全部会议</p>
                </div>
              </div>
              <p className="role-note-text">
                你未被邀请参加这场会议，因此无需确认邀请；仍可编辑、取消会议并管理参会人员。
              </p>
            </section>
          )}
        </aside>
      </div>

      <ConfirmDialog
        open={cancelOpen}
        title="确认取消这场会议？"
        description={`你即将取消《${meeting.title}》。`}
        confirmLabel="确认取消会议"
        danger
        loading={cancelBusy}
        onClose={() => !cancelBusy && setCancelOpen(false)}
        onConfirm={confirmCancel}
      >
        <ul className="confirm-list">
          <li>会议状态将更新为「已取消」，会议室预约立即释放；</li>
          <li>将向全部 {meeting.invitee_count} 位受邀人员发送取消通知；</li>
          <li>参会记录、历史信息与已产生的签到记录会完整保留。</li>
        </ul>
      </ConfirmDialog>

      <ConfirmDialog
        open={Boolean(removeTarget)}
        title={removeTarget ? `移除参会人「${removeTarget.name}」？` : ''}
        description={
          removeTarget
            ? `移除后，${removeTarget.name} 将不再收到本场会议的通知，其邀请记录与签到记录会一并删除。`
            : ''
        }
        confirmLabel="确认移除"
        danger
        loading={removeBusy}
        onClose={() => !removeBusy && setRemoveTarget(null)}
        onConfirm={confirmRemove}
      />

      <CheckInModal open={checkInOpen} onClose={() => setCheckInOpen(false)} meeting={meeting} onSuccess={refresh} />

      <ParticipantPicker
        open={pickerOpen}
        onClose={() => setPickerOpen(false)}
        onConfirm={handleAddParticipants}
        users={pickerUsers}
        departments={departments}
        selectedIds={[]}
        title="添加参会人员"
        subtitle="选择要追加邀请的员工，可指定员工或按部门批量添加。"
        confirmLabel="添加并发送邀请"
      />

      <MinutesModal
        open={minutesOpen}
        onClose={() => setMinutesOpen(false)}
        meeting={meeting}
        users={supportUsers}
        onSaved={(saved) => {
          setMeeting((previous) => ({ ...previous, minutes: saved, has_minutes: true }));
        }}
      />
    </div>
  );
}
