import { useState } from 'react';
import {
  AtSign,
  Building2,
  Clock3,
  KeyRound,
  Phone,
  Save,
  ShieldCheck,
  UserRound,
} from 'lucide-react';
import { api, errorMessage } from '../api';
import { useAuth } from '../auth';
import { useToast } from '../components/Toast';
import { Avatar, Badge, Field, PageHeader, Spinner } from '../components/ui';
import { formatDateTime, roleLabel } from '../utils';

export default function ProfilePage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setError('');
    setSuccess('');
    if (!currentPassword || !newPassword || !confirmPassword) {
      setError('请完整填写当前密码、新密码与确认密码');
      return;
    }
    if (newPassword.length < 8 || newPassword.length > 64 || !/[A-Za-z]/.test(newPassword) || !/\d/.test(newPassword)) {
      setError('新密码需为 8–64 位，且同时包含字母和数字');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('两次输入的新密码不一致');
      return;
    }
    if (newPassword === currentPassword) {
      setError('新密码不能与当前密码相同');
      return;
    }
    setSubmitting(true);
    try {
      await api('/auth/change-password', {
        method: 'POST',
        body: { current_password: currentPassword, new_password: newPassword },
      });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setSuccess('密码修改成功，其他设备上的登录会话已失效');
      toast('密码修改成功', 'success');
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  const infoItems = [
    { icon: UserRound, label: '登录账号', value: user.username },
    { icon: ShieldCheck, label: '工号', value: user.employee_no },
    { icon: Building2, label: '所属部门', value: user.department_name || '未归属部门' },
    { icon: AtSign, label: '邮箱', value: user.email || '未填写' },
    { icon: Phone, label: '联系电话', value: user.phone || '未填写' },
    { icon: Clock3, label: '最近登录', value: user.last_login_at ? formatDateTime(user.last_login_at, { year: true }) : '刚刚首次登录' },
  ];

  return (
    <div className="page-stack profile-page">
      <PageHeader
        eyebrow="ACCOUNT"
        title="个人中心"
        subtitle="查看你的账号信息，并定期更新登录密码以保障账号安全。"
      />

      <div className="profile-grid">
        <section className="panel profile-card">
          <div className="profile-cover">
            <div className="profile-cover-orb" />
            <span className="profile-cover-label">员工编号 · {user.employee_no}</span>
          </div>
          <div className="profile-identity">
            <Avatar name={user.name} size="xl" className="profile-avatar" />
            <div>
              <h3>{user.name}</h3>
              <p>{user.title || roleLabel(user.role)}</p>
              <Badge tone={user.role === 'admin' ? 'teal' : 'slate'}>
                {user.role === 'admin' && <ShieldCheck size={13} />}
                {roleLabel(user.role)}
              </Badge>
            </div>
          </div>
          <div className="profile-info-list">
            {infoItems.map((item) => {
              const Icon = item.icon;
              return (
                <div className="profile-info-row" key={item.label}>
                  <span className="profile-info-icon">
                    <Icon size={17} />
                  </span>
                  <span>
                    <small>{item.label}</small>
                    <strong>{item.value}</strong>
                  </span>
                </div>
              );
            })}
          </div>
          <p className="profile-note">
            如需修改姓名、部门等基础信息，请联系系统管理员。
          </p>
        </section>

        <section className="panel password-card">
          <div className="password-card-heading">
            <span className="password-icon">
              <KeyRound size={21} />
            </span>
            <div>
              <span className="eyebrow">SECURITY</span>
              <h3>修改登录密码</h3>
              <p>定期更换密码，建议使用不易被猜到的字母与数字组合。</p>
            </div>
          </div>
          <form className="password-form" onSubmit={handleSubmit} noValidate>
            <Field label="当前密码" htmlFor="current-password" required>
              <input
                id="current-password"
                className="input"
                type="password"
                autoComplete="current-password"
                placeholder="请输入当前登录密码"
                value={currentPassword}
                onChange={(event) => {
                  setCurrentPassword(event.target.value);
                  setError('');
                  setSuccess('');
                }}
                disabled={submitting}
              />
            </Field>
            <Field label="新密码" htmlFor="new-password" required hint="8–64 位，必须同时包含字母和数字。">
              <input
                id="new-password"
                className="input"
                type="password"
                autoComplete="new-password"
                placeholder="请输入新密码"
                value={newPassword}
                onChange={(event) => {
                  setNewPassword(event.target.value);
                  setError('');
                  setSuccess('');
                }}
                disabled={submitting}
              />
            </Field>
            <Field label="确认新密码" htmlFor="confirm-password" required>
              <input
                id="confirm-password"
                className="input"
                type="password"
                autoComplete="new-password"
                placeholder="请再次输入新密码"
                value={confirmPassword}
                onChange={(event) => {
                  setConfirmPassword(event.target.value);
                  setError('');
                  setSuccess('');
                }}
                disabled={submitting}
              />
            </Field>
            {error && (
              <div className="form-alert" role="alert">
                {error}
              </div>
            )}
            {success && (
              <div className="form-success" role="status">
                {success}
              </div>
            )}
            <div className="password-actions">
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? <Spinner size={17} /> : <Save size={17} />}
                {submitting ? '正在保存…' : '保存新密码'}
              </button>
            </div>
            <div className="password-security-note">
              <ShieldCheck size={16} />
              密码采用 PBKDF2 安全哈希后存储，系统不会保存或展示你的明文密码。修改成功后，当前设备保持登录，其他设备上的会话将自动失效。
            </div>
          </form>
        </section>
      </div>
    </div>
  );
}
