import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  BarChart3,
  CalendarClock,
  CalendarDays,
  CheckCircle2,
  Clock3,
  DoorOpen,
  Info,
  MailCheck,
  RefreshCw,
  UserCheck,
  UsersRound,
} from 'lucide-react';
import { api, errorMessage } from '../api';
import { ErrorBlock, PageHeader, Spinner } from '../components/ui';
import {
  formatDateTime,
  formatDuration,
  stateMeta,
  toShanghaiInput,
} from '../utils';

const PERIODS = [
  { key: 'all', label: '全部时间' },
  { key: '30d', label: '近 30 天' },
  { key: '90d', label: '近 90 天' },
  { key: 'year', label: '今年以来' },
];

function dateInputDaysAgo(days) {
  return toShanghaiInput(new Date(Date.now() - days * 86400000)).slice(0, 10);
}

function periodParams(period) {
  if (period === '30d') return { from: dateInputDaysAgo(29), to: dateInputDaysAgo(0) };
  if (period === '90d') return { from: dateInputDaysAgo(89), to: dateInputDaysAgo(0) };
  if (period === 'year') return { from: `${toShanghaiInput(new Date()).slice(0, 4)}-01-01`, to: dateInputDaysAgo(0) };
  return {};
}

function percent(numerator, denominator) {
  if (!denominator) return 0;
  return Math.round((numerator / denominator) * 1000) / 10;
}

function Donut({ segments, centerLabel, centerHint, size = 'lg' }) {
  const total = segments.reduce((sum, segment) => sum + segment.value, 0);
  let cursor = 0;
  const stops = [];
  segments.forEach((segment) => {
    const start = total ? (cursor / total) * 100 : 0;
    cursor += segment.value;
    const end = total ? (cursor / total) * 100 : 0;
    if (segment.value > 0) stops.push(`${segment.color} ${start}% ${end}%`);
  });
  const background = total
    ? `conic-gradient(${stops.join(', ')})`
    : 'conic-gradient(#E4E9F1 0% 100%)';
  return (
    <div className={`donut-wrap donut-${size}`} style={{ background }}>
      <div className="donut-hole">
        <strong>{centerLabel}</strong>
        <span>{centerHint}</span>
      </div>
    </div>
  );
}

export default function StatisticsPage() {
  const [period, setPeriod] = useState('all');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [refreshTick, setRefreshTick] = useState(0);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const result = await api('/statistics/overview', { params: periodParams(period) });
      setData(result);
      setError('');
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [period]);

  useEffect(() => {
    load();
  }, [load, refreshTick]);

  const derived = useMemo(() => {
    if (!data) return null;
    const invitation = data.invitation;
    const invitationSegments = [
      { key: 'accepted', label: '已接受', value: invitation.accepted, color: '#0F8F6F', tone: 'green' },
      { key: 'pending', label: '待确认', value: invitation.pending, color: '#E89B1C', tone: 'amber' },
      { key: 'declined', label: '已拒绝', value: invitation.declined, color: '#DE5741', tone: 'red' },
    ];
    const maxDept = Math.max(...data.department_stats.map((item) => item.meeting_count), 1);
    const maxRoom = Math.max(...data.room_stats.map((item) => item.booked_minutes), 1);
    const statusTotal = data.summary.total_meetings || 1;
    const statusItems = [
      { key: 'upcoming', label: '未开始', value: data.status_breakdown.upcoming, color: '#2C4BF2' },
      { key: 'ongoing', label: '进行中', value: data.status_breakdown.ongoing, color: '#E89B1C' },
      { key: 'ended', label: '已结束', value: data.status_breakdown.ended, color: '#0F8F6F' },
      { key: 'cancelled', label: '已取消', value: data.status_breakdown.cancelled, color: '#DE5741' },
    ];
    return { invitationSegments, maxDept, maxRoom, statusTotal, statusItems };
  }, [data]);

  if (loading && !data) {
    return (
      <div className="page-stack">
        <div className="skeleton skeleton-heading" />
        <div className="stat-grid">
          {[0, 1, 2, 3].map((item) => (
            <div className="skeleton skeleton-stat" key={item} />
          ))}
        </div>
        <div className="skeleton skeleton-panel" />
      </div>
    );
  }
  if (error && !data) {
    return (
      <div className="page-stack">
        <PageHeader eyebrow="ANALYTICS" title="统计分析" subtitle="洞察企业会议运行情况，让会议管理有据可依。" />
        <div className="panel">
          <ErrorBlock message={error} onRetry={() => setRefreshTick((value) => value + 1)} />
        </div>
      </div>
    );
  }

  const summary = data.summary;
  const invitation = data.invitation;
  const checkin = data.checkin;
  const totalBookedHours = data.total_booked_minutes / 60;
  const periodLabel = PERIODS.find((item) => item.key === period)?.label || '全部时间';

  return (
    <div className="page-stack statistics-page">
      <PageHeader
        eyebrow="ANALYTICS"
        title="统计分析"
        subtitle="洞察企业会议运行情况，让会议管理有据可依。"
        actions={
          <div className="stats-header-actions">
            <div className="period-switch" role="group" aria-label="统计周期">
              {PERIODS.map((item) => (
                <button
                  key={item.key}
                  type="button"
                  className={period === item.key ? 'period-active' : ''}
                  onClick={() => setPeriod(item.key)}
                  disabled={loading && period === item.key}
                >
                  {item.label}
                </button>
              ))}
            </div>
            <button
              type="button"
              className="icon-button stats-refresh"
              onClick={() => setRefreshTick((value) => value + 1)}
              aria-label="刷新统计数据"
              title="刷新统计数据"
              disabled={loading}
            >
              {loading ? <Spinner size={17} /> : <RefreshCw size={17} />}
            </button>
          </div>
        }
      />

      <div className="stats-meta-line">
        <span>
          统计周期：<strong>{periodLabel}</strong>
          {data.period.from && data.period.to ? `（${data.period.from} 至 ${data.period.to}）` : '（全部记录）'}
        </span>
        <span>数据更新时间：{formatDateTime(data.generated_at)}</span>
      </div>

      <section className="stat-grid" aria-label="会议核心指标">
        <div className="stat-card stat-teal stat-card-static">
          <div className="stat-card-top">
            <span className="stat-icon">
              <CalendarDays size={21} strokeWidth={1.9} />
            </span>
          </div>
          <div className="stat-value">{summary.total_meetings}</div>
          <div className="stat-label">会议总数</div>
          <div className="stat-note">含有效会议与已取消会议</div>
        </div>
        <div className="stat-card stat-blue stat-card-static">
          <div className="stat-card-top">
            <span className="stat-icon">
              <CheckCircle2 size={21} strokeWidth={1.9} />
            </span>
          </div>
          <div className="stat-value">{summary.ended}</div>
          <div className="stat-label">已结束会议</div>
          <div className="stat-note">进行中 {summary.ongoing} 场 · 未开始 {summary.upcoming} 场</div>
        </div>
        <div className="stat-card stat-sand stat-card-static">
          <div className="stat-card-top">
            <span className="stat-icon">
              <MailCheck size={21} strokeWidth={1.9} />
            </span>
          </div>
          <div className="stat-value">{invitation.response_rate}%</div>
          <div className="stat-label">邀请确认率</div>
          <div className="stat-note">
            已确认 {invitation.accepted + invitation.declined} / {invitation.total} 人次
          </div>
        </div>
        <div className="stat-card stat-rose stat-card-static">
          <div className="stat-card-top">
            <span className="stat-icon">
              <UserCheck size={21} strokeWidth={1.9} />
            </span>
          </div>
          <div className="stat-value">{checkin.rate}%</div>
          <div className="stat-label">会议到会率</div>
          <div className="stat-note">
            已签到 {checkin.checked_in} / 应到 {checkin.expected} 人
          </div>
        </div>
      </section>

      {derived && (
        <section className="panel status-strip panel-static">
          <div className="status-strip-heading">
            <div>
              <span className="eyebrow">STATUS OVERVIEW</span>
              <h3>会议状态分布</h3>
            </div>
            <span className="status-strip-total">共 {summary.total_meetings} 场会议</span>
          </div>
          <div className="status-segments" aria-hidden="true">
            {derived.statusItems.map((item) =>
              item.value > 0 ? (
                <span
                  key={item.key}
                  style={{
                    width: `${(item.value / derived.statusTotal) * 100}%`,
                    background: item.color,
                  }}
                  title={`${item.label} ${item.value} 场`}
                />
              ) : null,
            )}
          </div>
          <div className="status-legend">
            {derived.statusItems.map((item) => (
              <div key={item.key}>
                <span className="status-legend-dot" style={{ background: item.color }} />
                <span>{item.label}</span>
                <strong>{item.value}</strong>
                <small>{percent(item.value, summary.total_meetings)}%</small>
              </div>
            ))}
          </div>
        </section>
      )}

      {derived && (
        <div className="stats-grid">
          <section className="panel chart-panel dept-chart-panel">
            <div className="chart-heading">
              <div>
                <span className="eyebrow">BY DEPARTMENT</span>
                <h3>部门会议数量</h3>
                <p>按组织者所属部门统计有效会议数量（不含已取消会议）</p>
              </div>
              <span className="chart-heading-icon">
                <BarChart3 size={20} />
              </span>
            </div>
            <div className="dept-bars">
              {data.department_stats.map((item, index) => (
                <div className="dept-bar-row" key={item.department_id}>
                  <div className="dept-bar-label">
                    <strong>{item.department_name}</strong>
                    <small>{item.employee_count} 名在岗员工</small>
                  </div>
                  <div className="dept-bar-track">
                    <span
                      className={`dept-bar-fill dept-fill-${(index % 5) + 1}`}
                      style={{ width: `${item.meeting_count ? Math.max((item.meeting_count / derived.maxDept) * 100, 5) : 0}%` }}
                    />
                  </div>
                  <div className="dept-bar-value">
                    <strong>{item.meeting_count}</strong>
                    <small>
                      {item.ended_count} 场已结束
                      {item.cancelled_count > 0 ? ` · ${item.cancelled_count} 场已取消` : ''}
                    </small>
                  </div>
                </div>
              ))}
            </div>
            <div className="chart-footnote">
              <Info size={14} /> 已取消的会议单列展示，不计入部门有效会议数量。
            </div>
          </section>

          <section className="panel chart-panel invitation-chart-panel">
            <div className="chart-heading">
              <div>
                <span className="eyebrow">INVITATIONS</span>
                <h3>邀请确认情况</h3>
                <p>有效会议的参会邀请与回复状态分布</p>
              </div>
              <span className="chart-heading-icon chart-heading-icon-gold">
                <MailCheck size={20} />
              </span>
            </div>
            <div className="donut-panel-body">
              <Donut
                segments={derived.invitationSegments}
                centerLabel={invitation.total}
                centerHint="邀请人次"
              />
              <div className="donut-legend">
                {derived.invitationSegments.map((segment) => (
                  <div className="donut-legend-row" key={segment.key}>
                    <span className="donut-legend-dot" style={{ background: segment.color }} />
                    <span>{segment.label}</span>
                    <strong>{segment.value}</strong>
                    <small>{percent(segment.value, invitation.total)}%</small>
                  </div>
                ))}
              </div>
            </div>
            <div className="invitation-insights">
              <div>
                <span>邀请确认率</span>
                <strong>{invitation.response_rate}%</strong>
              </div>
              <div>
                <span>邀请接受率</span>
                <strong>{invitation.acceptance_rate}%</strong>
              </div>
            </div>
          </section>

          <section className="panel chart-panel room-chart-panel">
            <div className="chart-heading">
              <div>
                <span className="eyebrow">ROOM USAGE</span>
                <h3>会议室使用情况</h3>
                <p>按有效会议的预订场次与累计时长统计，不包含已取消会议</p>
              </div>
              <div className="room-total-chip">
                <Clock3 size={15} />
                <span>
                  累计 <strong>{totalBookedHours.toFixed(1)}</strong> 小时
                </span>
              </div>
            </div>
            <div className="room-usage-list">
              {data.room_stats.map((room, index) => (
                <div className="room-usage-row" key={room.room_id}>
                  <div className={`room-usage-icon usage-icon-${(index % 4) + 1}`}>
                    <DoorOpen size={19} />
                  </div>
                  <div className="room-usage-main">
                    <div className="room-usage-title">
                      <div>
                        <strong>{room.room_name}</strong>
                        <small>{room.room_location} · {room.capacity} 人</small>
                      </div>
                      <div className="room-usage-numbers">
                        <strong>{room.booked_minutes ? formatDuration(room.booked_minutes) : '未使用'}</strong>
                        <small>{room.meeting_count} 场会议 · {room.booking_share}% 时长占比</small>
                      </div>
                    </div>
                    <div className="room-usage-track">
                      <span
                        style={{ width: `${room.booked_minutes ? Math.max((room.booked_minutes / derived.maxRoom) * 100, 5) : 0}%` }}
                      />
                    </div>
                  </div>
                </div>
              ))}
            </div>
            <div className="chart-footnote">
              <Info size={14} /> 时长占比表示该会议室预订时长占全部会议室预订总时长的比例。
            </div>
          </section>

          <section className="panel chart-panel checkin-chart-panel">
            <div className="chart-heading">
              <div>
                <span className="eyebrow">ATTENDANCE</span>
                <h3>会议签到情况</h3>
                <p>已开始的有效会议中，已接受邀请人员的到会比例</p>
              </div>
              <span className="chart-heading-icon chart-heading-icon-blue">
                <UserCheck size={20} />
              </span>
            </div>
            <div className="checkin-chart-body">
              <Donut
                segments={[
                  { value: checkin.checked_in, color: '#0F8F6F' },
                  { value: checkin.not_checked_in, color: '#E4E9F1' },
                ]}
                centerLabel={checkin.expected ? `${checkin.rate}%` : '—'}
                centerHint="到会率"
                size="md"
              />
              <div className="checkin-chart-legend">
                <div>
                  <span className="donut-legend-dot" style={{ background: '#0F8F6F' }} />
                  <span>已签到</span>
                  <strong>{checkin.checked_in}</strong>
                  <small>人</small>
                </div>
                <div>
                  <span className="donut-legend-dot" style={{ background: '#CBD3E0' }} />
                  <span>未签到</span>
                  <strong>{checkin.not_checked_in}</strong>
                  <small>人</small>
                </div>
                <div>
                  <span className="donut-legend-dot" style={{ background: '#99A5B8' }} />
                  <span>应到人数</span>
                  <strong>{checkin.expected}</strong>
                  <small>人</small>
                </div>
              </div>
            </div>
            <div className="checkin-insight-note">
              <CalendarClock size={16} />
              {checkin.expected
                ? `已开始会议的应到 ${checkin.expected} 人中，有 ${checkin.checked_in} 人完成签到，${checkin.not_checked_in} 人尚未签到。`
                : '当前统计周期内暂无已开始的有效会议，暂时没有签到数据。'}
            </div>
          </section>
        </div>
      )}

      <div className="stats-footnote panel">
        <Info size={16} />
        <p>
          <strong>统计口径：</strong>会议按开始时间归属统计周期；部门会议按会议组织者所属部门归集；会议室使用情况不包含已取消会议；邀请确认情况包含有效会议的全部邀请；到会率仅统计已开始（进行中或已结束）的有效会议中已接受邀请的参会人。
        </p>
      </div>
    </div>
  );
}
