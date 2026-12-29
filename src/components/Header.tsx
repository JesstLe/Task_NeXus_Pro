import React from 'react';

interface HeaderProps {
    cpuModel?: string;
}

export default function Header({ cpuModel }: HeaderProps) {
    return (
        <header className="tn-header">
            <div className="tn-brand-mark" aria-hidden="true">TN</div>
            <div className="tn-brand-copy">
                <span className="tn-brand-name">Task Nexus</span>
                <span className="tn-brand-product">永劫无间性能工作台</span>
            </div>
            {cpuModel && <span className="tn-header-hardware" title={cpuModel}>{cpuModel}</span>}
        </header>
    );
}
