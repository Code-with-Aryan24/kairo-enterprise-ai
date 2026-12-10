
import { X, Layers } from "lucide-react";
import { NavLink, Link } from "react-router-dom";

import KairoLogo from "../common/KairoLogo";
import { navigationItems } from "../../config/navigation";

function Sidebar({ isOpen, onClose }) {
  return (
    <>
      {isOpen && (
        <button
          type="button"
          aria-label="Close navigation overlay"
          className="fixed inset-0 z-40 bg-slate-950/50 backdrop-blur-sm md:hidden"
          onClick={onClose}
        />
      )}

      <aside
        id="workspace-navigation"
        className={`
          fixed inset-y-0 left-0 z-50 flex
          w-64 max-w-[85vw] shrink-0 flex-col
          border-r border-slate-800 bg-[#0B1220]
          text-white transition-transform duration-200
          md:sticky md:top-0 md:h-dvh md:translate-x-0
          md:visible
          ${
            isOpen
              ? "visible translate-x-0"
              : "invisible -translate-x-full"
          }
        `}
      >
        {/* Brand */}
        <div className="flex min-h-20 items-center justify-between border-b border-white/10 px-5">
          <Link to="/" onClick={onClose} aria-label="KAIRO home">
            <KairoLogo />
          </Link>

          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-2 text-slate-400 hover:bg-white/10 hover:text-white md:hidden"
            aria-label="Close navigation"
          >
            <X size={19} />
          </button>
        </div>

        {/* Workspace navigation */}
        <nav
          aria-label="Main navigation"
          className="flex-1 overflow-y-auto px-3 py-6"
        >
          <p className="mb-3 px-3 text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-500">
            Workspace
          </p>

          <div className="space-y-1.5">
            {navigationItems.map((item) => {
              const Icon = item.icon;

              return (
                <NavLink
                  key={item.path}
                  to={item.path}
                  end={item.path === "/"}
                  onClick={onClose}
                  className={({ isActive }) =>
                    `group flex items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium transition ${
                      isActive
                        ? "bg-blue-600 text-white shadow-sm"
                        : "text-slate-400 hover:bg-white/5 hover:text-white"
                    }`
                  }
                >
                  <Icon size={19} className="shrink-0" />
                  {item.label}
                </NavLink>
              );
            })}
          </div>
        </nav>

        {/* Platform information */}
        <div className="border-t border-white/10 p-4">
          <div className="rounded-xl border border-white/10 bg-white/5 p-3">
            <div className="flex items-center gap-2">
              <Layers size={16} className="text-blue-400" />

              <p className="text-xs font-semibold text-slate-200">
                KAIRO Intelligence Core
              </p>
            </div>

            <p className="mt-2 text-[11px] leading-relaxed text-slate-400">
              Evidence-grounded enterprise knowledge workspace.
            </p>
          </div>

          <p className="mt-4 text-center text-[10px] text-slate-500">
            Local Enterprise Workspace
          </p>
        </div>
      </aside>
    </>
  );
}

export default Sidebar;
