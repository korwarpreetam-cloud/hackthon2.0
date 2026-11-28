import React from 'react';
import { UncertaintyStatus } from '../../types';
import { CheckCircle2, AlertTriangle, AlertCircle, HelpCircle, Clock, ShieldAlert, FileQuestion } from 'lucide-react';

interface Props {
  status?: UncertaintyStatus | string | null;
  className?: string;
  size?: 'sm' | 'md';
}

export const UncertaintyBadge: React.FC<Props> = ({ status, className = '', size = 'md' }) => {
  if (!status) return null;

  const sizeClasses = size === 'sm' ? 'px-2 py-0.5 text-xs' : 'px-2.5 py-1 text-xs';

  switch (status) {
    case 'CONFIDENTLY_SUPPORTED':
      return (
        <span className={`inline-flex items-center gap-1.5 font-medium rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 ${sizeClasses} ${className}`}>
          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
          Confidently Supported
        </span>
      );
    case 'PARTIALLY_SUPPORTED':
      return (
        <span className={`inline-flex items-center gap-1.5 font-medium rounded-full bg-blue-50 text-blue-700 border border-blue-200 ${sizeClasses} ${className}`}>
          <CheckCircle2 className="w-3.5 h-3.5 text-blue-600" />
          Partially Supported
        </span>
      );
    case 'CONFLICTING_EVIDENCE':
      return (
        <span className={`inline-flex items-center gap-1.5 font-medium rounded-full bg-rose-50 text-rose-700 border border-rose-200 ${sizeClasses} ${className}`}>
          <AlertTriangle className="w-3.5 h-3.5 text-rose-600" />
          Conflicting Evidence
        </span>
      );
    case 'INSUFFICIENT_EVIDENCE':
      return (
        <span className={`inline-flex items-center gap-1.5 font-medium rounded-full bg-amber-50 text-amber-700 border border-amber-200 ${sizeClasses} ${className}`}>
          <FileQuestion className="w-3.5 h-3.5 text-amber-600" />
          Insufficient Evidence
        </span>
      );
    case 'REQUIRES_HUMAN_REVIEW':
      return (
        <span className={`inline-flex items-center gap-1.5 font-medium rounded-full bg-purple-50 text-purple-700 border border-purple-200 ${sizeClasses} ${className}`}>
          <AlertCircle className="w-3.5 h-3.5 text-purple-600" />
          Requires Review
        </span>
      );
    case 'STALE_EVIDENCE':
      return (
        <span className={`inline-flex items-center gap-1.5 font-medium rounded-full bg-slate-100 text-slate-700 border border-slate-300 ${sizeClasses} ${className}`}>
          <Clock className="w-3.5 h-3.5 text-slate-500" />
          Stale Evidence
        </span>
      );
    case 'UNAUTHORIZED_QUERY':
      return (
        <span className={`inline-flex items-center gap-1.5 font-medium rounded-full bg-red-50 text-red-700 border border-red-200 ${sizeClasses} ${className}`}>
          <ShieldAlert className="w-3.5 h-3.5 text-red-600" />
          Restricted
        </span>
      );
    default:
      return (
        <span className={`inline-flex items-center gap-1.5 font-medium rounded-full bg-slate-50 text-slate-600 border border-slate-200 ${sizeClasses} ${className}`}>
          <HelpCircle className="w-3.5 h-3.5 text-slate-400" />
          {status}
        </span>
      );
  }
};
