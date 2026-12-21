import type { HTMLAttributes } from 'react';
import { cn } from './cn';
export const Card = ({ className, ...p }: HTMLAttributes<HTMLDivElement>) =>
  <div className={cn('rounded-lg border border-slate-200 bg-white shadow-sm', className)} {...p} />;
export const CardHeader = ({ className, ...p }: HTMLAttributes<HTMLDivElement>) =>
  <div className={cn('border-b border-slate-200 px-4 py-3', className)} {...p} />;
export const CardBody = ({ className, ...p }: HTMLAttributes<HTMLDivElement>) =>
  <div className={cn('p-4', className)} {...p} />;
