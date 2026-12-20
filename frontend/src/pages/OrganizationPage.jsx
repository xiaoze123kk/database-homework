import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AtSign,
  Building2,
  KeyRound,
  Pencil,
  Phone,
  Plus,
  Power,
  PowerOff,
  RotateCcw,
  ShieldCheck,
  UserCheck,
  UserPlus,
  UserX,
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
import { formatDateTime, roleLabel } from '../utils';

const EMPTY_USER = {
  name: '',
  username: '',
  employee_no: '',
  department_id: '',
  title: '',
  role: 'employee',
  email: '',
  phone: '',
  password: '',
};

function initialUserForm(user, departments) {
  if (user) {
    return {
      name: user.name || '',
      username: user.username || '',
      employee_no: user.employee_no || '',
      department_id: user.department_id ? String(user.department_id) : '',
      title: user.title || '',
      role: user.role || 'employee',
      email: user.email || '',
      phone: user.phone || '',
      password: '',
    };
  }
  const firstEmployeeDepartment = departments.find((dept) => dept.name !== '行政管理部') || departments[0];
  return { ...EMPTY_USER, department_id: firstEmployeeDepartment ? String(firstEmployeeDepartment.id) : '' };
}

function UserFormModal({ open, onClose, user, departments, onSaved }) {
  const { toast } = useToast();
  const isEdit = Boolean(user);
  const [form, setForm] = useState(() => initialUserForm(user, departments));
  const [errors, setErrors] = useState({});
  const [submitError, setSubmitError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!open) return;
    setForm(initialUserForm(user, departments));
    setErrors({});
    setSubmitError('');
    setSubmitting(false);
  }, [open, user, departments]);

  function update(field, value) {
    setForm((previous) => ({ ...previous, [field]: value }));
    if (errors[field]) setErrors((previous) => ({ ...previous, [field]: '' }));
    if (submitError) setSubmitError('');
  }

  function validate() {
    const nextErrors = {};
    if (!form.name.trim()) nextErrors.name = '请输入姓名';
    if (!isEdit) {
      if (!/^[A-Za-z0-9_.-]{2,32}$/.test(form.username.trim())) {
        nextErrors.username = '账号需为 2–32 位字母、数字、下划线、点或短横线';
      }
    }
    if (!/^[A-Za-z0-9_.-]{2,32}$/.test(form.employee_no.trim())) {
      nextErrors.employee_no = '工号需为 2–32 位字母、数字、下划线、点或短横线';
    }
    if (form.role === 'employee' && !form.department_id) nextErrors.department_id = '普通员工必须归属一个部门';
    if (form.email.trim() && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(form.email.trim())) {
      nextErrors.email = '邮箱格式不正确';
    }
    if (!isEdit) {
      if (form.password.length < 8 || form.password.length > 64 || !/[A-Za-z]/.test(form.password) || !/\d/.test(form.password)) {
        nextErrors.password = '密码需为 8–64 位，且同时包含字母和数字';
      }
    }
    setErrors(nextErrors);
    return Object.keys(nextErrors).length === 0;
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setSubmitError('');
    if (!validate()) return;
    setSubmitting(true);
    try {
      const base = {
        name: form.name.trim(),
        employee_no: form.employee_no.trim(),
        department_id: form.department_id ? Number(form.department_id) : null,
        title: form.title.trim(),
        email: form.email.trim(),
        phone: form.phone.trim(),
      };
      if (isEdit) {
        await api(`/users/${user.id}`, { method: 'PUT', body: base });
        toast('员工信息已更新', 'success');
      } else {
        await api('/users', {
          method: 'POST',
          body: {
            ...base,
            username: form.username.trim(),
            role: form.role,
            password: form.password,
          },
        });
        toast('员工账号已创建，请将账号与初始密码告知本人', 'success');
      }
      onSaved?.();
      onClose();
    } catch (err) {
      setSubmitError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={isEdit ? '编辑员工信息' : '新增员工账号'}
      subtitle={isEdit ? '更新员工的基本资料与部门归属。' : '账号由管理员统一创建，创建后员工即可使用初始密码登录。'}
      size="lg"
      closeDisabled={submitting}
      footer={
        <>
          <button type="button" className="btn btn-secondary" onClick={onClose} disabled={submitting}>
            取消
          </button>
          <button type="submit" form="user-form" className="btn btn-primary" disabled={submitting}>
            {submitting ? <Spinner size={16} /> : <UserCheck size={16} />}
            {submitting ? '正在保存…' : isEdit ? '保存修改' : '创建员工账号'}
          </button>
        </>
      }
    >
      <form id="user-form" className="user-form" onSubmit={handleSubmit} noValidate>
        {submitError && (
          <div className="form-alert" role="alert">
            {submitError}
          </div>
        )}
        <div className="form-two-cols">
          <Field label="姓名" htmlFor="user-name" required error={errors.name}>
            <input
              id="user-name"
              className="input"
              type="text"
              maxLength={50}
              placeholder="请输入员工真实姓名"
              value={form.name}
              onChange={(event) => update('name', event.target.value)}
              autoFocus
            />
          </Field>
          <Field
            label="登录账号"
            htmlFor="user-username"
            required={!isEdit}
            error={errors.username}
            hint={isEdit ? '登录账号创建后不可修改' : '2–32 位字母、数字、下划线、点或短横线'}
          >
            <input
              id="user-username"
              className="input"
              type="text"
              maxLength={32}
              autoComplete="off"
              disabled={isEdit}
              placeholder="例如：zhangwei"
              value={form.username}
              onChange={(event) => update('username', event.target.value)}
            />
          </Field>
        </div>
        <div className="form-two-cols">
          <Field label="工号" htmlFor="user-employee-no" required error={errors.employee_no}>
            <input
              id="user-employee-no"
              className="input"
              type="text"
              maxLength={32}
              placeholder="例如：A0012"
              value={form.employee_no}
              onChange={(event) => update('employee_no', event.target.value)}
            />
          </Field>
          <Field label="所属部门" htmlFor="user-department" required={form.role === 'employee'} error={errors.department_id}>
            <select
              id="user-department"
              className="select-control"
              value={form.department_id}
              onChange={(event) => update('department_id', event.target.value)}
            >
              {form.role === 'admin' && <option value="">不归属部门</option>}
              {!departments.length && <option value="">请先创建部门</option>}
              {departments.map((department) => (
                <option key={department.id} value={department.id}>
                  {department.name}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <div className="form-two-cols">
          <Field label="职位" htmlFor="user-title">
            <input
              id="user-title"
              className="input"
              type="text"
              maxLength={60}
              placeholder="例如：产品经理"
              value={form.title}
              onChange={(event) => update('title', event.target.value)}
            />
          </Field>
          <Field label="系统角色" htmlFor="user-role" required hint={isEdit ? '系统角色创建后不可修改' : '管理员拥有全局管理权限'}>
            <select
              id="user-role"
              className="select-control"
              value={form.role}
              disabled={isEdit}
              onChange={(event) => update('role', event.target.value)}
            >
              <option value="employee">普通员工</option>
              <option value="admin">系统管理员</option>
            </select>
          </Field>
        </div>
        <div className="form-two-cols">
          <Field label="邮箱" htmlFor="user-email" error={errors.email}>
            <div className="input-with-icon">
              <AtSign size={16} />
              <input
                id="user-email"
                className="input"
                type="email"
                maxLength={100}
                placeholder="name@company.com（选填）"
                value={form.email}
                onChange={(event) => update('email', event.target.value)}
              />
            </div>
          </Field>
          <Field label="联系电话" htmlFor="user-phone">
            <div className="input-with-icon">
              <Phone size={16} />
              <input
                id="user-phone"
                className="input"
                type="tel"
                maxLength={30}
                placeholder="选填"
                value={form.phone}
                onChange={(event) => update('phone', event.target.value)}
              />
            </div>
          </Field>
        </div>
        {!isEdit && (
          <Field
            label="初始密码"
            htmlFor="user-password"
            required
            error={errors.password}
            hint="8–64 位，必须同时包含字母和数字；请提醒员工首次登录后修改密码。"
          >
            <input
              id="user-password"
              className="input"
              type="text"
              maxLength={64}
              autoComplete="new-password"
              placeholder="例如：Welcome@2027"
              value={form.password}
              onChange={(event) => update('password', event.target.value)}
            />
          </Field>
        )}
      </form>
    </Modal>
  );
}

function ResetPasswordModal({ open, onClose, target, onDone }) {
  const { toast } = useToast();
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (open) {
      setPassword('');
      setConfirm('');
      setError('');
      setSubmitting(false);
    }
  }, [open]);

  async function handleSubmit(event) {
    event.preventDefault();
    setError('');
    if (password.length < 8 || password.length > 64 || !/[A-Za-z]/.test(password) || !/\d/.test(password)) {
      setError('新密码需为 8–64 位，且同时包含字母和数字');
      return;
    }
    if (password !== confirm) {
      setError('两次输入的新密码不一致');
      return;
    }
    setSubmitting(true);
    try {
      await api(`/users/${target.id}/reset-password`, {
        method: 'POST',
        body: { new_password: password },
      });
      toast(`已重置 ${target.name} 的登录密码`, 'success');
      onDone?.();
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
      title="重置登录密码"
      subtitle={target ? `为 ${target.name}（${target.username}）设置新的登录密码` : ''}
      size="sm"
      closeDisabled={submitting}
      footer={
        <>
          <button type="button" className="btn btn-secondary" onClick={onClose} disabled={submitting}>
            取消
          </button>
          <button type="submit" form="reset-password-form" className="btn btn-primary" disabled={submitting}>
            {submitting ? <Spinner size={16} /> : <KeyRound size={16} />} 确认重置
          </button>
        </>
      }
    >
      <form id="reset-password-form" className="reset-password-form" onSubmit={handleSubmit} noValidate>
        {error && (
          <div className="form-alert" role="alert">
            {error}
          </div>
        )}
        <Field label="新密码" htmlFor="reset-password" required hint="8–64 位，需同时包含字母和数字。">
          <input
            id="reset-password"
            className="input"
            type="text"
            maxLength={64}
            autoComplete="new-password"
            placeholder="请输入新密码"
            value={password}
            onChange={(event) => {
              setPassword(event.target.value);
              setError('');
            }}
            autoFocus
          />
        </Field>
        <Field label="确认新密码" htmlFor="reset-password-confirm" required>
          <input
            id="reset-password-confirm"
            className="input"
            type="text"
            maxLength={64}
            autoComplete="new-password"
            placeholder="请再次输入新密码"
            value={confirm}
            onChange={(event) => {
              setConfirm(event.target.value);
              setError('');
            }}
          />
        </Field>
        <div className="form-inline-alert">
          <Info size={16} /> 密码重置后，该账号当前所有登录会话会立即失效，需要使用新密码重新登录。
        </div>
      </form>
    </Modal>
  );
}

function DepartmentFormModal({ open, onClose, department, onSaved }) {
  const { toast } = useToast();
  const isEdit = Boolean(department);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [error, setError] = useState('');
  const [fieldError, setFieldError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!open) return;
    setName(department?.name || '');
    setDescription(department?.description || '');
    setError('');
    setFieldError('');
    setSubmitting(false);
  }, [open, department]);

  async function handleSubmit(event) {
    event.preventDefault();
    setError('');
    if (!name.trim()) {
      setFieldError('请输入部门名称');
      return;
    }
    if (name.trim().length > 50) {
      setFieldError('部门名称不能超过 50 个字符');
      return;
    }
    setFieldError('');
    setSubmitting(true);
    try {
      await api(isEdit ? `/departments/${department.id}` : '/departments', {
        method: isEdit ? 'PUT' : 'POST',
        body: { name: name.trim(), description: description.trim() },
      });
      toast(isEdit ? '部门信息已更新' : '部门已添加', 'success');
      onSaved?.();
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
      title={isEdit ? '编辑部门信息' : '新增部门'}
      subtitle={isEdit ? '更新部门名称与职责描述。' : '部门是员工归属和按部门邀请的基础。'}
      closeDisabled={submitting}
      footer={
        <>
          <button type="button" className="btn btn-secondary" onClick={onClose} disabled={submitting}>
            取消
          </button>
          <button type="submit" form="department-form" className="btn btn-primary" disabled={submitting}>
            {submitting ? <Spinner size={16} /> : <Building2 size={16} />}
            {submitting ? '正在保存…' : isEdit ? '保存修改' : '添加部门'}
          </button>
        </>
      }
    >
      <form id="department-form" className="department-form" onSubmit={handleSubmit} noValidate>
        {error && (
          <div className="form-alert" role="alert">
            {error}
          </div>
        )}
        <Field label="部门名称" htmlFor="department-name" required error={fieldError}>
          <input
            id="department-name"
            className="input"
            type="text"
            maxLength={50}
            placeholder="例如：产品研发部"
            value={name}
            onChange={(event) => {
              setName(event.target.value);
              setFieldError('');
              setError('');
            }}
            autoFocus
          />
        </Field>
        <Field label="部门职责描述" htmlFor="department-description" hint="简要说明部门职责，便于员工了解组织分工。">
          <textarea
            id="department-description"
            className="textarea"
            rows={4}
            maxLength={500}
            placeholder="例如：负责产品规划、研发与交付，持续打磨企业级产品体验。"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </Field>
      </form>
    </Modal>
  );
}

export default function OrganizationPage() {
  const { user: currentUser } = useAuth();
  const { toast } = useToast();
  const [tab, setTab] = useState('employees');
  const [users, setUsers] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [keyword, setKeyword] = useState('');
  const [deptFilter, setDeptFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  const [userFormOpen, setUserFormOpen] = useState(false);
  const [editingUser, setEditingUser] = useState(null);
  const [departmentFormOpen, setDepartmentFormOpen] = useState(false);
  const [editingDepartment, setEditingDepartment] = useState(null);
  const [resetTarget, setResetTarget] = useState(null);
  const [statusTarget, setStatusTarget] = useState(null);
  const [statusBusy, setStatusBusy] = useState(false);

  const loadAll = useCallback(async () => {
    try {
      const [userRes, deptRes] = await Promise.all([
        api('/users', { params: { include_inactive: 1 } }),
        api('/departments'),
      ]);
      setUsers(userRes.items || []);
      setDepartments(deptRes.items || []);
      setError('');
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const filteredUsers = useMemo(() => {
    const term = keyword.trim().toLowerCase();
    return users.filter((person) => {
      if (deptFilter && String(person.department_id) !== String(deptFilter)) return false;
      if (statusFilter === '1' && !person.is_active) return false;
      if (statusFilter === '0' && person.is_active) return false;
      if (!term) return true;
      return [person.name, person.username, person.employee_no, person.title, person.email, person.department_name]
        .filter(Boolean)
        .some((text) => String(text).toLowerCase().includes(term));
    });
  }, [users, keyword, deptFilter, statusFilter]);

  const stats = useMemo(
    () => ({
      total: users.length,
      active: users.filter((person) => person.is_active).length,
      inactive: users.filter((person) => !person.is_active).length,
      departments: departments.length,
    }),
    [users, departments],
  );

  const hasUserFilters = Boolean(keyword.trim() || deptFilter || statusFilter);

  function resetUserFilters() {
    setKeyword('');
    setDeptFilter('');
    setStatusFilter('');
  }

  function openCreateUser() {
    setEditingUser(null);
    setUserFormOpen(true);
  }

  function openEditUser(person) {
    setEditingUser(person);
    setUserFormOpen(true);
  }

  function openCreateDepartment() {
    setEditingDepartment(null);
    setDepartmentFormOpen(true);
  }

  function openEditDepartment(department) {
    setEditingDepartment(department);
    setDepartmentFormOpen(true);
  }

  function viewDepartmentEmployees(department) {
    setKeyword('');
    setStatusFilter('');
    setDeptFilter(String(department.id));
    setTab('employees');
  }

  async function confirmStatusChange() {
    if (!statusTarget) return;
    setStatusBusy(true);
    try {
      const result = await api(`/users/${statusTarget.id}/status`, {
        method: 'PATCH',
        body: { is_active: !statusTarget.is_active },
      });
      toast(result.is_active ? `已启用 ${result.name} 的账号` : `已停用 ${result.name} 的账号`, 'success');
      setStatusTarget(null);
      await loadAll();
    } catch (err) {
      toast(errorMessage(err), 'error');
    } finally {
      setStatusBusy(false);
    }
  }

  if (error && users.length === 0 && departments.length === 0) {
    return (
      <div className="page-stack">
        <PageHeader eyebrow="ORGANIZATION" title="组织与员工" subtitle="管理企业部门、员工账号与系统角色。" />
        <div className="panel">
          <ErrorBlock message={error} onRetry={() => { setLoading(true); loadAll(); }} />
        </div>
      </div>
    );
  }

  return (
    <div className="page-stack organization-page">
      <PageHeader
        eyebrow="ORGANIZATION"
        title="组织与员工"
        subtitle="统一管理企业部门架构与员工账号，通过角色权限控制保障系统安全。"
        actions={
          tab === 'employees' ? (
            <button type="button" className="btn btn-primary" onClick={openCreateUser}>
              <UserPlus size={18} /> 新增员工
            </button>
          ) : (
            <button type="button" className="btn btn-primary" onClick={openCreateDepartment}>
              <Plus size={18} /> 新增部门
            </button>
          )
        }
      />

      <div className="org-stats-grid">
        <div className="org-stat-card">
          <span className="org-stat-icon org-stat-teal">
            <UsersRound size={20} />
          </span>
          <div>
            <strong>{stats.total}</strong>
            <span>系统账号</span>
          </div>
          <small>含管理员与普通员工</small>
        </div>
        <div className="org-stat-card">
          <span className="org-stat-icon org-stat-green">
            <UserCheck size={20} />
          </span>
          <div>
            <strong>{stats.active}</strong>
            <span>启用中账号</span>
          </div>
          <small>可正常登录与使用系统</small>
        </div>
        <div className="org-stat-card">
          <span className="org-stat-icon org-stat-sand">
            <UserX size={20} />
          </span>
          <div>
            <strong>{stats.inactive}</strong>
            <span>已停用账号</span>
          </div>
          <small>保留历史记录但禁止登录</small>
        </div>
        <div className="org-stat-card">
          <span className="org-stat-icon org-stat-blue">
            <Building2 size={20} />
          </span>
          <div>
            <strong>{stats.departments}</strong>
            <span>企业部门</span>
          </div>
          <small>每位普通员工归属一个部门</small>
        </div>
      </div>

      <div className="org-toolbar panel">
        <div className="tab-bar" role="tablist" aria-label="组织管理模块">
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'employees'}
            className={`tab-button ${tab === 'employees' ? 'tab-button-active' : ''}`}
            onClick={() => setTab('employees')}
          >
            <UsersRound size={16} /> 员工管理
            <span className="tab-count">{users.length}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'departments'}
            className={`tab-button ${tab === 'departments' ? 'tab-button-active' : ''}`}
            onClick={() => setTab('departments')}
          >
            <Building2 size={16} /> 部门管理
            <span className="tab-count">{departments.length}</span>
          </button>
        </div>
        {tab === 'employees' && (
          <div className="org-filters">
            <SearchInput
              value={keyword}
              onChange={setKeyword}
              placeholder="搜索姓名、账号、工号或职位"
            />
            <select
              className="select-control"
              aria-label="按部门筛选"
              value={deptFilter}
              onChange={(event) => setDeptFilter(event.target.value)}
            >
              <option value="">全部部门</option>
              {departments.map((department) => (
                <option key={department.id} value={department.id}>
                  {department.name}
                </option>
              ))}
            </select>
            <select
              className="select-control"
              aria-label="按账号状态筛选"
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
            >
              <option value="">全部状态</option>
              <option value="1">启用中</option>
              <option value="0">已停用</option>
            </select>
            {hasUserFilters && (
              <button type="button" className="btn btn-ghost btn-sm" onClick={resetUserFilters}>
                <RotateCcw size={15} /> 重置
              </button>
            )}
          </div>
        )}
      </div>

      {loading ? (
        <div className="panel loading-block">
          <Spinner size={22} /> 正在加载组织数据…
        </div>
      ) : tab === 'employees' ? (
        <section className="panel table-panel">
          <div className="table-panel-heading">
            <div>
              <h3>员工账号</h3>
              <p>{hasUserFilters ? `筛选出 ${filteredUsers.length} 个账号` : `共 ${users.length} 个账号，其中 ${stats.inactive} 个已停用`}</p>
            </div>
          </div>
          {filteredUsers.length === 0 ? (
            <EmptyState
              icon={UsersRound}
              title="没有找到符合条件的员工"
              description="请调整搜索关键词或筛选条件后重试。"
              action={
                <button type="button" className="btn btn-secondary btn-sm" onClick={resetUserFilters}>
                  <RotateCcw size={15} /> 重置筛选
                </button>
              }
            />
          ) : (
            <div className="admin-table-wrap">
              <table className="admin-table user-table">
                <thead>
                  <tr>
                    <th>员工</th>
                    <th>工号</th>
                    <th>部门 / 职位</th>
                    <th>联系方式</th>
                    <th>角色</th>
                    <th>账号状态</th>
                    <th className="align-right">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredUsers.map((person) => {
                    const isSelf = person.id === currentUser.id;
                    return (
                      <tr key={person.id} className={!person.is_active ? 'row-inactive' : ''}>
                        <td>
                          <div className="participant-person">
                            <Avatar name={person.name} size="sm" />
                            <div>
                              <strong>
                                {person.name}
                                {isSelf && <em className="me-tag">当前登录</em>}
                              </strong>
                              <small>@{person.username}</small>
                            </div>
                          </div>
                        </td>
                        <td><code className="employee-no">{person.employee_no}</code></td>
                        <td>
                          <div className="dept-title-cell">
                            <strong>{person.department_name || '未分配部门'}</strong>
                            <small>{person.title || '未填写职位'}</small>
                          </div>
                        </td>
                        <td>
                          <div className="contact-cell">
                            <span>{person.email || '未填写邮箱'}</span>
                            <small>{person.phone || '未填写电话'}</small>
                          </div>
                        </td>
                        <td>
                          <Badge tone={person.role === 'admin' ? 'teal' : 'slate'}>
                            {person.role === 'admin' && <ShieldCheck size={13} />}
                            {roleLabel(person.role)}
                          </Badge>
                        </td>
                        <td>
                          <button
                            type="button"
                            className={`status-switch ${person.is_active ? 'status-switch-on' : ''}`}
                            onClick={() => setStatusTarget(person)}
                            disabled={isSelf && person.is_active}
                            title={isSelf && person.is_active ? '不能停用当前登录的管理员账号' : person.is_active ? '点击停用账号' : '点击启用账号'}
                            aria-label={`${person.name}：${person.is_active ? '已启用，点击停用' : '已停用，点击启用'}`}
                          >
                            <span className="status-switch-track">
                              <span className="status-switch-thumb" />
                            </span>
                            <span>{person.is_active ? '启用中' : '已停用'}</span>
                          </button>
                        </td>
                        <td className="align-right">
                          <div className="table-actions">
                            <button type="button" className="btn btn-ghost btn-xs" onClick={() => openEditUser(person)}>
                              <Pencil size={14} /> 编辑
                            </button>
                            <button type="button" className="btn btn-ghost btn-xs" onClick={() => setResetTarget(person)}>
                              <KeyRound size={14} /> 重置密码
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : (
        <section className="departments-section">
          <div className="list-summary-row">
            <span>
              共 <strong>{departments.length}</strong> 个部门 · 一名普通员工只归属于一个部门
            </span>
          </div>
          {departments.length === 0 ? (
            <div className="panel">
              <EmptyState
                icon={Building2}
                title="还没有部门"
                description="先创建企业部门，再将员工账号归属到对应部门。"
                action={
                  <button type="button" className="btn btn-primary btn-sm" onClick={openCreateDepartment}>
                    <Plus size={16} /> 新增部门
                  </button>
                }
              />
            </div>
          ) : (
            <div className="department-grid">
              {departments.map((department, index) => (
                <article className="panel department-card" key={department.id}>
                  <div className="department-card-top">
                    <span className={`department-mark dept-mark-${(index % 4) + 1}`}>
                      <Building2 size={22} />
                    </span>
                    <button
                      type="button"
                      className="btn btn-ghost btn-xs"
                      onClick={() => openEditDepartment(department)}
                    >
                      <Pencil size={14} /> 编辑
                    </button>
                  </div>
                  <h3>{department.name}</h3>
                  <p>{department.description || '暂未填写部门职责描述。'}</p>
                  <div className="department-card-footer">
                    <button
                      type="button"
                      className="department-member-count"
                      onClick={() => viewDepartmentEmployees(department)}
                    >
                      <UsersRound size={17} />
                      <span>
                        <strong>{department.employee_count}</strong> 名在岗成员
                      </span>
                      <em>查看员工 →</em>
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      )}

      <UserFormModal
        open={userFormOpen}
        onClose={() => setUserFormOpen(false)}
        user={editingUser}
        departments={departments}
        onSaved={loadAll}
      />
      <ResetPasswordModal
        open={Boolean(resetTarget)}
        onClose={() => setResetTarget(null)}
        target={resetTarget}
        onDone={loadAll}
      />
      <DepartmentFormModal
        open={departmentFormOpen}
        onClose={() => setDepartmentFormOpen(false)}
        department={editingDepartment}
        onSaved={loadAll}
      />
      <ConfirmDialog
        open={Boolean(statusTarget)}
        title={
          statusTarget?.is_active
            ? `停用「${statusTarget?.name}」的账号？`
            : `重新启用「${statusTarget?.name}」的账号？`
        }
        description={
          statusTarget?.is_active
            ? '停用后，该员工将无法登录系统，现有登录会话会立即失效；其历史会议、邀请与签到记录将完整保留。'
            : '启用后，该员工可以使用原有账号密码重新登录系统。'
        }
        confirmLabel={statusTarget?.is_active ? '确认停用' : '确认启用'}
        danger={Boolean(statusTarget?.is_active)}
        loading={statusBusy}
        onClose={() => !statusBusy && setStatusTarget(null)}
        onConfirm={confirmStatusChange}
      />
    </div>
  );
}

function Info({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="10" />
      <path d="M12 16v-4" />
      <path d="M12 8h.01" />
    </svg>
  );
}
