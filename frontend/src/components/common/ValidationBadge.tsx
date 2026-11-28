import React from 'react';

interface Props {
  status?: string | null;
  className?: string;
  size?: 'sm' | 'md';
}

export const ValidationBadge: React.FC<Props> = ({ status, className = '', size = 'md' }) => {
  if (!status) return null;

  const sizeClasses = size === 'sm' ? 'px-2 py-0.5 text-xs' : 'px-2.5 py-0.5 text-xs';

  switch (status) {
    case 'SUPPORTED':
    case 'VERIFIED_EXACT':
      return (
        <span className={`inline-flex items-center font-medium rounded bg-emerald-50 text-emerald-700 border border-emerald-200 ${sizeClasses} ${className}`}>
          ● Verified
        </span>
      );
    case 'PARTIALLY_SUPPORTED':
    case 'NORMALIZED_MATCH':
      return (
        <span className={`inline-flex items-center font-medium rounded bg-blue-50 text-blue-700 border border-blue-200 ${sizeClasses} ${className}`}>
          ● Normalized
        </span>
      );
    case 'CONTRADICTED':
    case 'DISPUTED':
      return (
        <span className={`inline-flex items-center font-medium rounded bg-rose-50 text-rose-700 border border-rose-200 ${sizeClasses} ${className}`}>
          ● Contradicted
        </span>
      );
    case 'UNVERIFIED':
    case 'UNVERIFIABLE':
      return (
        <span className={`inline-flex items-center font-medium rounded bg-amber-50 text-amber-700 border border-amber-200 ${sizeClasses} ${className}`}>
          ● Unverified
        </span>
      );
    case 'SUPERSEDED':
    case 'TEMPORALLY_SUPERSEDED':
      return (
        <span className={`inline-flex items-center font-medium rounded bg-slate-100 text-slate-600 border border-slate-300 ${sizeClasses} ${className}`}>
          ● Superseded
        </span>
      );
    case 'REVERSED':
      return (
        <span className={`inline-flex items-center font-medium rounded bg-red-50 text-red-700 border border-red-200 ${sizeClasses} ${className}`}>
          ● Reversed
        </span>
      );
    default:
      return (
        <span className={`inline-flex items-center font-medium rounded bg-slate-50 text-slate-600 border border-slate-200 ${sizeClasses} ${className}`}>
          ● {status}
        </span>
      );
  }
};
