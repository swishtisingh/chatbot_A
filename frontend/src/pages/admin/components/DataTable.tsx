import React, { useMemo, useState, useEffect } from "react";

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
  disableSorting = false,
}) {
  const [sort, setSort] = useState(initialSort);
  const [pageSize, setPageSize] = useState(defaultPageSize);
  const [internalPage, setInternalPage] = useState(1);
  const [isMobile, setIsMobile] = useState(false);
  const [maxVisiblePages, setMaxVisiblePages] = useState(5);
  const page = typeof controlledPage === 'number' ? controlledPage : internalPage;
  const setPage = setControlledPage || setInternalPage;

  useEffect(() => {
    const updateResponsive = () => {
      const width = window.innerWidth;
      setIsMobile(width < 640);
      // Calculate max visible pages based on screen size
      if (width < 640) {
        setMaxVisiblePages(3); // Mobile
      } else if (width < 768) {
        setMaxVisiblePages(4); // Small tablet
      } else {
        setMaxVisiblePages(5); // Tablet and desktop
      }
    };
    updateResponsive();
    window.addEventListener('resize', updateResponsive);
    return () => window.removeEventListener('resize', updateResponsive);
  }, []);

  const sortedRows = useMemo(() => {
    if (disableSorting || !sort.key) return rows;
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
  }, [rows, columns, sort, disableSorting]);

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
                  className={`px-3 sm:px-4 md:px-6 py-3 sm:py-3 md:py-4 text-left text-xs sm:text-xs md:text-sm font-semibold text-slate-800 ${col.width || ""} ${col.align || ""} ${disableSorting ? "" : "cursor-pointer"} select-none whitespace-nowrap`}
                  onClick={disableSorting ? undefined : () => requestSort(col.key)}
                >
                  <div className="inline-flex items-center gap-1 sm:gap-2">
                    <span className="truncate">{col.header}</span>
                    {!disableSorting && sort.key === col.key && (
                      <span className="text-xs text-gray-500 flex-shrink-0">{sort.dir === "asc" ? "▲" : "▼"}</span>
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
                  <td key={col.key} className={`px-3 sm:px-4 md:px-6 py-3 sm:py-3 md:py-4 text-xs sm:text-xs md:text-sm text-slate-800 ${col.width || ""} ${col.align || ""}`}>
                    {col.render ? col.render(row) : String(row[col.key] ?? "")}
                  </td>
                ))}
              </tr>
            ))}
            {pageRows.length === 0 && (
              <tr>
                <td colSpan={columns.length} className="px-3 sm:px-4 md:px-6 py-8 sm:py-8 md:py-10 text-center text-xs sm:text-xs md:text-sm text-slate-500">
                  {noDataText}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* footer: export + sort summary + pagination */}
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-end px-2 sm:px-3 md:px-4 py-2 sm:py-2 md:py-3">
        <div className="flex items-center gap-1 sm:gap-1.5 md:gap-2 justify-center sm:justify-start overflow-x-auto pb-1">
          <button
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="h-8 w-8 sm:h-8 sm:w-8 md:h-9 md:w-9 grid place-items-center rounded-full border border-gray-200 text-slate-700 disabled:opacity-40 text-sm flex-shrink-0"
            disabled={page === 1}
            aria-label="Prev"
          >‹</button>

          {(() => {
            const maxVisible = maxVisiblePages;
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
                className={`h-8 w-8 sm:h-8 sm:w-8 md:h-9 md:w-9 grid place-items-center rounded-full border text-xs ${n === page ? "bg-[#083F4B] text-white border-[#083F4B]" : "border-gray-200 text-slate-700 hover:bg-gray-50"} flex-shrink-0`}
              >
                {n}
              </button>
            ));
          })()}

          <button
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            className="h-8 w-8 sm:h-8 sm:w-8 md:h-9 md:w-9 grid place-items-center rounded-full border border-gray-200 text-slate-700 disabled:opacity-40 text-sm flex-shrink-0"
            disabled={page === totalPages}
            aria-label="Next"
          >›</button>
        </div>
      </div>
    </div>
  );
}
