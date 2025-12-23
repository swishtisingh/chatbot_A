import React from "react";
import { useTranslation } from "@/utils/translations";
import { useAdminLanguage } from "../../../contexts/AdminLanguageContext";

interface LoaderProps {
  message?: string;
  fullscreen?: boolean;
}

const Loader: React.FC<LoaderProps> = ({ message, fullscreen = true }) => {
  const { selectedLanguage } = useAdminLanguage();
  const { t } = useTranslation(selectedLanguage);

  const displayMessage = message || t("loading");
  if (fullscreen) {
    return (
      <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-black bg-opacity-40">
        <div className="flex flex-col items-center">
          <div className="animate-spin rounded-full h-16 w-16 border-t-4 border-b-4 border-[#0A5A5F]"></div>
          <span className="mt-6 text-lg text-white font-semibold">{displayMessage}</span>
        </div>
      </div>
    );
  }
  return (
    <div className="flex flex-col items-center justify-center py-8">
      <div className="animate-spin rounded-full h-16 w-16 border-t-4 border-b-4 border-[#0A5A5F]"></div>
      <span className="mt-6 text-lg text-[#0A5A5F] font-semibold">{displayMessage}</span>
    </div>
  );
};

export default Loader;
