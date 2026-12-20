import { useEffect, useMemo, useRef, useState } from 'react';
import { AlertCircle, ClipboardList, ListPlus, Plus, Save, Trash2 } from 'lucide-react';
import { api, errorMessage } from '../api';
import { useToast } from './Toast';
import { Field, Modal, Spinner } from './ui';

export default function MinutesModal({ open, onClose, onSaved, meeting, users = [] }) {
  const { toast } = useToast();
  const [content, setContent] = useState('');
  const [discussion, setDiscussion] = useState('');
  const [conclusions, setConclusions] = useState('');
  const [items, setItems] = useState([]);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const nextKey = useRef(1);
  const errorRef = useRef(null);

  const ownerOptions = useMemo(() => {
    const map = new Map(users.map((person) => [person.id, person]));
    (meeting?.minutes?.action_items || []).forEach((item) => {
      if (!map.has(item.owner_id)) {
        map.set(item.owner_id, {
          id: item.owner_id,
          name: item.owner_name,
          title: item.owner_title,
          department_name: item.owner_department,
          is_active: item.owner_is_active,
        });
      }
    });
    return Array.from(map.values()).sort((a, b) => {
      if (a.is_active === b.is_active) return 0;
      return a.is_active ? -1 : 1;
    });
  }, [users, meeting]);

  useEffect(() => {
    if (!open) return;
    const existing = meeting?.minutes;
    setContent(existing?.content || '');
    setDiscussion(existing?.discussion || '');
    setConclusions(existing?.conclusions || '');
    setItems(
      (existing?.action_items || []).map((item) => ({
        key: `existing-${item.id}`,
        content: item.content,
        owner_id: item.owner_id,
      })),
    );
    nextKey.current = 1;
    setError('');
    setSubmitting(false);
    // 仅在打开时加载草稿
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  useEffect(() => {
    if (!error) return;
    errorRef.current?.focus({ preventScroll: true });
    errorRef.current?.scrollIntoView({ block: 'nearest' });
  }, [error]);

  function addItem() {
    setItems((previous) => [...previous, { key: `new-${nextKey.current++}`, content: '', owner_id: '' }]);
  }

  function updateItem(key, patch) {
    setItems((previous) => previous.map((item) => (item.key === key ? { ...item, ...patch } : item)));
    if (error) setError('');
  }

  function removeItem(key) {
    setItems((previous) => previous.filter((item) => item.key !== key));
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError('');
    if (!content.trim()) {
      setError('请填写会议内容');
      return;
    }
    const actionItems = [];
    for (let index = 0; index < items.length; index += 1) {
      const item = items[index];
      const hasContent = item.content.trim();
      const hasOwner = item.owner_id !== '' && item.owner_id !== null && item.owner_id !== undefined;
      if (!hasContent && !hasOwner) continue;
      if (!hasContent) {
        setError(`第 ${index + 1} 条待办事项还没有填写内容`);
        return;
      }
      if (!hasOwner) {
        setError(`请为第 ${index + 1} 条待办事项选择责任人`);
        return;
      }
      actionItems.push({ content: hasContent, owner_id: Number(item.owner_id) });
    }
    setSubmitting(true);
    try {
      const saved = await api(`/meetings/${meeting.id}/minutes`, {
        method: 'PUT',
        body: {
          content: content.trim(),
          discussion: discussion.trim(),
          conclusions: conclusions.trim(),
          action_items: actionItems,
        },
      });
      toast(meeting.has_minutes ? '会议纪要已更新' : '会议纪要已发布', 'success');
      onSaved?.(saved);
      onClose?.();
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
      title={meeting?.has_minutes ? '编辑会议纪要' : '撰写会议纪要'}
      subtitle={`《${meeting?.title || ''}》 · 仅会议组织者可维护会议纪要`}
      size="lg"
      closeDisabled={submitting}
      footer={
        <>
          <button type="button" className="btn btn-secondary" onClick={onClose} disabled={submitting}>
            取消
          </button>
          <button type="submit" form="minutes-form" className="btn btn-primary" disabled={submitting}>
            {submitting ? <Spinner size={17} /> : <Save size={17} />}
            {submitting ? '正在保存…' : '保存会议纪要'}
          </button>
        </>
      }
    >
      <form id="minutes-form" className="minutes-form" onSubmit={handleSubmit} noValidate>
        {error && (
          <div className="form-alert" role="alert" tabIndex={-1} ref={errorRef}>
            <AlertCircle size={16} /> {error}
          </div>
        )}
        <div className="minutes-form-intro">
          <span className="minutes-form-icon">
            <ClipboardList size={20} />
          </span>
          <p>把讨论过程沉淀为清晰的结论与行动项，未参会但有权限的受邀人也可以查看。</p>
        </div>
        <Field label="会议内容" htmlFor="minutes-content" required hint="概括会议的主要议题与讨论内容。">
          <textarea
            id="minutes-content"
            className="textarea"
            rows={4}
            maxLength={20000}
            placeholder="本次会议主要讨论了什么？"
            value={content}
            onChange={(event) => setContent(event.target.value)}
            autoFocus
          />
        </Field>
        <div className="form-two-cols">
          <Field label="讨论事项" htmlFor="minutes-discussion" hint="建议分行填写各讨论要点。">
            <textarea
              id="minutes-discussion"
              className="textarea"
              rows={4}
              maxLength={20000}
              placeholder="讨论事项一&#10;讨论事项二"
              value={discussion}
              onChange={(event) => setDiscussion(event.target.value)}
            />
          </Field>
          <Field label="会议结论" htmlFor="minutes-conclusions" hint="记录已达成的共识与决策。">
            <textarea
              id="minutes-conclusions"
              className="textarea"
              rows={4}
              maxLength={20000}
              placeholder="会议最终达成了哪些结论？"
              value={conclusions}
              onChange={(event) => setConclusions(event.target.value)}
            />
          </Field>
        </div>

        <div className="action-edit-section">
          <div className="action-edit-heading">
            <div>
              <h4>后续待办事项</h4>
              <p>为每项待办指定责任人，方便会后跟进落实。</p>
            </div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={addItem}>
              <Plus size={15} /> 添加待办
            </button>
          </div>
          {items.length === 0 ? (
            <div className="action-edit-empty">
              <ListPlus size={21} />
              <span>暂未添加待办事项，点击「添加待办」记录需要跟进的事项。</span>
            </div>
          ) : (
            <div className="action-edit-list">
              {items.map((item, index) => (
                <div className="action-edit-row" key={item.key}>
                  <span className="action-edit-index">{String(index + 1).padStart(2, '0')}</span>
                  <input
                    type="text"
                    className="input"
                    maxLength={500}
                    placeholder="待办事项内容"
                    value={item.content}
                    onChange={(event) => updateItem(item.key, { content: event.target.value })}
                    aria-label={`第 ${index + 1} 条待办内容`}
                  />
                  <select
                    className="select-control"
                    value={item.owner_id}
                    onChange={(event) => updateItem(item.key, { owner_id: event.target.value })}
                    aria-label={`第 ${index + 1} 条待办责任人`}
                  >
                    <option value="">选择责任人</option>
                    {ownerOptions.map((owner) => (
                      <option value={owner.id} key={owner.id}>
                        {owner.name}
                        {owner.department_name ? ` · ${owner.department_name}` : ''}
                        {owner.is_active === false ? '（已停用）' : ''}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    className="icon-button action-edit-remove"
                    onClick={() => removeItem(item.key)}
                    aria-label={`删除第 ${index + 1} 条待办`}
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </form>
    </Modal>
  );
}
