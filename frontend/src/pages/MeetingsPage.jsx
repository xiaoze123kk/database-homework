import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  CalendarDays,
  CalendarPlus,
  Check,
  ChevronRight,
  ClipboardList,
  Clock3,
  MapPin,
  RotateCcw,
  UserRound,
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
  PageHeader,
  Pagination,
  SearchInput,
  Spinner,
} from '../components/ui';
import {
  formatMonthDay,
  formatRange,
  formatTime,
  inviteMeta,
  stateMeta,
} from '../utils';

const SCOPES = [
  { key: 'all', label: '全部会议' },
  { key: 'organized', label: '我组织的' },
  { key: 'participated', label: '我参与的' },
  { key: 'history', label: '历史会议' },
];

const STATE_OPTIONS = [
  { value: '', label: '全部状态' },
  { value: 'upcoming', label: '未开始' },
  { value: 'ongoing', label: '进行中' },
  { value: 'ended', label: '已结束' },
  { value: 'cancelled', label: '已取消' },
];

export default function MeetingsPage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const rawScope = searchParams.get('scope') || 'all';
  const scope = SCOPES.some((item) => item.key === rawScope) ? rawScope : 'all';
  const stateFilter = searchParams.get('state') || '';
  const page = Math.max(1, Number(searchParams.get('page')) || 1);
  const [keyword, setKeyword] = useState('');
  const [debounced, setDebounced] = useState('');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [refreshTick, setRefreshTick] = useState(0);
  const [busyId, setBusyId] = useState('');

  const updateParams = useCallback(
    (patch) => {
      setSearchParams(
        (previous) => {
          const next = new URLSearchParams(previous);
          Object.entries(patch).forEach(([key, value]) => {
            const isDefault = value === '' || value === null || value === undefined || (key === 'page' && Number(value) === 1) || (key === 'scope' && value === 'all');
            if (isDefault) next.delete(key);
            else next.set(key, String(value));
          });
          return next;
        },
        { replace: true },
      );
    },
    [setSearchParams],
  );

  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(keyword.trim()), 320);
    return () => window.clearTimeout(timer);
  }, [keyword]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    (async () => {
      try {
        const result = await api('/meetings', {
          params: {
            scope,
            state: stateFilter,
            keyword: debounced,
            page,
            page_size: 8,
          },
          signal: controller.signal,
        });
        setData(result);
        setError('');
      } catch (err) {
        if (err?.name !== 'AbortError') {
          setError(errorMessage(err));
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    })();
    return () => controller.abort();
  }, [scope, stateFilter, debounced, page, refreshTick]);

  function handleTab(nextScope) {
    setBusyId('');
    updateParams({ scope: nextScope, page: 1, ...(nextScope === 'history' ? { state: '' } : {}) });
  }

  function clearFilters() {
    setKeyword('');
    setDebounced('');
    updateParams({ state: '', page: 1 });
  }

  async function respond(meetingId, answer) {
    setBusyId(`${meetingId}-${answer}`);
    try {
      await api(`/meetings/${meetingId}/respond`, { method: 'POST', body: { status: answer } });
      toast(answer === 'accepted' ? '已接受会议邀请' : '已婉拒本次会议邀请', 'success');
      window.dispatchEvent(new Event('notifications:refresh'));
      setRefreshTick((value) => value + 1);
    } catch (err) {
      toast(errorMessage(err), 'error');
    } finally {
      setBusyId('');
    }
  }

  const hasFilters = Boolean(debounced || stateFilter);
  const items = data?.items || [];
  const pageSubtitle =
    scope === 'organized'
      ? '查看由我发起和组织的会议，掌握每一场会议的确认与签到进展。'
      : scope === 'participated'
        ? '查看我受邀参加的会议，并及时回复待确认的邀请。'
        : scope === 'history'
          ? '已结束与已取消的会议都会完整保留，方便回顾与追溯。'
          : user?.role === 'admin'
            ? '查看企业全部会议安排，支持按关键词与会议状态快速筛选。'
            : '查看我组织的以及受邀参加的全部会议。';

  return (
    <div className="page-stack meetings-page">
      <PageHeader
        eyebrow="MEETINGS"
        title="会议管理"
        subtitle={pageSubtitle}
        actions={
          <Link to="/meetings/new" className="btn btn-primary">
            <CalendarPlus size={18} /> 发起会议
          </Link>
        }
      />

      <div className="meetings-toolbar panel">
        <div className="tab-bar" role="tablist" aria-label="会议视图">
          {SCOPES.map((item) => (
            <button
              key={item.key}
              type="button"
              role="tab"
              aria-selected={scope === item.key}
              className={`tab-button ${scope === item.key ? 'tab-button-active' : ''}`}
              onClick={() => handleTab(item.key)}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="meetings-filters">
          <SearchInput
            value={keyword}
            onChange={(value) => {
              setKeyword(value);
              if (page !== 1) updateParams({ page: 1 });
            }}
            placeholder="搜索会议主题、会议室或组织者"
          />
          <div className="select-wrap">
            <select
              aria-label="按会议状态筛选"
              value={stateFilter}
              onChange={(event) => updateParams({ state: event.target.value, page: 1 })}
            >
              {STATE_OPTIONS.map((option) => (
                <option value={option.value} key={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
          {hasFilters && (
            <button type="button" className="btn btn-ghost btn-sm filter-reset" onClick={clearFilters}>
              <RotateCcw size={15} /> 重置
            </button>
          )}
        </div>
      </div>

      <div className="list-summary-row">
        <span>
          {data ? (
            <>
              共找到 <strong>{data.total}</strong> 场会议
              {hasFilters && debounced && (
                <span className="filter-keyword">
                  ，关键词「{debounced}」
                </span>
              )}
            </>
          ) : (
            '正在获取会议…'
          )}
        </span>
        {loading && <Spinner size={16} />}
      </div>

      {error && !data ? (
        <ErrorBlock message={error} onRetry={() => setRefreshTick((value) => value + 1)} />
      ) : !data && loading ? (
        <div className="panel">
          <LoadingBlock label="正在加载会议列表…" />
        </div>
      ) : items.length === 0 ? (
        <div className="panel">
          <EmptyState
            icon={CalendarDays}
            title={hasFilters ? '没有找到符合条件的会议' : '这里还没有会议'}
            description={
              hasFilters
                ? '试试更换关键词或会议状态，或者重置筛选条件。'
                : '发起一场会议，邀请团队成员，让协作从清晰的安排开始。'
            }
            action={
              hasFilters ? (
                <button type="button" className="btn btn-secondary btn-sm" onClick={clearFilters}>
                  <RotateCcw size={15} /> 清除筛选
                </button>
              ) : (
                <Link to="/meetings/new" className="btn btn-primary btn-sm">
                  <CalendarPlus size={16} /> 发起会议
                </Link>
              )
            }
          />
        </div>
      ) : (
        <>
          <div className={`meeting-list ${loading ? 'is-refreshing' : ''}`}>
            {items.map((item) => {
              const sm = stateMeta(item.state);
              const im = inviteMeta(item.my_invitation_status);
              const canQuickRespond =
                item.my_invitation_status === 'pending' &&
                item.status === 'scheduled' &&
                item.state !== 'ended' &&
                !item.my_checked_in_at;
              return (
                <article className={`meeting-row ${item.state === 'cancelled' ? 'meeting-row-cancelled' : ''}`} key={item.id}>
                  <Link to={`/meetings/${item.id}`} className="meeting-row-body">
                    <div className={`meeting-date-tile tile-${item.state}`}>
                      <small>{formatMonthDay(item.start_time).split('月')[0]}月</small>
                      <strong>{formatMonthDay(item.start_time).split('月')[1].replace('日', '')}</strong>
                      <span>{formatMonthDay(item.start_time, { weekday: true }).split(' · ')[1]}</span>
                    </div>
                    <div className="meeting-row-content">
                      <div className="meeting-row-title">
                        <h3>{item.title}</h3>
                        <Badge tone={sm.tone}>{sm.label}</Badge>
                      </div>
                      <div className="meeting-row-meta">
                        <span>
                          <Clock3 size={15} />
                          {formatRange(item.start_time, item.end_time)}
                        </span>
                        <span>
                          <MapPin size={15} />
                          {item.room_name}
                        </span>
                        <span>
                          <UserRound size={15} />
                          {item.organizer_name}
                          <em>{item.organizer_department || '管理员'}</em>
                        </span>
                      </div>
                      <div className="meeting-row-tags">
                        {item.my_relation === 'organizer' && <span className="soft-tag soft-tag-owner">我组织的</span>}
                        {item.my_invitation_status && (
                          <Badge tone={im.tone} dot>
                            我的邀请 · {im.label}
                          </Badge>
                        )}
                        {item.has_minutes && (
                          <span className="soft-tag">
                            <ClipboardList size={13} /> 有会议纪要
                          </span>
                        )}
                        {item.can_check_in && (
                          <span className="soft-tag soft-tag-checkin">
                            <span className="pulse-dot" /> 签到进行中
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="meeting-row-side">
                      <div className="response-summary">
                        <div className="response-avatars">
                          <Avatar name={item.organizer_name} size="sm" />
                          {item.accepted_count > 0 && (
                            <span className="response-count">{item.accepted_count}</span>
                          )}
                        </div>
                        <span>
                          {item.invitee_count > 0
                            ? `${item.accepted_count} / ${item.invitee_count} 人已接受`
                            : '暂未邀请参会人'}
                        </span>
                        <small>
                          {item.state === 'ended' && item.invitee_count > 0
                            ? `已签到 ${item.checked_in_count} 人`
                            : item.has_minutes
                              ? '纪要已归档'
                              : '查看会议详情'}
                        </small>
                      </div>
                      <ChevronRight size={19} className="meeting-row-chevron" />
                    </div>
                  </Link>
                  {canQuickRespond && (
                    <div className="meeting-row-quick">
                      <span>邀请待确认：</span>
                      <button
                        type="button"
                        className="btn btn-secondary btn-xs"
                        disabled={Boolean(busyId)}
                        onClick={() => respond(item.id, 'declined')}
                      >
                        {busyId === `${item.id}-declined` ? <Spinner size={13} /> : <X size={13} />} 婉拒
                      </button>
                      <button
                        type="button"
                        className="btn btn-primary btn-xs"
                        disabled={Boolean(busyId)}
                        onClick={() => respond(item.id, 'accepted')}
                      >
                        {busyId === `${item.id}-accepted` ? <Spinner size={13} /> : <Check size={13} />} 接受
                      </button>
                    </div>
                  )}
                </article>
              );
            })}
          </div>
          <div className="list-footer">
            <span>
              第 {data.page} 页 · 每页 {data.page_size} 条
              {data.total > 0 && (
                <>
                  ，当前显示第 {(data.page - 1) * data.page_size + 1}–{Math.min(data.page * data.page_size, data.total)} 条
                </>
              )}
            </span>
            <Pagination page={data.page} totalPages={data.total_pages} onChange={(nextPage) => updateParams({ page: nextPage })} />
          </div>
        </>
      )}
    </div>
  );
}
