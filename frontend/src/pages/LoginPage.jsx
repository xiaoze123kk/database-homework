import { useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { ArrowRight, Eye, EyeOff, ShieldCheck } from 'lucide-react';
import { errorMessage } from '../api';
import { useAuth } from '../auth';
import BrandMark from '../components/BrandMark';
import { Spinner } from '../components/ui';
import { formatMonthDay } from '../utils';

const DEMO_ACCOUNTS = [
  { label: '管理员演示', username: 'admin', password: 'Admin@123456', hint: '全局管理 · 统计 · 账号与会议室' },
  { label: '员工演示', username: 'zhangwei', password: 'Emp@123456', hint: '张伟 · 查看邀请 · 发起会议 · 签到' },
];

const PREVIEW_AGENDA = [
  {
    time: '09:30',
    end: '10:30',
    title: '产品研发周会 · 迭代评审',
    room: '星海会议室',
    status: '已确认',
    tone: 'cobalt',
  },
  {
    time: '13:30',
    end: '14:30',
    title: '2027 年度预算沟通会',
    room: '领航报告厅',
    status: '待确认',
    tone: 'amber',
  },
  {
    time: '16:00',
    end: '17:00',
    title: '产品体验复盘会',
    room: '星海会议室',
    status: '有纪要',
    tone: 'jade',
  },
];

export default function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [activeDemo, setActiveDemo] = useState('');

  if (user) {
    return <Navigate to={location.state?.from || '/'} replace />;
  }

  function fillDemo(account) {
    setUsername(account.username);
    setPassword(account.password);
    setActiveDemo(account.username);
    setError('');
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (!username.trim() || !password) {
      setError('请输入登录账号和密码');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      await login(username.trim(), password);
      navigate(location.state?.from || '/', { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="login-page">
      <section className="login-showcase" aria-label="产品介绍">
        <div className="login-brand">
          <BrandMark size={38} />
          <span className="brand-copy">
            <strong>会序</strong>
            <small>企业会议管理</small>
          </span>
        </div>

        <div className="showcase-copy">
          <span className="showcase-kicker">会议排期到纪要，一条线走完</span>
          <h1>
            开会这件事，
            <br />
            <em>清清楚楚。</em>
          </h1>
          <p>从发起邀请、确认参会到现场签到和会后纪要，每一场会都在这里按序推进。</p>
        </div>

        <div className="showcase-board" aria-hidden="true">
          <div className="board-head">
            <div>
              <span>今日日程</span>
              <strong>{formatMonthDay(new Date(), { weekday: true })}</strong>
            </div>
            <span className="board-badge">3 场会议</span>
          </div>
          <div className="board-list">
            {PREVIEW_AGENDA.map((item) => (
              <div className="board-row" key={`${item.time}-${item.title}`}>
                <div className="board-time">
                  <strong>{item.time}</strong>
                  <small>{item.end}</small>
                </div>
                <div className={`board-event board-event-${item.tone}`}>
                  <div>
                    <strong>{item.title}</strong>
                    <small>{item.room}</small>
                  </div>
                  <span>{item.status}</span>
                </div>
              </div>
            ))}
          </div>
          <div className="board-foot">
            <span><i className="dot-cobalt" />排期</span>
            <span><i className="dot-amber" />确认</span>
            <span><i className="dot-signal" />签到</span>
            <span><i className="dot-jade" />纪要</span>
          </div>
        </div>

        <div className="showcase-features">
          <span>会议排期</span>
          <i />
          <span>邀请确认</span>
          <i />
          <span>现场签到</span>
          <i />
          <span>纪要归档</span>
        </div>
      </section>

      <section className="login-panel">
        <div className="login-card">
          <div className="login-mobile-brand">
            <BrandMark size={34} />
            <span className="brand-copy">
              <strong>会序</strong>
              <small>企业会议管理</small>
            </span>
          </div>
          <div className="login-heading">
            <h2>登录工作台</h2>
            <p>使用管理员分配的账号和密码登录。</p>
          </div>

          <form className="login-form" onSubmit={handleSubmit} noValidate>
            <div className="login-field">
              <label htmlFor="login-username">登录账号</label>
              <div className="login-input-wrap">
                <input
                  id="login-username"
                  name="username"
                  type="text"
                  autoComplete="username"
                  placeholder="请输入管理员分配的账号"
                  value={username}
                  onChange={(event) => {
                    setUsername(event.target.value);
                    setError('');
                  }}
                  disabled={submitting}
                />
              </div>
            </div>
            <div className="login-field">
              <label htmlFor="login-password">登录密码</label>
              <div className="login-input-wrap">
                <input
                  id="login-password"
                  name="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  placeholder="请输入登录密码"
                  value={password}
                  onChange={(event) => {
                    setPassword(event.target.value);
                    setError('');
                  }}
                  disabled={submitting}
                />
                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowPassword((value) => !value)}
                  aria-label={showPassword ? '隐藏密码' : '显示密码'}
                  tabIndex={-1}
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </div>

            {error && (
              <div className="form-alert" role="alert">
                {error}
              </div>
            )}

            <button type="submit" className="btn btn-primary login-submit" disabled={submitting}>
              {submitting ? (
                <>
                  <Spinner size={18} /> 正在登录…
                </>
              ) : (
                <>
                  登录工作台 <ArrowRight size={18} />
                </>
              )}
            </button>
          </form>

          <div className="demo-box">
            <div className="demo-heading">
              <span>课程演示账号</span>
              <small>点击即可填入账号和密码</small>
            </div>
            <div className="demo-grid">
              {DEMO_ACCOUNTS.map((account) => (
                <button
                  key={account.username}
                  type="button"
                  className={`demo-account ${activeDemo === account.username ? 'demo-account-active' : ''}`}
                  onClick={() => fillDemo(account)}
                >
                  <strong>{account.label}</strong>
                  <code>{account.username}</code>
                  <small>{account.hint}</small>
                </button>
              ))}
            </div>
          </div>

          <p className="login-footnote">
            <ShieldCheck size={15} />
            账号由管理员统一创建，系统不开放自主注册
          </p>
        </div>
      </section>
    </div>
  );
}
