import React from 'react';
import SafeNavLink, { useSafeNavigate } from './SafeNavLink';
import { Button } from '@/components/ui/button';
import HRLogo from '@/assets/hr_logo.svg';
import MenuToggle from '@/assets/Menu.svg';
import { LayoutGrid, Users, Star, MessageCirclePlus, FileQuestion } from 'lucide-react';
import { useTranslation } from '@/utils/translations';

type Props = {
  isExpanded: boolean;
  onToggle: () => void;
  isMobile?: boolean;
  selectedLanguage?: string;
  onLanguageChange?: (language: string) => void;
};

const AdminSidebar: React.FC<Props> = ({ isExpanded, onToggle, isMobile = false, selectedLanguage = "English", onLanguageChange }) => {
  // When on mobile, always render the expanded UI (overlay)
  const expanded = isMobile ? true : isExpanded;
  const { t } = useTranslation(selectedLanguage);
  const safeNavigate = useSafeNavigate();
  
  // Get user role to determine which nav items to show
  const userRole = sessionStorage.getItem('userRole');

  const baseClass = isMobile
    ? 'fixed left-0 top-0 h-full z-50 w-[18rem] border-r border-gray-200 bg-white'
    : `h-full border-r border-gray-200 flex-shrink-0 bg-white transition-all duration-300 ease-in-out ${expanded ? 'w-[18rem]' : 'w-20'}`;

  // Base navigation items available to all admin users
  const baseNav = [
    { to: '/admin/dashboard', label: t('dashboard'), icon: LayoutGrid },
    { to: '/admin/users', label: t('users'), icon: Users },
    { to: '/admin/conversations', label: t('conversations'), icon: MessageCirclePlus },
    { to: '/admin/members', label: t('members'), icon: Star  },
  ];

  // QNA Management - only for super_admin
  const qnaNavItem = { to: '/admin/qna', label: t('qnaManagement'), icon: FileQuestion };

  // Combine nav items based on role
  const nav = userRole === 'super_admin' 
    ? [...baseNav, qnaNavItem]
    : baseNav;

  function Item({ to, label, Icon, collapsed, onClickNav }) {
    return (
      <SafeNavLink
        to={to}
        className={({ isActive }) =>
          [
            'flex items-center rounded px-3 py-3 transition-colors',
            collapsed ? 'justify-center' : 'gap-3',
            // always include hover:bg-sidebar so hover shows the sidebar bg
            'hover:bg-sidebar-background',
            isActive ? 'bg-sidebar-background font-semibold text-[#0B2E33]' : 'text-gray-700',
          ].join(' ')
        }
        onClick={onClickNav}
      >
        <Icon className="w-5 h-5" />
        {!collapsed && <span className="text-sm">{label}</span>}
      </SafeNavLink>
    );
  }

  return (
    <aside className={baseClass}>
      {expanded ? (
        <div className="p-4 h-full flex flex-col">
          <div className="flex items-center gap-3 mb-4">
            <Button variant="ghost" size="icon" onClick={onToggle} className="hover:bg-gray-200">
              <img src={MenuToggle} alt="Menu" className="w-6 h-6" />
            </Button>
            {expanded && (
              <h1 className="text-l font-semibold text-[#006f88] whitespace-nowrap">{t('jinji')}</h1>
            )}
          </div>

          {expanded && (
            <div className="flex justify-left mb-4">
              <img
                src={HRLogo}
                alt="Admin"
                className="h-[42px] cursor-pointer hover:opacity-80 transition-opacity"
                onClick={() => safeNavigate('/en')}
              />
            </div>
          )}

          <nav className="flex-1 overflow-y-auto">
            <div className="space-y-1">
              {nav.map((n) => (
                <Item
                  key={n.to}
                  to={n.to}
                  label={n.label}
                  Icon={n.icon}
                  collapsed={!expanded}
                  onClickNav={isMobile ? onToggle : undefined}
                />
              ))}
            </div>
          </nav>

          {/* Language Toggle Buttons */}
          {expanded && onLanguageChange && (
            <div className="mt-4 pt-4 border-t border-gray-200">
              <div className="flex bg-gray-200 rounded-full p-1">
                <button
                  onClick={() => onLanguageChange("Japanese")}
                  className={`flex-1 py-2 px-4 text-sm font-medium rounded-full transition-all duration-200 ${
                    selectedLanguage === "Japanese"
                      ? "text-white shadow-sm"
                      : "text-gray-600 bg-transparent hover:bg-gray-300"
                  }`}
                  style={
                    selectedLanguage === "Japanese"
                      ? { backgroundColor: "#006F88" }
                      : {}
                  }
                >
                  {t("japanese")}
                </button>
                <button
                  onClick={() => onLanguageChange("English")}
                  className={`flex-1 py-2 px-4 text-sm font-medium rounded-full transition-all duration-200 ${
                    selectedLanguage === "English"
                      ? "text-white shadow-sm"
                      : "text-gray-600 bg-transparent hover:bg-gray-300"
                  }`}
                  style={
                    selectedLanguage === "English"
                      ? { backgroundColor: "#006F88" }
                      : {}
                  }
                >
                  {t("english")}
                </button>
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="h-full border-r border-gray-200 w-20 flex flex-col items-center py-4">
          <Button variant="ghost" size="icon" onClick={onToggle} className="mb-4 hover:bg-gray-200 w-8 h-8">
            <img src={MenuToggle} alt="Menu" className="w-6 h-6" />
          </Button>

          {/* collapsed view: intentionally no logo */}
          <nav className="flex-1 overflow-y-auto">
            <div className="space-y-1">
              {nav.map((n) => (
                <Item
                  key={n.to}
                  to={n.to}
                  label={n.label}
                  Icon={n.icon}
                  collapsed={!expanded}
                  onClickNav={isMobile ? onToggle : undefined}
                />
              ))}
            </div>
          </nav>
          {/* Language Toggle Buttons for collapsed state */}
          {onLanguageChange && (
            <div className="mt-auto mb-4">
              <div className="flex flex-col bg-gray-200 rounded-full p-1">
                <button
                  onClick={() => onLanguageChange("Japanese")}
                  className={`py-2 px-3 text-xs font-medium rounded-full transition-all duration-200 ${
                    selectedLanguage === "Japanese"
                      ? "text-white shadow-sm"
                      : "text-gray-600 bg-transparent hover:bg-gray-300"
                  }`}
                  style={{
                    lineHeight: "2rem",
                    ...(selectedLanguage === "Japanese"
                      ? { backgroundColor: "#006F88" }
                      : {}),
                  }}
                >
                  JP
                </button>
                <button
                  onClick={() => onLanguageChange("English")}
                  className={`py-2 px-3 text-xs font-medium rounded-full transition-all duration-200 ${
                    selectedLanguage === "English"
                      ? "text-white shadow-sm"
                      : "text-gray-600 bg-transparent hover:bg-gray-300"
                  }`}
                  style={{
                    lineHeight: "2rem",
                    ...(selectedLanguage === "English"
                      ? { backgroundColor: "#006F88" }
                      : {}),
                  }}
                >
                  EN
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </aside>
  );
};

export default AdminSidebar;
