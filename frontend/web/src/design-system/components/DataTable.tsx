import type { ReactNode } from 'react';
import { cx } from './cx';

export interface TableColumn {
  key: string;
  label: string;
  align?: 'left' | 'right' | 'center';
}

export interface DataTableProps {
  columns: TableColumn[];
  rows: Array<{ key: string; cells: Record<string, ReactNode> }>;
  caption?: string;
  emptyText?: string;
  className?: string;
}

export function DataTable({ columns, rows, caption, emptyText = 'Nothing here yet.', className }: DataTableProps) {
  return (
    <div className={cx('ld-tablewrap', className)}>
      <table className="ld-table">
        {caption ? <caption className="ld-table__caption">{caption}</caption> : null}
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.key} scope="col" style={c.align ? { textAlign: c.align } : undefined}>
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key}>
              {columns.map((c) => (
                <td key={c.key} style={c.align ? { textAlign: c.align } : undefined}>
                  {row.cells[c.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length ? null : <p className="ld-table__none">{emptyText}</p>}
    </div>
  );
}
