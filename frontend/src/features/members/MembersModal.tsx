import React, { useState } from "react";
import {
  AlertDialog,
  AlertDialogTrigger,
  AlertDialogContent,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogAction,
  AlertDialogCancel,
} from "@/components/ui/alert-dialog";
import { X } from "lucide-react";

type Props = {
  trigger?: React.ReactNode;
  onAdd?: (name: string, email: string, role: string) => void;
};

export default function MembersModal({ trigger, onAdd }: Props) {
  const [nameError, setNameError] = useState("");
  const [emailError, setEmailError] = useState("");
  const [roleError, setRoleError] = useState("");
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("");
  const [roleDropdownOpen, setRoleDropdownOpen] = useState(false);
  const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

  React.useEffect(() => {
    function handleClickOutside(e) {
      const dropdown = document.querySelector('.dropdownStylePnc');
      if (dropdown && !dropdown.contains(e.target)) {
        setRoleDropdownOpen(false);
      }
    }
    if (roleDropdownOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [roleDropdownOpen]);
  const handleAdd = () => {
    let valid = true;
    if (!name.trim()) {
      setNameError("Full name is required field.");
      valid = false;
    }
    if (!email.trim()) {
      setEmailError("Email ID is required field.");
      valid = false;
    } else if (!emailRegex.test(email.trim())) {
      setEmailError("Please enter a valid email address.");
      valid = false;
    }
    if (!role) {
      setRoleError("Role is required field.");
      valid = false;
    }
    if (!valid) return;
    if (onAdd) onAdd(name.trim(), email.trim(), role);
    setName("");
    setEmail("");
    setRole("");
    setNameError("");
    setEmailError("");
    setRoleError("");
    setOpen(false);
  };

  return (
    <AlertDialog open={open} onOpenChange={setOpen}>
      {trigger ? <AlertDialogTrigger asChild>{trigger}</AlertDialogTrigger> : null}

      <AlertDialogContent className="max-w-3xl">
        <div className="flex items-start justify-between">
          <AlertDialogHeader className="text-left">
            <AlertDialogTitle className="text-xl">Add New Member</AlertDialogTitle>
          </AlertDialogHeader>

          <button
            aria-label="Close"
            className="rounded-full p-2 hover:bg-gray-100 text-muted-foreground"
            onClick={() =>{
              setOpen(false)
              setName("");
              setEmail("");
              setRole("");
              setNameError("");
              setEmailError("");
              setRoleError("");
            } }
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 mt-4">
          <label className="flex flex-col">
            <span className="text-sm text-gray-700 mb-2">Full Name</span>
            <input
              value={name}
              onChange={(e) => {
                setName(e.target.value);
                setNameError(e.target.value.trim() ? "" : "Full name is required field.");
              }}
              placeholder="Enter full name"
              className="rounded-md border border-gray-200 px-3 py-2 shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
            {nameError && <span className="text-red-600 text-xs mt-1">{nameError}</span>}
          </label>

          <label className="flex flex-col">
            <span className="text-sm text-gray-700 mb-2">Email ID</span>
            <input
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                if (!e.target.value.trim()) {
                  setEmailError("Email ID is required field.");
                } else if (!emailRegex.test(e.target.value.trim())) {
                  setEmailError("Please enter a valid email address.");
                } else {
                  setEmailError("");
                }
              }}
              placeholder="Enter email ID"
              className="rounded-md border border-gray-200 px-3 py-2 shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
            {emailError && <span className="text-red-600 text-xs mt-1">{emailError}</span>}
          </label>
        </div>
        <div className="relative mt-4">
          <label className="flex flex-col">
            <span className="text-sm text-gray-700 mb-2">Role</span>
            <button
              type="button"
              className="rounded-md border border-gray-200 px-3 py-2 shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500 text-left w-full bg-white"
              onClick={() => setRoleDropdownOpen(true)}
            >
              {role === "" ? "Select a role" : role === "member" ? "Member" : role === "admin" ? "Admin" : role === "super_admin" ? "Super Admin" : role}
            </button>
  {roleDropdownOpen && (
    <div
      className="absolute left-0 top-full mt-1 bg-white border border-gray-300 rounded-lg w-full max-h-40 overflow-y-auto z-10 shadow-md dropdownStylePnc"
      tabIndex={-1}
    >
      <div className="px-4 py-2 hover:bg-[#FFE0E0] cursor-pointer" onMouseDown={() => { setRole("member"); setRoleError(""); setRoleDropdownOpen(false); }}>Member</div>
      <div className="px-4 py-2 hover:bg-[#FFE0E0] cursor-pointer" onMouseDown={() => { setRole("admin"); setRoleError(""); setRoleDropdownOpen(false); }}>Admin</div>
      <div className="px-4 py-2 hover:bg-[#FFE0E0] cursor-pointer" onMouseDown={() => { setRole("super_admin"); setRoleError(""); setRoleDropdownOpen(false); }}>Super Admin Control</div>
    </div>
  )}
            {roleError && <span className="text-red-600 text-xs mt-1">{roleError}</span>}
          </label>
        </div>

        <AlertDialogFooter className="mt-6">
          <div className="w-full flex justify-center">
            <button
              type="button"
              onClick={handleAdd}
              className="bg-[#0A5A5F] text-white px-4 py-2 rounded-md hover:bg-[#087075]"
            >
              Add Member
            </button>
          </div>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
