import React from 'react';

export const LoadingState: React.FC<{ message?: string }> = ({ message = 'Loading organizational knowledge...' }) => (
  <div className="p-8 flex flex-col items-center justify-center space-y-4">
    <div className="w-10 h-10 border-4 border-brand-200 border-t-brand-600 rounded-full animate-spin"></div>
    <p className="text-sm text-slate-500 font-medium">{message}</p>
  </div>
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  actionText?: string;
  onAction?: () => void;
  icon?: React.ReactNode;
}> = ({ title, description, actionText, onAction, icon }) => (
  <div className="p-12 text-center bg-white rounded-xl border border-slate-200 max-w-md mx-auto my-6 shadow-sm">
    {icon && <div className="mb-4 inline-flex p-3 bg-slate-100 text-slate-600 rounded-full">{icon}</div>}
    <h4 className="text-base font-semibold text-slate-800 mb-1">{title}</h4>
    <p className="text-xs text-slate-500 leading-relaxed mb-6">{description}</p>
    {actionText && onAction && (
      <button
        onClick={onAction}
        className="px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white text-xs font-semibold rounded-lg shadow-sm transition-colors"
      >
        {actionText}
      </button>
    )}
  </div>
);
