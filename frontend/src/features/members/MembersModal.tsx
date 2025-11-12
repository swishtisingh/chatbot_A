import React, { useState } from "react";
import CustomDropdown from "../../pages/admin/components/CustomDropdown";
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
import { useTranslation } from "@/utils/translations";


type Props = {
  trigger?: React.ReactNode;
  onAdd?: (name: string, email: string, role: string) => Promise<void> | void;
  selectedLanguage?: string;
};

export default function MembersModal({ trigger, onAdd, selectedLanguage }: Props) {
  const { t } = useTranslation(selectedLanguage || 'English');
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
  const handleAdd = async () => {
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
    // Close the modal immediately after POST completes, while members refetch runs
    if (onAdd) {
      await Promise.resolve(onAdd(name.trim(), email.trim(), role));
    }
    setOpen(false);
    setName("");
    setEmail("");
    setRole("");
    setNameError("");
    setEmailError("");
    setRoleError("");
  };

  return (
    <AlertDialog open={open} onOpenChange={setOpen}>
      {trigger ? <AlertDialogTrigger asChild>{trigger}</AlertDialogTrigger> : null}

      <AlertDialogContent className="max-w-3xl">
        <div className="flex items-start justify-between">
          <AlertDialogHeader className="text-left">
            <AlertDialogTitle className="text-xl">{t('addNewMember')} </AlertDialogTitle>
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
            <span className="text-sm text-gray-700 mb-2"> {t('FullName')}  </span>
            <input
              value={name}
              onChange={(e) => {
                setName(e.target.value);
                setNameError(e.target.value.trim() ? "" : "Full name is required field.");
              }}
              placeholder= {t('Enterfullname')}
              className="rounded-md border border-gray-200 px-3 py-2 shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
            {nameError && <span className="text-red-600 text-xs mt-1">{nameError}</span>}
          </label>

          <label className="flex flex-col">
            <span className="text-sm text-gray-700 mb-2">{t('EmailID')} </span>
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
              placeholder= {t('EnteremailID')}
              className="rounded-md border border-gray-200 px-3 py-2 shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
            {emailError && <span className="text-red-600 text-xs mt-1">{emailError}</span>}
          </label>
        </div>
        <div className="relative mt-4">
          <label className="flex flex-col">
            <span className="text-sm text-gray-700 mb-2">{t('Role')} </span>
            <button
              type="button"
              className="rounded-md border border-gray-200 px-3 py-2 shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500 text-left w-full bg-white"
              onClick={() => setRoleDropdownOpen(true)}
            >
              {role === "" ? t('Selectarole') : role === "member" ? t('member') : role === "admin" ? t('admin') : role === "super_admin" ? t('superAdmin') : role}
            </button>
  <CustomDropdown
    open={roleDropdownOpen}
    options={[
      { value: "member", label: t('member') },
      { value: "admin", label: t('admin') },
      { value: "super_admin", label: t('superAdmin') },
    ]}
    onSelect={val => { setRole(val); setRoleError(""); }}
    onClose={() => setRoleDropdownOpen(false)}
  />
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
              {t('AddMember')}
            </button>
          </div>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
