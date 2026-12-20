import { cloneElement, isValidElement, useEffect, useId, useRef } from 'react';
import { createPortal } from 'react-dom';
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Inbox,
  LoaderCircle,
  Search,
  X,
} from 'lucide-react';
import { avatarColors, avatarText, cx } from '../utils';

// 记录最近一次落在弹窗之外的焦点元素，供 Modal 关闭后恢复焦点兜底使用。
let lastFocusOutsideModal = null;
if (typeof document !== 'undefined') {
  document.addEventListener(
    'focusin',
    (event) => {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      if (target.closest('.modal-overlay')) return;
      lastFocusOutsideModal = target;
    },
    true,
  );
}

export function Avatar({ name, size = 'md', className }) {
  const [bg, fg] = avatarColors(name || '');
  return (
    <span
      className={cx('avatar', `avatar-${size}`, className)}
      style={{ background: bg, color: fg }}
      title={name}
      aria-hidden="true"
    >
      {avatarText(name)}
    </span>
  );
}

export function AvatarStack({ people = [], max = 4, size = 'sm' }) {
  if (!people.length) return <span className="avatar-empty">暂无成员</span>;
  const visible = people.slice(0, max);
  return (
    <span className="avatar-stack" aria-label={`共 ${people.length} 位参会人`}>
      {visible.map((person) => (
        <Avatar key={person.user_id || person.id || person.name} name={person.name} size={size} />
      ))}
      {people.length > max && <span className={`avatar avatar-${size} avatar-more`}>+{people.length - max}</span>}
    </span>
  );
}

export function Badge({ tone = 'slate', children, dot = false, className }) {
  return (
    <span className={cx('badge', `tone-${tone}`, className)}>
      {dot && <span className="badge-dot" />}
      {children}
    </span>
  );
}

export function Spinner({ size = 18, className }) {
  return <LoaderCircle size={size} className={cx('spin', className)} aria-hidden="true" />;
}

export function LoadingBlock({ label = '正在加载…' }) {
  return (
    <div className="loading-block">
      <Spinner size={22} />
      <span>{label}</span>
    </div>
  );
}

export function ErrorBlock({ message = '加载失败', onRetry }) {
  return (
    <div className="error-block">
      <div className="empty-icon tone-red">
        <AlertTriangle size={22} />
      </div>
      <p>{message}</p>
      {onRetry && (
        <button type="button" className="btn btn-secondary btn-sm" onClick={onRetry}>
          重新加载
        </button>
      )}
    </div>
  );
}

export function EmptyState({ icon: Icon = Inbox, title = '暂无数据', description, action }) {
  return (
    <div className="empty-state">
      <div className="empty-icon">
        <Icon size={24} />
      </div>
      <h3>{title}</h3>
      {description && <p>{description}</p>}
      {action}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <header className="page-header">
      <div className="page-header-copy">
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {actions && <div className="page-header-actions">{actions}</div>}
    </header>
  );
}

export function Field({ label, htmlFor, required = false, hint, error, children, className }) {
  const autoId = useId();
  const errorId = error ? `field-error-${autoId.replace(/[^a-zA-Z0-9_-]/g, '')}` : undefined;
  let control = children;
  if (error && isValidElement(children)) {
    const describedBy = [children.props['aria-describedby'], errorId].filter(Boolean).join(' ');
    control = cloneElement(children, {
      'aria-invalid': 'true',
      'aria-describedby': describedBy,
    });
  }
  return (
    <div className={cx('field', error && 'field-has-error', className)}>
      {label && (
        <label htmlFor={htmlFor} className="field-label">
          {label}
          {required && <span className="field-required">*</span>}
        </label>
      )}
      {control}
      {error ? (
        <div className="field-error" id={errorId} role="alert">
          {error}
        </div>
      ) : hint ? (
        <div className="field-hint">{hint}</div>
      ) : null}
    </div>
  );
}

export function SearchInput({ value, onChange, placeholder = '搜索…', className, onClear }) {
  return (
    <div className={cx('search-box', className)}>
      <Search size={17} aria-hidden="true" />
      <input
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        aria-label={placeholder}
      />
      {value && (
        <button
          type="button"
          className="search-clear"
          onClick={() => (onClear ? onClear() : onChange(''))}
          aria-label="清空搜索"
        >
          <X size={14} />
        </button>
      )}
    </div>
  );
}

export function Modal({
  open,
  onClose,
  title,
  subtitle,
  children,
  footer,
  size = 'md',
  closeDisabled = false,
  className,
}) {
  const panelRef = useRef(null);
  const onCloseRef = useRef(onClose);
  const closeDisabledRef = useRef(closeDisabled);
  onCloseRef.current = onClose;
  closeDisabledRef.current = closeDisabled;

  useEffect(() => {
    if (!open) return undefined;
    const previousOverflow = document.body.style.overflow;
    const previouslyFocused = document.activeElement;
    document.body.style.overflow = 'hidden';
    const onKeyDown = (event) => {
      if (event.key === 'Escape' && !closeDisabledRef.current) onCloseRef.current?.();
      if (event.key === 'Tab' && panelRef.current) {
        const nodes = Array.from(
          panelRef.current.querySelectorAll(
            'a[href], button:not([disabled]), input:not([type="hidden"]):not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])',
          ),
        ).filter((node) => node.getClientRects().length > 0);
        if (!nodes.length) return;
        const first = nodes[0];
        const last = nodes[nodes.length - 1];
        const active = document.activeElement;
        if (event.shiftKey) {
          if (active === first || !panelRef.current.contains(active)) {
            event.preventDefault();
            last.focus();
          }
        } else if (active === last || !panelRef.current.contains(active)) {
          event.preventDefault();
          first.focus();
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    const timer = window.setTimeout(() => {
      if (!panelRef.current || panelRef.current.contains(document.activeElement)) return;
      // 优先聚焦表单控件；确认类弹窗没有输入框时，聚焦底部第一个按钮（通常为“取消”，更安全）
      const focusable =
        panelRef.current.querySelector(
          '.modal-body input:not([type="hidden"]):not([disabled]), .modal-body textarea:not([disabled]), .modal-body select:not([disabled])',
        ) ||
        panelRef.current.querySelector('.modal-footer button:not([disabled])') ||
        panelRef.current.querySelector('button:not([disabled])');
      focusable?.focus();
    }, 40);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener('keydown', onKeyDown);
      window.clearTimeout(timer);
      // 记录最近一次“弹窗外”的焦点作为兜底：部分浏览器在点击触发器后，effect 执行时
      // activeElement 已经变成 body。延迟到 DOM 移除后的下一拍再恢复，避免随弹窗被卸载。
      const fallback = lastFocusOutsideModal;
      const target =
        previouslyFocused instanceof HTMLElement &&
        previouslyFocused !== document.body &&
        previouslyFocused.isConnected
          ? previouslyFocused
          : fallback instanceof HTMLElement && fallback.isConnected
            ? fallback
            : null;
      if (target) {
        window.setTimeout(() => {
          if (target.isConnected) target.focus({ preventScroll: true });
        }, 0);
      }
    };
  }, [open]);

  if (!open) return null;
  return createPortal(
    <div
      className="modal-overlay"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !closeDisabled) onClose?.();
      }}
    >
      <div
        className={cx('modal-panel', `modal-${size}`, className)}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        ref={panelRef}
      >
        <div className="modal-header">
          <div>
            <h2>{title}</h2>
            {subtitle && <p>{subtitle}</p>}
          </div>
          <button
            type="button"
            className="icon-button modal-close"
            onClick={onClose}
            disabled={closeDisabled}
            aria-label="关闭"
          >
            <X size={19} />
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-footer">{footer}</div>}
      </div>
    </div>,
    document.body,
  );
}

export function ConfirmDialog({
  open,
  title,
  description,
  children,
  confirmLabel = '确认',
  cancelLabel = '取消',
  danger = false,
  loading = false,
  onConfirm,
  onClose,
}) {
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      size="sm"
      closeDisabled={loading}
      footer={
        <>
          <button type="button" className="btn btn-secondary" onClick={onClose} disabled={loading}>
            {cancelLabel}
          </button>
          <button
            type="button"
            className={cx('btn', danger ? 'btn-danger' : 'btn-primary')}
            onClick={onConfirm}
            disabled={loading}
          >
            {loading && <Spinner size={16} />}
            {confirmLabel}
          </button>
        </>
      }
    >
      {description && <p className="confirm-description">{description}</p>}
      {children}
    </Modal>
  );
}

export function Pagination({ page, totalPages, onChange }) {
  if (!totalPages || totalPages <= 1) return null;
  return (
    <nav className="pagination" aria-label="分页">
      <button
        type="button"
        className="btn btn-secondary btn-sm"
        disabled={page <= 1}
        onClick={() => onChange(page - 1)}
        aria-label="上一页"
      >
        <ChevronLeft size={16} /> 上一页
      </button>
      <span className="pagination-info">
        第 <strong>{page}</strong> / {totalPages} 页
      </span>
      <button
        type="button"
        className="btn btn-secondary btn-sm"
        disabled={page >= totalPages}
        onClick={() => onChange(page + 1)}
        aria-label="下一页"
      >
        下一页 <ChevronRight size={16} />
      </button>
    </nav>
  );
}
