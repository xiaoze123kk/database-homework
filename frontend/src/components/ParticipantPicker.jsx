import { useEffect, useMemo, useState } from 'react';
import { Building2, Check, Search, UserCheck, UsersRound, X } from 'lucide-react';
import { SearchInput, Avatar, Modal, Spinner } from './ui';
import { cx } from '../utils';

export default function ParticipantPicker({
  open,
  onClose,
  onConfirm,
  users = [],
  departments = [],
  selectedIds = [],
  title = '选择参会人员',
  subtitle = '可指定员工，也可按部门批量邀请；同一员工不会重复加入。',
  confirmLabel = '完成选择',
}) {
  const [draft, setDraft] = useState(new Set());
  const [keyword, setKeyword] = useState('');
  const [activeDept, setActiveDept] = useState('all');

  useEffect(() => {
    if (open) {
      setDraft(new Set(selectedIds));
      setKeyword('');
      setActiveDept('all');
    }
    // 仅在打开弹窗时同步一次草稿，避免填写过程中被父组件刷新覆盖
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const userMap = useMemo(() => new Map(users.map((item) => [item.id, item])), [users]);
  const activeUsers = useMemo(() => users.filter((item) => item.is_active !== false), [users]);

  const deptCounts = useMemo(() => {
    const counts = new Map();
    activeUsers.forEach((item) => {
      if (item.department_id != null) counts.set(item.department_id, (counts.get(item.department_id) || 0) + 1);
    });
    return counts;
  }, [activeUsers]);

  const visibleUsers = useMemo(() => {
    const term = keyword.trim().toLowerCase();
    return activeUsers
      .filter((item) => activeDept === 'all' || item.department_id === activeDept)
      .filter((item) => {
        if (!term) return true;
        return [item.name, item.username, item.employee_no, item.title, item.department_name]
          .filter(Boolean)
          .some((text) => String(text).toLowerCase().includes(term));
      });
  }, [activeUsers, activeDept, keyword]);

  const selectedUsers = useMemo(
    () => Array.from(draft).map((id) => userMap.get(id)).filter(Boolean),
    [draft, userMap],
  );

  function toggle(user) {
    if (user.is_active === false && !draft.has(user.id)) return;
    setDraft((previous) => {
      const next = new Set(previous);
      if (next.has(user.id)) next.delete(user.id);
      else next.add(user.id);
      return next;
    });
  }

  function addVisibleDepartment() {
    const targets = (activeDept === 'all' ? activeUsers : activeUsers.filter((item) => item.department_id === activeDept)).filter(
      (item) => item.is_active !== false,
    );
    setDraft((previous) => {
      const next = new Set(previous);
      targets.forEach((item) => next.add(item.id));
      return next;
    });
  }

  function clearAll() {
    setDraft(new Set());
  }

  const activeDeptObj = departments.find((item) => item.id === activeDept);
  const activeTargetCount = activeDept === 'all' ? activeUsers.length : deptCounts.get(activeDept) || 0;
  const allIncluded = activeTargetCount > 0 && (activeDept === 'all' ? activeUsers : activeUsers.filter((item) => item.department_id === activeDept)).every((item) => draft.has(item.id));

  function handleConfirm() {
    onConfirm(Array.from(draft));
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      subtitle={subtitle}
      size="lg"
      className="picker-modal"
      footer={
        <>
          <div className="picker-footer-info">
            已选择 <strong>{draft.size}</strong> 人
            {draft.size > 0 && (
              <button type="button" className="link-button" onClick={clearAll}>
                清空
              </button>
            )}
          </div>
          <div className="picker-footer-actions">
            <button type="button" className="btn btn-secondary" onClick={onClose}>
              取消
            </button>
            <button type="button" className="btn btn-primary" onClick={handleConfirm}>
              <Check size={17} /> {confirmLabel}（{draft.size}）
            </button>
          </div>
        </>
      }
    >
      <div className="picker-layout">
        <aside className="picker-depts" aria-label="按部门筛选">
          <div className="picker-aside-title">
            <Building2 size={15} /> 部门
          </div>
          <button
            type="button"
            className={cx('picker-dept', activeDept === 'all' && 'picker-dept-active')}
            onClick={() => setActiveDept('all')}
          >
            <span className="picker-dept-name">
              <UsersRound size={16} /> 全部同事
            </span>
            <span className="picker-dept-count">{activeUsers.length}</span>
          </button>
          {departments.map((department) => (
            <button
              key={department.id}
              type="button"
              className={cx('picker-dept', activeDept === department.id && 'picker-dept-active')}
              onClick={() => setActiveDept(department.id)}
            >
              <span className="picker-dept-name">{department.name}</span>
              <span className="picker-dept-count">{deptCounts.get(department.id) || 0}</span>
            </button>
          ))}
          <div className="picker-dept-note">选择部门后，可一键将该部门的在岗员工加入参会名单。</div>
        </aside>

        <section className="picker-people" aria-label="员工列表">
          <div className="picker-tools">
            <SearchInput value={keyword} onChange={setKeyword} placeholder="搜索姓名、工号、职位…" />
            <button
              type="button"
              className={cx('btn btn-sm', allIncluded ? 'btn-soft-success' : 'btn-secondary')}
              onClick={addVisibleDepartment}
              disabled={activeTargetCount === 0 || allIncluded}
              title="按部门批量邀请"
            >
              {allIncluded ? <Check size={15} /> : <UserCheck size={15} />}
              {allIncluded ? '已全部加入' : activeDept === 'all' ? '全选全部同事' : `全选「${activeDeptObj?.name || ''}」`}
            </button>
          </div>
          <div className="picker-list">
            {visibleUsers.length === 0 ? (
              <div className="picker-empty">
                <Search size={22} />
                <span>没有找到匹配的员工</span>
              </div>
            ) : (
              visibleUsers.map((person) => {
                const checked = draft.has(person.id);
                return (
                  <button
                    type="button"
                    key={person.id}
                    className={cx('picker-person', checked && 'picker-person-checked')}
                    onClick={() => toggle(person)}
                    aria-pressed={checked}
                  >
                    <span className={cx('picker-check', checked && 'picker-check-on')}>
                      {checked && <Check size={14} strokeWidth={3} />}
                    </span>
                    <Avatar name={person.name} size="md" />
                    <span className="picker-person-copy">
                      <strong>
                        {person.name}
                        {person.role === 'admin' && <em>管理员</em>}
                      </strong>
                      <small>
                        {person.department_name || '未分配部门'} · {person.title || '未填写职位'}
                      </small>
                    </span>
                    <span className="picker-person-no">{person.employee_no}</span>
                  </button>
                );
              })
            )}
          </div>
        </section>
      </div>

      <div className="picker-selected">
        <div className="picker-selected-heading">
          <span>已选参会人</span>
          <small>共 {selectedUsers.length} 人，确认后会向未受邀的员工发送站内邀请通知</small>
        </div>
        {selectedUsers.length === 0 ? (
          <div className="picker-selected-empty">尚未选择参会人员，可从上方员工列表或按部门添加。</div>
        ) : (
          <div className="picker-chips">
            {selectedUsers.map((person) => (
              <span className={cx('picker-chip', person.is_active === false && 'picker-chip-inactive')} key={person.id}>
                {person.name}
                {person.is_active === false && <small>已停用</small>}
                <button type="button" onClick={() => toggle(person)} aria-label={`移除 ${person.name}`}>
                  <X size={13} />
                </button>
              </span>
            ))}
          </div>
        )}
      </div>
    </Modal>
  );
}
