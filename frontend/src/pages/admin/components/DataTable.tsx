import React, { useMemo, useState } from "react";

export default function DataTable({
  columns,
  rows,
  initialSort = { key: null, dir: "asc" },
  pageSizeOptions = [5, 10, 20],
  defaultPageSize = 6,
  onExport,
  page: controlledPage,
  setPage: setControlledPage,
  totalPages: controlledTotalPages,
  noDataText = "No data available",
}) {
  const [sort, setSort] = useState(initialSort);
  const [pageSize, setPageSize] = useState(defaultPageSize);
  const [internalPage, setInternalPage] = useState(1);
  const page = typeof controlledPage === 'number' ? controlledPage : internalPage;
  const setPage = setControlledPage || setInternalPage;

  const sortedRows = useMemo(() => {
    if (!sort.key) return rows;
    const col = columns.find(c => c.key === sort.key);
    const getVal = col?.sortValue || ((r) => r[sort.key]);
    const next = [...rows].sort((a, b) => {
      const va = getVal(a);
      const vb = getVal(b);
      if (va < vb) return sort.dir === "asc" ? -1 : 1;
      if (va > vb) return sort.dir === "asc" ? 1 : -1;
      return 0;
    });
    return next;
  }, [rows, columns, sort]);

  const totalPages = typeof controlledTotalPages === 'number' ? controlledTotalPages : Math.max(1, Math.ceil(sortedRows.length / pageSize));
  // If using controlled pagination (server-side), do not slice rows
  const pageRows = (typeof controlledPage === 'number' && typeof controlledTotalPages === 'number')
    ? sortedRows // show all rows for this page
    : sortedRows.slice((page - 1) * pageSize, (page - 1) * pageSize + pageSize);

  const requestSort = (key) => {
    setPage(1);
    setSort((prev) =>
      prev.key === key ? { key, dir: prev.dir === "asc" ? "desc" : "asc" } : { key, dir: "asc" }
    );
  };

  const exportCsv = () => {
    const headers = columns.map((c) => c.header);
    const plainRows = sortedRows.map((r) =>
      columns.map((c) => {
        const raw = typeof r[c.key] === "undefined" ? "" : r[c.key];
        return typeof raw === "string" ? raw.replace(/,/g, " ") : raw;
      })
    );
    const csv = [headers, ...plainRows].map((arr) => arr.join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "export.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="bg-white border border-gray-200 overflow-hidden">
      <div className="overflow-x-auto members-table" style={{ minHeight: '350px'}}>
        <table className="min-w-full border-spacing-0">
          <thead className="bg-[#F1FAFD]">
            <tr style={{  borderBottom: "1px solid #E7E7E7" }}>
              {columns.map((col) => (
                <th
                  key={col.key}
                  className={`px-6 py-4 text-left text-sm font-semibold text-slate-800 ${col.width || ""} ${col.align || ""} cursor-pointer select-none`}
                  onClick={() => requestSort(col.key)}
                >
                  <div className="inline-flex items-center gap-2">
                    {col.header}
                    {sort.key === col.key && (
                      <span className="text-xs text-gray-500">{sort.dir === "asc" ? "▲" : "▼"}</span>
                    )}
                  </div>
                </th>
              ))}
            </tr>
          </thead>

          <tbody>
            {pageRows.map((row, idx) => (
              <tr 
                key={row.id || idx} 
                className={`bg-white`} 
                style={{ borderTop: "1px solid #E7E7E7", borderBottom: "1px solid #E7E7E7" }}
              >
                {columns.map((col) => (
                  <td key={col.key} className={`px-6 py-4 text-sm text-slate-800 ${col.width || ""} ${col.align || ""}`}>
                    {col.render ? col.render(row) : String(row[col.key] ?? "")}
                  </td>
                ))}
              </tr>
            ))}
            {pageRows.length === 0 && (
              <tr>
                <td colSpan={columns.length} className="px-6 py-10 text-center text-slate-500">
                  {noDataText}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* footer: export + sort summary + pagination */}
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-end px-4 py-3">
        <div className="flex items-center gap-2">
          <button
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="h-9 w-9 grid place-items-center rounded-full border border-gray-200 text-slate-700 disabled:opacity-40"
            disabled={page === 1}
            aria-label="Prev"
          >‹</button>

          {(() => {
            const maxVisible = 5;
            const halfVisible = Math.floor(maxVisible / 2);
            
            let startPage = Math.max(1, page - halfVisible);
            let endPage = Math.min(totalPages, startPage + maxVisible - 1);
            
            // Adjust start if we're near the end
            if (endPage - startPage + 1 < maxVisible) {
              startPage = Math.max(1, endPage - maxVisible + 1);
            }
            
            const pages = [];
            for (let i = startPage; i <= endPage; i++) {
              pages.push(i);
            }
            
            return pages.map((n) => (
              <button
                key={n}
                onClick={() => setPage(n)}
                className={`h-9 w-9 grid place-items-center rounded-full border ${n === page ? "bg-[#083F4B] text-white border-[#083F4B]" : "border-gray-200 text-slate-700 hover:bg-gray-50"}`}
              >
                {n}
              </button>
            ));
          })()}

          <button
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            className="h-9 w-9 grid place-items-center rounded-full border border-gray-200 text-slate-700 disabled:opacity-40"
            disabled={page === totalPages}
            aria-label="Next"
          >›</button>
        </div>
      </div>
    </div>
  );
}
