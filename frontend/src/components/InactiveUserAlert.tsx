import React from 'react';
import { useTranslation } from '@/utils/translations';

interface InactiveUserAlertProps {
  onClose: () => void;
  selectedLanguage?: string;
}

const InactiveUserAlert: React.FC<InactiveUserAlertProps> = ({ onClose, selectedLanguage }) => {
  const { t } = useTranslation(selectedLanguage || 'English');

  return (
    <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-black bg-opacity-50">
      <div className="bg-white rounded-lg shadow-xl max-w-md w-full mx-4 p-6">
        <div className="text-center">
          <p className="text-lg text-gray-800 mb-6">
            {t('inactiveUser')}
          </p>
          <button
            onClick={onClose}
            className="px-8 py-2 bg-[#006F88] text-white rounded-lg hover:bg-[#005670] transition-colors"
          >
            OK
          </button>
        </div>
      </div>
    </div>
  );
};

export default InactiveUserAlert;
