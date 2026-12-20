import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  CalendarClock,
  Check,
  Clock3,
  DoorOpen,
  Info,
  MapPin,
  Save,
  UserPlus,
  UsersRound,
  X,
} from 'lucide-react';
import { api, errorMessage } from '../api';
import { useAuth } from '../auth';
import { useToast } from '../components/Toast';
import ParticipantPicker from '../components/ParticipantPicker';
import {
  Avatar,
  EmptyState,
  ErrorBlock,
  Field,
  PageHeader,
  Spinner,
} from '../components/ui';
import {
  addMinutesToInput,
  apiTimeToInput,
  cx,
  defaultMeetingStart,
  durationMinutes,
  formatDuration,
  formatMonthDay,
  formatRange,
  formatTime,
  inputToApiTime,
} from '../utils';

const initialStart = defaultMeetingStart();
const initialEnd = addMinutesToInput(initialStart, 60);

export default function MeetingFormPage() {
  const { id } = useParams();
  const isEdit = Boolean(id);
  const navigate = useNavigate();
  const { user } = useAuth();
  const { toast } = useToast();

  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [accessError, setAccessError] = useState('');
  const [departments, setDepartments] = useState([]);
  const [users, setUsers] = useState([]);
  const [meeting, setMeeting] = useState(null);
  const [baseline, setBaseline] = useState(null);

  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [agenda, setAgenda] = useState('');
  const [startTime, setStartTime] = useState(initialStart);
  const [endTime, setEndTime] = useState(initialEnd);
  const [roomId, setRoomId] = useState(null);
  const [inviteeIds, setInviteeIds] = useState([]);
  const [pickerOpen, setPickerOpen] = useState(false);

  const [availability, setAvailability] = useState([]);
  const [availabilityLoading, setAvailabilityLoading] = useState(false);
  const [availabilityError, setAvailabilityError] = useState('');
  const [availabilityTick, setAvailabilityTick] = useState(0);
  const [roomCleared, setRoomCleared] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const roomIdRef = useRef(roomId);
  roomIdRef.current = roomId;

  const loadData = useCallback(async () => {
    setLoading(true);
    setLoadError('');
    setAccessError('');
    try {
      const [departmentRes, userRes, detailRes] = await Promise.all([
        api('/departments'),
        api('/users'),
        isEdit ? api(`/meetings/${id}`) : Promise.resolve(null),
      ]);
      setDepartments(departmentRes.items || []);
      let activeUsers = userRes.items || [];
      if (detailRes) {
        if (!detailRes.permissions?.can_edit) {
          setAccessError(
            detailRes.status === 'cancelled'
              ? '该会议已取消，不能继续编辑。'
              : '只有会议组织者或系统管理员可以编辑这场会议。',
          );
          setMeeting(detailRes);
          setLoading(false);
          return;
        }
        setMeeting(detailRes);
        setTitle(detailRes.title || '');
        setContent(detailRes.content || '');
        setAgenda(detailRes.agenda || '');
        const start = apiTimeToInput(detailRes.start_time);
        const end = apiTimeToInput(detailRes.end_time);
        setStartTime(start);
        setEndTime(end);
        setRoomId(detailRes.room_id);
        setBaseline({
          start_time: detailRes.start_time,
          end_time: detailRes.end_time,
          room_id: detailRes.room_id,
        });
        setInviteeIds((detailRes.participants || []).map((person) => person.user_id));
        const merged = new Map(activeUsers.map((person) => [person.id, person]));
        (detailRes.participants || []).forEach((person) => {
          const existing = merged.get(person.user_id);
          merged.set(person.user_id, {
            ...(existing || {}),
            id: person.user_id,
            name: person.name,
            username: person.username,
            employee_no: person.employee_no,
            role: person.role,
            title: person.title,
            department_id: person.department_id,
            department_name: person.department_name,
            is_active: Boolean(person.is_active),
          });
        });
        activeUsers = Array.from(merged.values());
      }
      setUsers(activeUsers);
    } catch (err) {
      setLoadError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [id, isEdit]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const timesValid = Boolean(startTime && endTime && startTime < endTime);
  const duration = timesValid ? durationMinutes(startTime, endTime) : 0;

  useEffect(() => {
    if (loading || accessError || !timesValid) {
      setAvailability([]);
      setAvailabilityLoading(false);
      return undefined;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setAvailabilityLoading(true);
      try {
        const result = await api('/rooms/availability', {
          params: {
            start_time: inputToApiTime(startTime),
            end_time: inputToApiTime(endTime),
            exclude_meeting_id: isEdit ? id : undefined,
          },
          signal: controller.signal,
        });
        setAvailability(result.items || []);
        setAvailabilityError('');
        const current = roomIdRef.current;
        if (current && !(result.items || []).some((room) => room.id === current && room.available)) {
          setRoomId(null);
          setRoomCleared(true);
        }
      } catch (err) {
        if (err?.name !== 'AbortError') setAvailabilityError(errorMessage(err));
      } finally {
        if (!controller.signal.aborted) setAvailabilityLoading(false);
      }
    }, 240);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loading, accessError, timesValid, startTime, endTime, isEdit, id, availabilityTick]);

  const selectedRoom = useMemo(
    () => availability.find((room) => room.id === roomId) || null,
    [availability, roomId],
  );
  const selectedUsers = useMemo(
    () =>
      inviteeIds
        .map((personId) => users.find((person) => person.id === personId))
        .filter(Boolean),
    [inviteeIds, users],
  );
  const scheduleChanged = Boolean(
    isEdit &&
      baseline &&
      (inputToApiTime(startTime) !== baseline.start_time ||
        inputToApiTime(endTime) !== baseline.end_time ||
        Number(roomId) !== baseline.room_id),
  );
  const overCapacity = Boolean(selectedRoom && selectedUsers.length > selectedRoom.capacity);

  function handleStartChange(value) {
    setStartTime(value);
    setSubmitError('');
    if (value && endTime && value >= endTime) {
      setEndTime(addMinutesToInput(value, 60));
    }
  }

  function removeInvitee(personId) {
    setInviteeIds((previous) => previous.filter((item) => item !== personId));
  }

  function validate() {
    const errors = {};
    if (!title.trim()) errors.title = '请输入会议主题';
    if (!startTime) errors.startTime = '请选择开始时间';
    if (!endTime) errors.endTime = '请选择结束时间';
    if (startTime && endTime && endTime <= startTime) errors.endTime = '结束时间必须晚于开始时间';
    if (!roomId) errors.room = '请选择一间可用的会议室';
    else if (selectedRoom && !selectedRoom.available) errors.room = '所选会议室在该时段不可用，请重新选择';
    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setSubmitError('');
    if (!validate()) return;
    setSubmitting(true);
    const payload = {
      title: title.trim(),
      content: content.trim(),
      agenda: agenda.trim(),
      start_time: inputToApiTime(startTime),
      end_time: inputToApiTime(endTime),
      room_id: Number(roomId),
      invitee_ids: inviteeIds,
    };
    try {
      const result = await api(isEdit ? `/meetings/${id}` : '/meetings', {
        method: isEdit ? 'PUT' : 'POST',
        body: payload,
      });
      toast(
        isEdit
          ? scheduleChanged
            ? '会议已更新，受邀人员需重新确认参会'
            : '会议信息已更新'
          : '会议创建成功，邀请通知已发送',
        'success',
      );
      window.dispatchEvent(new Event('notifications:refresh'));
      navigate(`/meetings/${result.id}`, { replace: true });
    } catch (err) {
      setSubmitError(errorMessage(err));
      if (err?.code === 'ROOM_CONFLICT') setAvailabilityTick((value) => value + 1);
    } finally {
      setSubmitting(false);
    }
  }

  if (loading) {
    return (
      <div className="page-stack">
        <div className="skeleton skeleton-heading" />
        <div className="form-layout">
          <div className="skeleton skeleton-form" />
          <div className="skeleton skeleton-aside" />
        </div>
      </div>
    );
  }
  if (loadError) return <ErrorBlock message={loadError} onRetry={loadData} />;
  if (accessError) {
    return (
      <div className="panel">
        <EmptyState
          icon={Info}
          title="无法编辑这场会议"
          description={accessError}
          action={
            <Link to={`/meetings/${id}`} className="btn btn-secondary btn-sm">
              <ArrowLeft size={16} /> 返回会议详情
            </Link>
          }
        />
      </div>
    );
  }

  return (
    <div className="page-stack meeting-form-page">
      <PageHeader
        eyebrow={isEdit ? 'EDIT MEETING' : 'NEW MEETING'}
        title={isEdit ? '编辑会议' : '发起会议'}
        subtitle={
          isEdit
            ? '更新会议信息、时间地点或参会名单，保存后将同步到所有参会人。'
            : '填写会议主题、时间地点并邀请参会人，系统会自动检查会议室冲突。'
        }
        actions={
          <Link to={isEdit ? `/meetings/${id}` : '/meetings'} className="btn btn-ghost">
            <ArrowLeft size={17} /> 返回
          </Link>
        }
      />

      <form className="meeting-form-grid" onSubmit={handleSubmit} noValidate>
        <div className="meeting-form-main">
          <section className="panel form-section">
            <div className="section-heading form-section-heading">
              <div className="form-step-title">
                <span className="step-number">01</span>
                <div>
                  <h3>会议信息</h3>
                  <p>填写主题、背景和议程，让参会人提前了解会议重点。</p>
                </div>
              </div>
            </div>
            <Field label="会议主题" htmlFor="meeting-title" required error={fieldErrors.title}>
              <input
                id="meeting-title"
                className="input input-lg"
                type="text"
                maxLength={120}
                placeholder="例如：产品研发周会 · 迭代评审"
                value={title}
                onChange={(event) => {
                  setTitle(event.target.value);
                  if (fieldErrors.title) setFieldErrors((old) => ({ ...old, title: '' }));
                }}
                autoFocus={!isEdit}
              />
            </Field>
            <div className="form-two-cols">
              <Field label="会议内容" htmlFor="meeting-content" hint="简要说明会议背景、目标与需要讨论的核心内容。">
                <textarea
                  id="meeting-content"
                  className="textarea"
                  rows={4}
                  maxLength={10000}
                  placeholder="这场会议要解决什么问题？"
                  value={content}
                  onChange={(event) => setContent(event.target.value)}
                />
              </Field>
              <Field label="会议议程" htmlFor="meeting-agenda" hint="建议按顺序分行填写，让参会人提前了解会议节奏。">
                <textarea
                  id="meeting-agenda"
                  className="textarea"
                  rows={4}
                  maxLength={10000}
                  placeholder={'1. 上周进展回顾\n2. 核心议题讨论\n3. 下一步行动确认'}
                  value={agenda}
                  onChange={(event) => setAgenda(event.target.value)}
                />
              </Field>
            </div>
          </section>

          <section className="panel form-section">
            <div className="form-step-title">
              <span className="step-number">02</span>
              <div>
                <h3>时间与地点</h3>
                <p>选择起止时间，系统会实时显示可预约的会议室。</p>
              </div>
            </div>

            <div className="form-two-cols time-fields">
              <Field label="开始时间" htmlFor="meeting-start" required error={fieldErrors.startTime}>
                <div className="input-with-icon">
                  <Clock3 size={17} />
                  <input
                    id="meeting-start"
                    type="datetime-local"
                    value={startTime}
                    onChange={(event) => handleStartChange(event.target.value)}
                  />
                </div>
              </Field>
              <Field label="结束时间" htmlFor="meeting-end" required error={fieldErrors.endTime}>
                <div className="input-with-icon">
                  <Clock3 size={17} />
                  <input
                    id="meeting-end"
                    type="datetime-local"
                    value={endTime}
                    min={startTime || undefined}
                    onChange={(event) => {
                      setEndTime(event.target.value);
                      setSubmitError('');
                    }}
                  />
                </div>
              </Field>
            </div>

            <div className="duration-strip">
              <span className={cx('duration-chip', !timesValid && 'duration-chip-invalid')}>
                <CalendarClock size={15} />
                {timesValid ? `会议时长 · ${formatDuration(duration)}` : '结束时间必须晚于开始时间'}
              </span>
              {timesValid && startTime && (
                <span className="duration-time-preview">
                  {formatMonthDay(inputToApiTime(startTime), { weekday: true })} · {formatTime(inputToApiTime(startTime))} 开始
                </span>
              )}
            </div>

            <div className="room-pick-heading">
              <div>
                <label>选择会议室 <span className="field-required">*</span></label>
                <p>仅显示在所选时间段可预约的会议室</p>
              </div>
              {availabilityLoading && (
                <span className="room-checking">
                  <Spinner size={15} /> 正在检查占用情况…
                </span>
              )}
            </div>
            {roomCleared && (
              <div className="form-inline-alert">
                <Info size={16} /> 时间调整后，原先选择的会议室已不可用，请重新选择。
              </div>
            )}
            {availabilityError ? (
              <div className="form-alert form-alert-row">
                <span>{availabilityError}</span>
                <button type="button" className="link-button" onClick={() => setAvailabilityTick((value) => value + 1)}>
                  重新检测
                </button>
              </div>
            ) : !timesValid ? (
              <div className="room-placeholder">请先选择有效的开始和结束时间</div>
            ) : availabilityLoading && availability.length === 0 ? (
              <div className="room-grid">
                {[0, 1, 2].map((item) => (
                  <div className="skeleton skeleton-room" key={item} />
                ))}
              </div>
            ) : availability.length === 0 ? (
              <div className="room-placeholder">当前没有可用会议室，请联系管理员维护会议室信息。</div>
            ) : (
              <div className="room-grid" role="radiogroup" aria-label="选择会议室">
                {availability.map((room) => {
                  const active = roomId === room.id;
                  const disabled = !room.available;
                  return (
                    <button
                      type="button"
                      role="radio"
                      aria-checked={active}
                      key={room.id}
                      className={cx(
                        'room-choice',
                        active && 'room-choice-active',
                        disabled && 'room-choice-disabled',
                      )}
                      disabled={disabled}
                      onClick={() => {
                        setRoomId(room.id);
                        setRoomCleared(false);
                        setFieldErrors((old) => ({ ...old, room: '' }));
                        setSubmitError('');
                      }}
                    >
                      <div className="room-choice-top">
                        <span className="room-choice-icon">
                          <DoorOpen size={19} />
                        </span>
                        <span className="room-choice-radio">{active && <Check size={13} strokeWidth={3} />}</span>
                      </div>
                      <strong>{room.name}</strong>
                      <span className="room-choice-location">
                        <MapPin size={14} /> {room.location}
                      </span>
                      <span className="room-choice-meta">
                        <UsersRound size={14} /> 可容纳 {room.capacity} 人
                        {!room.is_active && <em>已停用</em>}
                      </span>
                      {disabled ? (
                        <span className="room-conflict">
                          已被占用 · {room.conflict ? `${formatTime(room.conflict.start_time)}–${formatTime(room.conflict.end_time)}` : ''}
                        </span>
                      ) : (
                        <span className="room-free">该时段可预约</span>
                      )}
                    </button>
                  );
                })}
              </div>
            )}
            {fieldErrors.room && <div className="field-error room-field-error">{fieldErrors.room}</div>}
          </section>

          <section className="panel form-section">
            <div className="form-step-title">
              <span className="step-number">03</span>
              <div>
                <h3>邀请参会人</h3>
                <p>按员工或部门邀请。发布后，参会人会收到站内通知。</p>
              </div>
            </div>
            <div className="invite-pick-row">
              <div>
                <strong>已选参会人</strong>
                <span>
                  {inviteeIds.length > 0 ? `${inviteeIds.length} 人` : '暂未选择'}
                  {overCapacity && (
                    <em className="capacity-warning">
                      <AlertTriangle size={14} /> 人数超过会议室容量（{selectedRoom?.capacity} 人）
                    </em>
                  )}
                </span>
              </div>
              <button type="button" className="btn btn-secondary" onClick={() => setPickerOpen(true)}>
                <UserPlus size={17} /> {inviteeIds.length > 0 ? '调整参会人员' : '选择参会人员'}
              </button>
            </div>
            {selectedUsers.length === 0 ? (
              <div className="invite-empty">
                <div className="invite-empty-icon">
                  <UsersRound size={21} />
                </div>
                <div>
                  <strong>还没有邀请参会人</strong>
                  <small>可以先创建会议，稍后在会议详情页继续添加参会人。</small>
                </div>
              </div>
            ) : (
              <div className="selected-user-grid">
                {selectedUsers.map((person) => (
                  <div className={cx('selected-user', person.is_active === false && 'selected-user-inactive')} key={person.id}>
                    <Avatar name={person.name} size="sm" />
                    <span>
                      <strong>{person.name}</strong>
                      <small>{person.department_name || '—'}{person.is_active === false ? ' · 已停用' : ''}</small>
                    </span>
                    <button type="button" onClick={() => removeInvitee(person.id)} aria-label={`移除 ${person.name}`}>
                      <X size={15} />
                    </button>
                  </div>
                ))}
              </div>
            )}
            <div className="invite-note">
              <Info size={15} />
              {isEdit
                ? '移除的参会人将不再收到本场会议的通知；修改时间或会议室时，全部受邀人的确认状态会重置为待确认。'
                : '创建后，参会人可在「我的邀请」中接受或拒绝，只有已接受的员工才能使用签到码签到。'}
            </div>
          </section>
        </div>

        <aside className="meeting-form-aside">
          <section className="panel form-summary sticky-summary">
            <span className="eyebrow">SUMMARY</span>
            <h3>发布前确认</h3>
            <div className="summary-preview">
              <div className="summary-title">{title.trim() || '未填写会议主题'}</div>
              <div className="summary-line">
                <Clock3 size={16} />
                <span>{timesValid ? formatRange(inputToApiTime(startTime), inputToApiTime(endTime)) : '请完善会议时间'}</span>
              </div>
              <div className="summary-line">
                <DoorOpen size={16} />
                <span>
                  {selectedRoom
                    ? `${selectedRoom.name} · ${selectedRoom.location}`
                    : roomId
                      ? '正在确认会议室…'
                      : '尚未选择会议室'}
                </span>
              </div>
              <div className="summary-line">
                <UsersRound size={16} />
                <span>{inviteeIds.length > 0 ? `已邀请 ${inviteeIds.length} 人` : '暂未邀请参会人'}</span>
              </div>
              <div className="summary-line">
                <Clock3 size={16} />
                <span>{timesValid ? `时长 ${formatDuration(duration)}` : '时长待确定'}</span>
              </div>
            </div>

            {isEdit && scheduleChanged && (
              <div className="form-warning">
                <AlertTriangle size={17} />
                <div>
                  <strong>参会人需要重新确认</strong>
                  <p>修改时间或会议室后，全部受邀人的邀请状态会重置为待确认，已有签到记录将被清空，并发送重新确认通知。</p>
                </div>
              </div>
            )}
            {overCapacity && (
              <div className="form-inline-alert">
                <Info size={16} /> 参会人数超过所选会议室的容纳人数，请确认场地安排。
              </div>
            )}
            {submitError && (
              <div className="form-alert" role="alert">
                {submitError}
              </div>
            )}
            <div className="summary-actions">
              <button type="submit" className="btn btn-primary btn-block" disabled={submitting}>
                {submitting ? <Spinner size={17} /> : isEdit ? <Save size={17} /> : <Check size={17} />}
                {submitting ? '正在保存…' : isEdit ? '保存会议修改' : '发布会议并发送邀请'}
              </button>
              <Link to={isEdit ? `/meetings/${id}` : '/meetings'} className="btn btn-secondary btn-block">
                取消
              </Link>
            </div>
            <p className="summary-footnote">
              <Info size={14} />
              {isEdit
                ? '保存后，参会人可在会议详情中看到最新安排。'
                : '系统将自动生成唯一签到码，并在会议开始前 30 分钟开放签到。'}
            </p>
          </section>
        </aside>
      </form>

      <ParticipantPicker
        open={pickerOpen}
        onClose={() => setPickerOpen(false)}
        onConfirm={(ids) => {
          setInviteeIds(ids);
          setPickerOpen(false);
        }}
        users={users}
        departments={departments}
        selectedIds={inviteeIds}
        title="选择参会人员"
        subtitle="可以从员工列表逐个选择，也可以在左侧选择部门后一键全选。"
      />
    </div>
  );
}
