import { cva, type VariantProps } from 'class-variance-authority';
import type { HTMLAttributes } from 'react';
import { cn } from './cn';

const badgeVariants = cva('inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold', {
  variants: {
    tone: {
      neutral: 'border-slate-300 bg-slate-100 text-slate-800',
      green: 'border-emerald-300 bg-emerald-100 text-emerald-900',
      blue: 'border-blue-300 bg-blue-100 text-blue-900',
      amber: 'border-amber-400 bg-amber-100 text-amber-900',
      red: 'border-red-300 bg-red-100 text-red-900',
    },
  },
  defaultVariants: { tone: 'neutral' },
});
export function Badge({ className, tone, ...p }: HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ tone }), className)} {...p} />;
}
