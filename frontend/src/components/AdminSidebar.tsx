import React from 'react';
import { NavLink } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import HRLogo from '@/assets/hr_logo.svg';
import MenuToggle from '@/assets/Menu.svg';
import { LayoutGrid, Users, Star, MessageCirclePlus  } from 'lucide-react';

type Props = {
  isExpanded: boolean;
  onToggle: () => void;
  isMobile?: boolean;
};

const AdminSidebar: React.FC<Props> = ({ isExpanded, onToggle, isMobile = false }) => {
  // When on mobile, always render the expanded UI (overlay)
  const expanded = isMobile ? true : isExpanded;

  const baseClass = isMobile
    ? 'fixed left-0 top-0 h-full z-50 w-64 border-r border-gray-200 bg-white'
    : `h-full border-r border-gray-200 flex-shrink-0 bg-white transition-all duration-300 ease-in-out ${expanded ? 'w-64' : 'w-20'}`;

  const nav = [
    { to: '/admin/dashboard', label: 'Dashboard', icon: LayoutGrid },
    { to: '/admin/users', label: 'Users', icon: Users },
    { to: '/admin/conversations', label: 'Conversations', icon: MessageCirclePlus },
    { to: '/admin/members', label: 'Members', icon: Star  },
  ];

  function Item({ to, label, Icon, collapsed, onClickNav }) {
    return (
      <NavLink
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
      </NavLink>
    );
  }

  return (
    <aside className={baseClass}>
      {expanded ? (
        <div className="p-4 h-full flex flex-col">
          <Button variant="ghost" size="icon" onClick={onToggle} className="mb-4 hover:bg-gray-200 self-start ">
            <img src={MenuToggle} alt="Menu" className="w-6 h-6" />
          </Button>

          {expanded && (
            <div className="flex justify-left mb-4">
              <img src={HRLogo} alt="Admin" className="h-[42px]" />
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
        </div>
      )}
    </aside>
  );
};

export default AdminSidebar;
