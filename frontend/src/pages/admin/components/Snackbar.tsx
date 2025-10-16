import React, { useEffect } from "react";

type SnackbarProps = {
  open: boolean;
  message: string;
  variant?: "success" | "error" | "info";
  durationMs?: number;
  onClose: () => void;
};

const Snackbar: React.FC<SnackbarProps> = ({
  open,
  message,
  variant = "info",
  durationMs = 3000,
  onClose,
}) => {
  useEffect(() => {
    if (!open) return;
    const t = setTimeout(onClose, durationMs);
    return () => clearTimeout(t);
  }, [open, durationMs, onClose]);

  if (!open) return null;

  const accent: Record<string, string> = {
    success: "bg-emerald-500",
    error: "bg-red-500",
    info: "bg-slate-500",
  };
  const textColor: Record<string, string> = {
    success: "text-emerald-800",
    error: "text-red-800",
    info: "text-slate-800",
  };

  return (
    <div className="fixed bottom-6 right-6 z-[60]">
      <div
        className={`relative flex items-center gap-3 px-4 py-3 rounded-lg bg-white border border-gray-200 shadow-sm max-w-sm ${textColor[variant]}`}
        role="status"
        aria-live="polite"
      >
        <span className={`absolute left-0 top-0 bottom-0 w-1 rounded-l-lg ${accent[variant]}`}></span>
        <span className="text-sm">{message}</span>
      </div>
    </div>
  );
};

export default Snackbar;


