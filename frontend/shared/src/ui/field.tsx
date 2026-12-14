import { forwardRef, useId, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react';
import { cn } from './cn';

const base = 'w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-blue-600';

/** A label tied to its control (accessibility): <Field label="E-mail"><Input/></Field> would not link, so controls take `label`. */
export function Field({ label, hint, children, htmlFor }: { label: string; hint?: string; children: ReactNode; htmlFor: string }) {
  return (
    <div>
      <label htmlFor={htmlFor} className="mb-1 block text-sm font-medium">{label}</label>
      {children}
      {hint && <p className="mt-1 text-xs text-slate-600">{hint}</p>}
    </div>
  );
}

type WithLabel<T> = T & { label: string; hint?: string };
export const TextInput = forwardRef<HTMLInputElement, WithLabel<InputHTMLAttributes<HTMLInputElement>>>(({ label, hint, className, id, ...p }, ref) => {
  const auto = useId(); const i = id ?? auto;
  return <Field label={label} hint={hint} htmlFor={i}><input ref={ref} id={i} className={cn(base, className)} {...p} /></Field>;
});
TextInput.displayName = 'TextInput';

export const TextArea = forwardRef<HTMLTextAreaElement, WithLabel<TextareaHTMLAttributes<HTMLTextAreaElement>>>(({ label, hint, className, id, ...p }, ref) => {
  const auto = useId(); const i = id ?? auto;
  return <Field label={label} hint={hint} htmlFor={i}><textarea ref={ref} id={i} className={cn(base, 'min-h-24', className)} {...p} /></Field>;
});
TextArea.displayName = 'TextArea';

export const Select = forwardRef<HTMLSelectElement, WithLabel<SelectHTMLAttributes<HTMLSelectElement>>>(({ label, hint, className, id, children, ...p }, ref) => {
  const auto = useId(); const i = id ?? auto;
  return <Field label={label} hint={hint} htmlFor={i}><select ref={ref} id={i} className={cn(base, className)} {...p}>{children}</select></Field>;
});
Select.displayName = 'Select';
