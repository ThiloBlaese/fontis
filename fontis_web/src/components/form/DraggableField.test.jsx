import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, it, expect, vi } from 'vitest';
import DraggableField from './DraggableField';

const baseProps = {
    isSelected: false,
    onMouseDown: vi.fn(),
    onDragStart: vi.fn(),
    onResizeStart: vi.fn(),
    onUpdate: vi.fn(),
    onDelete: vi.fn(),
    onDuplicate: vi.fn(),
    onCopyPrevious: vi.fn(),
    canCopyPrevious: false,
    onBlur: vi.fn(),
    isDeleteMode: false,
    isMenuOpen: false,
    setIsMenuOpen: vi.fn(),
    isAdmin: true,
    spellCheckEnabled: false,
};

describe('DraggableField', () => {
    it('renders plain text containing pipe characters as textarea, not media viewer', () => {
        const html = renderToStaticMarkup(
            <DraggableField
                {...baseProps}
                field={{ id: 'f_note', label: 'Bemerkung', x: 0, y: 0, width: 288, height: 128 }}
                currentValue="Band 1 | S. 14 | Original"
            />
        );

        expect(html).toContain('<textarea');
        expect(html).toContain('Band 1 | S. 14 | Original');
        expect(html).not.toContain('/api/cloud/files/');
    });

    it('renders asset:-prefixed values in MediaFieldViewer', () => {
        const html = renderToStaticMarkup(
            <DraggableField
                {...baseProps}
                field={{ id: 'f_img', label: 'Digitalisat', x: 0, y: 0, width: 288, height: 128 }}
                currentValue="asset:file-uuid-1|image/jpeg|Ansicht_1912.jpg|"
            />
        );

        expect(html).toContain('/api/cloud/files/file-uuid-1');
        expect(html).toContain('Ansicht_1912.jpg');
        expect(html).not.toContain('<textarea');
    });

    it('detects special feature tooltips for compound Laufzeit, Signatur, and Schutzfrist labels', () => {
        const html = renderToStaticMarkup(
            <DraggableField
                {...baseProps}
                field={{ id: 'f_lz', label: 'Laufzeit (von-bis)', x: 0, y: 0 }}
                currentValue="1890–1910"
            />
        );
        expect(html).toContain('wird in der Suche berücksichtigt');

        const htmlSig = renderToStaticMarkup(
            <DraggableField
                {...baseProps}
                field={{ id: 'f_sig', label: 'Archivsignatur', x: 0, y: 0 }}
                currentValue="U-01"
            />
        );
        expect(htmlSig).toContain('wird automatisch hochgezählt');

        const htmlBlock = renderToStaticMarkup(
            <DraggableField
                {...baseProps}
                field={{ id: 'f_sperr', label: 'Schutzfrist', x: 0, y: 0 }}
                currentValue="31.12.2099"
            />
        );
        expect(htmlBlock).toContain('Sperrfrist aktiv');
    });
});
