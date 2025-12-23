import React from "react";

type Option = { value: string; label: string };

interface CustomDropdownProps {
  open: boolean;
  options: Option[];
  onSelect: (value: string) => void;
  onClose: () => void;
  className?: string;
}

const CustomDropdown: React.FC<CustomDropdownProps> = ({ open, options, onSelect, onClose, className }) => {
  if (!open) return null;
  return (
    <div
      className={`absolute left-0 top-full mt-1 bg-white border border-gray-300 rounded-lg w-full max-h-40 overflow-y-auto z-10 shadow-md dropdownStylePnc ${className || ""}`}
      tabIndex={-1}
    >
      {options.map(opt => (
        <div
          key={opt.value}
          className="px-4 py-2 hover:bg-[#FFE0E0] cursor-pointer"
          onMouseDown={() => { onSelect(opt.value); onClose(); }}
        >
          {opt.label}
        </div>
      ))}
    </div>
  );
};

export default CustomDropdown;
