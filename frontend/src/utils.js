const TZ = 'Asia/Shanghai';
const pad = (n) => String(n).padStart(2, '0');

export function parseAnyTime(value) {
  if (!value) return null;
  if (value instanceof Date) return value;
  const text = String(value);
  if (/[zZ]$/.test(text) || /[+-]\d{2}:\d{2}$/.test(text)) return new Date(text);
  if (/^\d{4}-\d{2}-\d{2}$/.test(text)) return new Date(`${text}T00:00:00+08:00`);
  const normalized = text.includes('T') ? text : text.replace(' ', 'T');
  return new Date(`${normalized}+08:00`);
}

function zonedParts(value) {
  const d = value instanceof Date ? value : parseAnyTime(value);
  if (!d || Number.isNaN(d.getTime())) return null;
  const formatter = new Intl.DateTimeFormat('zh-CN', {
    timeZone: TZ,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    weekday: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
  const map = {};
  formatter.formatToParts(d).forEach((p) => {
    if (p.type !== 'literal') map[p.type] = p.value;
  });
  return {
    year: map.year,
    month: Number(map.month),
    day: Number(map.day),
    weekday: map.weekday,
    hour: Number(map.hour) % 24,
    minute: Number(map.minute),
  };
}

export function formatTime(value) {
  const p = zonedParts(value);
  return p ? `${pad(p.hour)}:${pad(p.minute)}` : '—';
}

export function formatMonthDay(value, { year = false, weekday = false } = {}) {
  const p = zonedParts(value);
  if (!p) return '—';
  return `${year ? `${p.year}年` : ''}${p.month}月${p.day}日${weekday ? ` · ${p.weekday}` : ''}`;
}

export function formatDateTime(value, { year = false, weekday = false } = {}) {
  const p = zonedParts(value);
  if (!p) return '—';
  return `${formatMonthDay(value, { year, weekday })} ${pad(p.hour)}:${pad(p.minute)}`;
}

export function formatFullDateTime(value) {
  const p = zonedParts(value);
  if (!p) return '—';
  return `${p.year}年${p.month}月${p.day}日 ${p.weekday} ${pad(p.hour)}:${pad(p.minute)}`;
}

export function formatRange(start, end) {
  const a = zonedParts(start);
  const b = zonedParts(end);
  if (!a || !b) return '时间待定';
  const sameDay = a.year === b.year && a.month === b.month && a.day === b.day;
  const currentShanghaiYear = String(new Date(Date.now() + 8 * 3600 * 1000).getUTCFullYear());
  const yearPrefix = a.year === currentShanghaiYear ? '' : `${a.year}年`;
  if (sameDay) {
    return `${yearPrefix}${a.month}月${a.day}日 ${a.weekday} · ${pad(a.hour)}:${pad(a.minute)} – ${pad(b.hour)}:${pad(b.minute)}`;
  }
  return `${yearPrefix}${a.month}月${a.day}日 ${pad(a.hour)}:${pad(a.minute)} – ${b.month}月${b.day}日 ${pad(b.hour)}:${pad(b.minute)}`;
}

export function durationMinutes(start, end) {
  const a = parseAnyTime(start);
  const b = parseAnyTime(end);
  if (!a || !b || Number.isNaN(a.getTime()) || Number.isNaN(b.getTime())) return 0;
  return Math.round((b.getTime() - a.getTime()) / 60000);
}

export function formatDuration(start, endOrMinutes) {
  const minutes =
    typeof start === 'number'
      ? start
      : typeof endOrMinutes === 'number'
        ? endOrMinutes
        : durationMinutes(start, endOrMinutes);
  if (minutes <= 0) return '—';
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours && rest) return `${hours} 小时 ${rest} 分钟`;
  if (hours) return `${hours} 小时`;
  return `${rest} 分钟`;
}

export function relativeTime(value) {
  const d = value instanceof Date ? value : new Date(value);
  if (!d || Number.isNaN(d.getTime())) return '—';
  const diff = Date.now() - d.getTime();
  if (diff < 0) return formatDateTime(value);
  if (diff < 60 * 1000) return '刚刚';
  if (diff < 3600 * 1000) return `${Math.floor(diff / 60000)} 分钟前`;
  if (diff < 86400 * 1000) return `${Math.floor(diff / 3600000)} 小时前`;
  if (diff < 86400 * 1000 * 7) return `${Math.floor(diff / 86400000)} 天前`;
  return formatDateTime(value, { year: true });
}

const STATE_META = {
  upcoming: { label: '未开始', tone: 'blue' },
  ongoing: { label: '进行中', tone: 'amber' },
  ended: { label: '已结束', tone: 'slate' },
  cancelled: { label: '已取消', tone: 'red' },
};

export function stateMeta(state) {
  return STATE_META[state] || { label: '未知', tone: 'slate' };
}

const INVITE_META = {
  pending: { label: '待确认', tone: 'amber' },
  accepted: { label: '已接受', tone: 'green' },
  declined: { label: '已拒绝', tone: 'red' },
};

export function inviteMeta(status) {
  return INVITE_META[status] || { label: '未受邀', tone: 'slate' };
}

export function roleLabel(role) {
  return role === 'admin' ? '系统管理员' : '普通员工';
}

export function avatarText(name) {
  if (!name) return '?';
  return name.length <= 2 ? name : name.slice(-2);
}

const AVATAR_PALETTE = [
  ['#e8edff', '#2748b8'],
  ['#ffefe8', '#b43f20'],
  ['#e6f6f0', '#0a7359'],
  ['#fff3d6', '#8c5a00'],
  ['#efeafb', '#5b3bb5'],
  ['#e7f3f8', '#17627c'],
  ['#f5e9f1', '#8c3b6e'],
  ['#eef1f5', '#4b5568'],
];

export function avatarColors(name = '') {
  let hash = 0;
  for (let i = 0; i < name.length; i += 1) hash = (hash * 31 + name.charCodeAt(i)) >>> 0;
  return AVATAR_PALETTE[hash % AVATAR_PALETTE.length];
}

/** 将北京时间 Date 转为 datetime-local 输入值（YYYY-MM-DDTHH:mm）。 */
export function toShanghaiInput(date) {
  const shifted = new Date(date.getTime() + 8 * 3600 * 1000);
  return `${shifted.getUTCFullYear()}-${pad(shifted.getUTCMonth() + 1)}-${pad(shifted.getUTCDate())}T${pad(shifted.getUTCHours())}:${pad(shifted.getUTCMinutes())}`;
}

export function fromShanghaiInput(value) {
  if (!value) return null;
  return new Date(`${value.length === 16 ? `${value}:00` : value}+08:00`);
}

export function defaultMeetingStart() {
  const base = new Date(Date.now() + 60 * 60 * 1000);
  const shifted = new Date(base.getTime() + 8 * 3600 * 1000);
  shifted.setUTCSeconds(0, 0);
  const rem = shifted.getUTCMinutes() % 30;
  if (rem !== 0) shifted.setUTCMinutes(shifted.getUTCMinutes() + (30 - rem));
  return `${shifted.getUTCFullYear()}-${pad(shifted.getUTCMonth() + 1)}-${pad(shifted.getUTCDate())}T${pad(shifted.getUTCHours())}:${pad(shifted.getUTCMinutes())}`;
}

export function addMinutesToInput(value, minutes) {
  const d = fromShanghaiInput(value);
  if (!d || Number.isNaN(d.getTime())) return '';
  return toShanghaiInput(new Date(d.getTime() + minutes * 60000));
}

export function inputToApiTime(value) {
  if (!value) return value;
  return value.length === 16 ? `${value}:00` : value;
}

export function apiTimeToInput(value) {
  return value ? value.slice(0, 16) : '';
}

export function normalizeSearch(value) {
  return String(value || '').trim();
}

export function cx(...args) {
  return args.filter(Boolean).join(' ');
}
