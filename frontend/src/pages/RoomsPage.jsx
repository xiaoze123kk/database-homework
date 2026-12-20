import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  CalendarDays,
  Clock3,
  DoorOpen,
  Info,
  MapPin,
  Pencil,
  Plus,
  Power,
  PowerOff,
  RefreshCw,
  UsersRound,
} from 'lucide-react';
import { api, errorMessage } from '../api';
import { useAuth } from '../auth';
import { useToast } from '../components/Toast';
import {
  Avatar,
  Badge,
  ConfirmDialog,
  EmptyState,
  ErrorBlock,
  Field,
  Modal,
  PageHeader,
  SearchInput,
  Spinner,
} from '../components/ui';
import {
  formatDateTime,
  formatMonthDay,
  formatRange,
  formatTime,
  relativeTime,
  stateMeta,
  toShanghaiInput,
} from '../utils';

const EMPTY_ROOM = { name: '', location: '', capacity: '', description: '', is_active: true };

function dateInputAfter(days) {
  return toShanghaiInput(new Date(Date.now() + days * 86400000)).slice(0, 10);
}

function RoomFormModal({ open, onClose, room, onSaved }) {
  const { toast } = useToast();
  const [form, setForm] = useState(EMPTY_ROOM);
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const isEdit = Boolean(room);

  useEffect(() => {
    if (!open) return;
    setForm(
      room
        ? {
            name: room.name,
            location: room.location,
            capacity: String(room.capacity),
            description: room.description || '',
            is_active: room.is_active,
          }
        : EMPTY_ROOM,
    );
    setError('');
    setFieldErrors({});
    setSubmitting(false);
  }, [open, room]);

  function update(field, value) {
    setForm((previous) => ({ ...previous, [field]: value }));
    if (fieldErrors[field]) setFieldErrors((previous) => ({ ...previous, [field]: '' }));
  }

  async function handleSubmit(event) {
    event.preventDefault();
    const errors = {};
    if (!form.name.trim()) errors.name = '请输入会议室名称';
    if (!form.location.trim()) errors.location = '请输入会议室位置';
    const capacity = Number(form.capacity);
    if (!form.capacity || !Number.isInteger(capacity) || capacity < 1 || capacity > 10000) {
      errors.capacity = '请输入 1–10000 之间的整数';
    }
    setFieldErrors(errors);
    if (Object.keys(errors).length) return;
    setSubmitting(true);
    setError('');
    try {
      const saved = await api(isEdit ? `/rooms/${room.id}` : '/rooms', {
        method: isEdit ? 'PUT' : 'POST',
        body: {
          name: form.name.trim(),
          location: form.location.trim(),
          capacity,
          description: form.description.trim(),
          is_active: form.is_active,
        },
      });
      toast(isEdit ? '会议室信息已更新' : '会议室已添加', 'success');
      onSaved?.(saved);
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={isEdit ? '编辑会议室' : '添加会议室'}
      subtitle={isEdit ? '更新会议室的位置、容纳人数与使用状态。' : '录入企业内可供预约的会议场地。'}
      closeDisabled={submitting}
      footer={
        <>
          <button type="button" className="btn btn-secondary" onClick={onClose} disabled={submitting}>
            取消
          </button>
          <button type="submit" form="room-form" className="btn btn-primary" disabled={submitting}>
            {submitting ? <Spinner size={16} /> : null}
            {submitting ? '正在保存…' : isEdit ? '保存修改' : '添加会议室'}
          </button>
        </>
      }
    >
      <form id="room-form" className="room-form" onSubmit={handleSubmit} noValidate>
        {error && (
          <div className="form-alert" role="alert">
            {error}
          </div>
        )}
        <Field label="会议室名称" htmlFor="room-name" required error={fieldErrors.name}>
          <input
            id="room-name"
            className="input"
            type="text"
            maxLength={60}
            placeholder="例如：星海会议室"
            value={form.name}
            onChange={(event) => update('name', event.target.value)}
            autoFocus
          />
        </Field>
        <div className="form-two-cols">
          <Field label="会议室位置" htmlFor="room-location" required error={fieldErrors.location}>
            <input
              id="room-location"
              className="input"
              type="text"
              maxLength={120}
              placeholder="例如：A 座 5 层 · 501"
              value={form.location}
              onChange={(event) => update('location', event.target.value)}
            />
          </Field>
          <Field label="容纳人数" htmlFor="room-capacity" required error={fieldErrors.capacity}>
            <div className="input-suffix-wrap">
              <input
                id="room-capacity"
                className="input"
                type="number"
                min="1"
                max="10000"
                step="1"
                placeholder="例如：12"
                value={form.capacity}
                onChange={(event) => update('capacity', event.target.value)}
              />
              <span>人</span>
            </div>
          </Field>
        </div>
        <Field label="会议室描述" htmlFor="room-description" hint="可以填写场地设施、适用场景等信息，方便组织者选择。">
          <textarea
            id="room-description"
            className="textarea"
            rows={3}
            maxLength={500}
            placeholder="例如：配备 75 英寸智能会议屏与视频会议终端，适合产品评审与研发例会。"
            value={form.description}
            onChange={(event) => update('description', event.target.value)}
          />
        </Field>
        <label className="switch-row" htmlFor="room-active">
          <span className={`switch ${form.is_active ? 'switch-on' : ''}`}>
            <input
              id="room-active"
              type="checkbox"
              checked={form.is_active}
              onChange={(event) => update('is_active', event.target.checked)}
            />
            <span className="switch-thumb" />
          </span>
          <span>
            <strong>允许预约此会议室</strong>
            <small>停用后，新会议将不能再选择该会议室，已有会议安排不受影响。</small>
          </span>
        </label>
      </form>
    </Modal>
  );
}

function RoomScheduleModal({ open, onClose, room, onRoomUpdated }) {
  const [fromDate, setFromDate] = useState(dateInputAfter(0));
  const [toDate, setToDate] = useState(dateInputAfter(7));
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (!open || !room) return;
    setFromDate(dateInputAfter(0));
    setToDate(dateInputAfter(7));
    setData(null);
    setError('');
    setTick((value) => value + 1);
  }, [open, room?.id]);

  useEffect(() => {
    if (!open || !room) return undefined;
    let active = true;
    const timer = window.setTimeout(async () => {
      if (fromDate && toDate && fromDate > toDate) {
        setError('结束日期不能早于开始日期');
        return;
      }
      setLoading(true);
      try {
        const result = await api(`/rooms/${room.id}/schedule`, {
          params: { from: fromDate, to: toDate },
        });
        if (active) {
          setData(result);
          setError('');
        }
      } catch (err) {
        if (active) setError(errorMessage(err));
      } finally {
        if (active) setLoading(false);
      }
    }, 200);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [open, room?.id, fromDate, toDate, tick]);

  if (!room) return null;
  const items = data?.items || [];
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`${room.name} · 预约日程`}
      subtitle={`${room.location} · 可容纳 ${room.capacity} 人`}
      size="lg"
      footer={
        <div className="schedule-footer">
          <span>
            <Info size={15} /> 已取消的会议不占用会议室，不会出现在日程中
          </span>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setTick((value) => value + 1)}>
            <RefreshCw size={15} /> 刷新日程
          </button>
        </div>
      }
    >
      <div className="schedule-filter-row">
        <Field label="开始日期" htmlFor="schedule-from">
          <input
            id="schedule-from"
            className="input"
            type="date"
            value={fromDate}
            onChange={(event) => setFromDate(event.target.value)}
          />
        </Field>
        <span className="schedule-date-sep">至</span>
        <Field label="结束日期" htmlFor="schedule-to">
          <input
            id="schedule-to"
            className="input"
            type="date"
            value={toDate}
            min={fromDate || undefined}
            onChange={(event) => setToDate(event.target.value)}
          />
        </Field>
      </div>
      <div className="schedule-body">
        {loading && !data ? (
          <div className="loading-block">
            <Spinner size={20} /> 正在查询会议室日程…
          </div>
        ) : error ? (
          <ErrorBlock message={error} onRetry={() => setTick((value) => value + 1)} />
        ) : items.length === 0 ? (
          <EmptyState
            icon={CalendarDays}
            title="这段时间还没有预约"
            description="当前查询范围内没有有效会议占用这间会议室。"
          />
        ) : (
          <ul className="schedule-list">
            {items.map((item) => {
              const meta = stateMeta(item.state);
              return (
                <li className="schedule-item" key={item.id}>
                  <div className="schedule-item-date">
                    <small>{formatMonthDay(item.start_time).split('月')[0]}月</small>
                    <strong>{formatMonthDay(item.start_time).split('月')[1].replace('日', '')}</strong>
                    <span>{formatMonthDay(item.start_time, { weekday: true }).split(' · ')[1]}</span>
                  </div>
                  <div className="schedule-item-content">
                    <div>
                      <strong>{item.title}</strong>
                      <Badge tone={meta.tone}>{meta.label}</Badge>
                    </div>
                    <span>
                      <Clock3 size={14} /> {formatTime(item.start_time)} – {formatTime(item.end_time)}
                      <em>·</em> 组织者 {item.organizer_name}
                    </span>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </Modal>
  );
}

export default function RoomsPage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const isAdmin = user?.role === 'admin';
  const [rooms, setRooms] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [keyword, setKeyword] = useState('');
  const [formOpen, setFormOpen] = useState(false);
  const [editingRoom, setEditingRoom] = useState(null);
  const [scheduleRoom, setScheduleRoom] = useState(null);
  const [toggleRoom, setToggleRoom] = useState(null);
  const [toggleBusy, setToggleBusy] = useState(false);

  const loadRooms = useCallback(async () => {
    try {
      const result = await api('/rooms', { params: isAdmin ? { include_inactive: 1 } : {} });
      setRooms(result.items || []);
      setError('');
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [isAdmin]);

  useEffect(() => {
    setLoading(true);
    loadRooms();
  }, [loadRooms]);

  const filtered = useMemo(() => {
    const term = keyword.trim().toLowerCase();
    if (!term) return rooms;
    return rooms.filter((room) =>
      [room.name, room.location, room.description].some((text) => String(text || '').toLowerCase().includes(term)),
    );
  }, [rooms, keyword]);

  const summary = useMemo(() => {
    const active = rooms.filter((room) => room.is_active);
    return {
      total: rooms.length,
      active: active.length,
      capacity: active.reduce((sum, room) => sum + room.capacity, 0),
      upcoming: rooms.reduce((sum, room) => sum + (room.upcoming_count || 0), 0),
    };
  }, [rooms]);

  function openCreate() {
    setEditingRoom(null);
    setFormOpen(true);
  }

  function openEdit(room) {
    setEditingRoom(room);
    setFormOpen(true);
  }

  async function confirmToggle() {
    if (!toggleRoom) return;
    setToggleBusy(true);
    try {
      await api(`/rooms/${toggleRoom.id}`, {
        method: 'PUT',
        body: { is_active: !toggleRoom.is_active },
      });
      toast(toggleRoom.is_active ? '会议室已停用，新的会议将无法预约' : '会议室已重新启用', 'success');
      setToggleRoom(null);
      await loadRooms();
    } catch (err) {
      toast(errorMessage(err), 'error');
    } finally {
      setToggleBusy(false);
    }
  }

  if (error && rooms.length === 0) {
    return (
      <div className="page-stack">
        <PageHeader eyebrow="ROOMS" title="会议室" subtitle="查看企业会议场地与预约安排。" />
        <div className="panel">
          <ErrorBlock message={error} onRetry={() => { setLoading(true); setError(''); loadRooms(); }} />
        </div>
      </div>
    );
  }

  return (
    <div className="page-stack rooms-page">
      <PageHeader
        eyebrow="ROOMS"
        title="会议室"
        subtitle={isAdmin ? '管理企业会议场地，维护位置、容纳人数与启用状态。' : '查看企业会议室的位置、容纳人数与近期预约安排。'}
        actions={
          isAdmin ? (
            <button type="button" className="btn btn-primary" onClick={openCreate}>
              <Plus size={18} /> 添加会议室
            </button>
          ) : null
        }
      />

      <div className="rooms-overview">
        <div className="rooms-overview-stats">
          <div>
            <span>{isAdmin ? '启用会议室' : '可用会议室'}</span>
            <strong>{summary.active}<small> 间</small></strong>
            {isAdmin && <em>共 {summary.total} 间</em>}
          </div>
          <div>
            <span>可用座席</span>
            <strong>{summary.capacity}<small> 个</small></strong>
          </div>
          <div>
            <span>近期有效预约</span>
            <strong>{summary.upcoming}<small> 场</small></strong>
          </div>
        </div>
        <p className="rooms-overview-note">
          <Info size={15} /> 同一会议室的有效会议时间不会重叠，首尾相接不算冲突；已取消的会议会立即释放场地。
        </p>
      </div>

      <div className="rooms-toolbar">
        <SearchInput
          value={keyword}
          onChange={setKeyword}
          placeholder="搜索会议室名称、位置或设施"
          className="rooms-search"
        />
        <span className="rooms-count">
          {keyword.trim() ? `找到 ${filtered.length} 间会议室` : `共 ${rooms.length} 间会议室`}
          {isAdmin && <em> · 包含已停用场地</em>}
        </span>
      </div>

      {loading ? (
        <div className="room-cards-grid">
          {[0, 1, 2, 3].map((item) => (
            <div className="skeleton skeleton-room-card" key={item} />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <div className="panel">
          <EmptyState
            icon={DoorOpen}
            title={keyword.trim() ? '没有找到匹配的会议室' : '还没有会议室'}
            description={keyword.trim() ? '换一个关键词试试，或清空搜索条件。' : isAdmin ? '添加一间会议室，供员工发起会议时预约。' : '管理员尚未配置会议室。'}
            action={
              keyword.trim() ? (
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setKeyword('')}>
                  清空搜索
                </button>
              ) : isAdmin ? (
                <button type="button" className="btn btn-primary btn-sm" onClick={openCreate}>
                  <Plus size={16} /> 添加会议室
                </button>
              ) : null
            }
          />
        </div>
      ) : (
        <div className="room-cards-grid">
          {filtered.map((room, index) => (
            <article className={`panel room-card ${!room.is_active ? 'room-card-inactive' : ''}`} key={room.id}>
              <div className={`room-card-band room-band-${(index % 4) + 1}`}>
                <span className="room-card-glyph">
                  <DoorOpen size={22} strokeWidth={1.8} />
                </span>
                <span className="room-card-number">ROOM {String(room.id).padStart(2, '0')}</span>
                {room.is_active ? (
                  room.ongoing_count > 0 ? (
                    <Badge tone="amber" dot>
                      使用中
                    </Badge>
                  ) : (
                    <Badge tone="green" dot>
                      可预约
                    </Badge>
                  )
                ) : (
                  <Badge tone="red" dot>
                    已停用
                  </Badge>
                )}
              </div>
              <div className="room-card-body">
                <h3>{room.name}</h3>
                <div className="room-card-location">
                  <MapPin size={15} /> {room.location}
                </div>
                <p className="room-card-desc">{room.description || '暂无场地描述。'}</p>
                <div className="room-card-meta">
                  <span>
                    <UsersRound size={15} /> 可容纳 <strong>{room.capacity}</strong> 人
                  </span>
                  <span>
                    <CalendarDays size={15} /> 近期 <strong>{room.upcoming_count || 0}</strong> 场预约
                  </span>
                </div>
              </div>
              <div className="room-card-footer">
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setScheduleRoom(room)}>
                  <CalendarDays size={15} /> 查看日程
                </button>
                {isAdmin && (
                  <div className="room-card-admin-actions">
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      onClick={() => openEdit(room)}
                      aria-label={`编辑 ${room.name}`}
                    >
                      <Pencil size={15} /> 编辑
                    </button>
                    <button
                      type="button"
                      className={`btn btn-sm ${room.is_active ? 'btn-ghost-danger' : 'btn-ghost'}`}
                      onClick={() => setToggleRoom(room)}
                    >
                      {room.is_active ? <PowerOff size={15} /> : <Power size={15} />}
                      {room.is_active ? '停用' : '启用'}
                    </button>
                  </div>
                )}
              </div>
            </article>
          ))}
        </div>
      )}

      {isAdmin && (
        <RoomFormModal
          open={formOpen}
          onClose={() => setFormOpen(false)}
          room={editingRoom}
          onSaved={loadRooms}
        />
      )}

      <RoomScheduleModal
        open={Boolean(scheduleRoom)}
        onClose={() => setScheduleRoom(null)}
        room={scheduleRoom}
      />

      <ConfirmDialog
        open={Boolean(toggleRoom)}
        title={toggleRoom?.is_active ? `停用「${toggleRoom?.name}」？` : `重新启用「${toggleRoom?.name}」？`}
        description={
          toggleRoom?.is_active
            ? '停用后，新的会议将无法再预约这间会议室；已有的会议安排不受影响，仍会正常保留。'
            : '启用后，员工在发起或编辑会议时即可重新选择这间会议室。'
        }
        confirmLabel={toggleRoom?.is_active ? '确认停用' : '确认启用'}
        danger={Boolean(toggleRoom?.is_active)}
        loading={toggleBusy}
        onClose={() => !toggleBusy && setToggleRoom(null)}
        onConfirm={confirmToggle}
      />
    </div>
  );
}
