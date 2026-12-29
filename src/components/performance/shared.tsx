import React from 'react';
import { AlertCircle, AlertTriangle, CheckCircle2 } from 'lucide-react';

export function errorText(error: unknown): string {
    if (error instanceof Error) return error.message;
    if (typeof error === 'string') return error;
    return JSON.stringify(error) || '操作未完成';
}

export function numberText(value: number | null | undefined, decimals = 1): string {
    return typeof value === 'number' && Number.isFinite(value)
        ? value.toLocaleString('zh-CN', { minimumFractionDigits: decimals, maximumFractionDigits: decimals })
        : '未记录';
}

export function Notice({ children, tone = 'warning' }: {
    children: React.ReactNode;
    tone?: 'warning' | 'error' | 'success';
}) {
    const Icon = tone === 'error' ? AlertCircle : tone === 'success' ? CheckCircle2 : AlertTriangle;
    return <div className={`tn-notice tn-notice-${tone}`} role={tone === 'error' ? 'alert' : 'status'}>
        <Icon size={16} aria-hidden="true" />
        <div>{children}</div>
    </div>;
}

export function MessageList({ messages }: { messages: string[] }) {
    if (!messages.length) return null;
    return <ul className="tn-message-list">{messages.map((message, index) => <li key={`${index}-${message}`}>{message}</li>)}</ul>;
}
