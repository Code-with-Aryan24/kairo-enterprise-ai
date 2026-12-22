import { useEffect, useRef } from "react";
import { X, ArrowRight } from "lucide-react";
import { Link, NavLink } from "react-router-dom";
import KairoLogo from "../common/KairoLogo";
import { navigationItems } from "../../config/navigation";

function Sidebar({ isOpen, onClose }) {
  const sidebarRef = useRef(null);
  const closeRef = useRef(null);

  useEffect(() => {
    if (!isOpen) return;
    closeRef.current?.focus();
    function handleKey(event) {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
      if (event.key === "Tab") {
        const controls = Array.from(
          sidebarRef.current?.querySelectorAll("a[href], button:not(:disabled)") || []
        ).filter((item) => item.getClientRects().length);
        const first = controls[0];
        const last = controls[controls.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last?.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first?.focus();
        }
      }
    }
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [isOpen, onClose]);

  function handleNavigate() {
    if (isOpen) onClose();
  }

  return (
    <>
      {isOpen && (
        <button type="button" tabIndex={-1} aria-label="Close navigation overlay"
          className="fixed inset-0 z-40 bg-slate-950/55 backdrop-blur-[2px] md:hidden"
          onClick={onClose} />
      )}
      <aside
        ref={sidebarRef}
        id="workspace-navigation"
        role={isOpen ? "dialog" : undefined}
        aria-modal={isOpen ? true : undefined}
        aria-label="Workspace navigation"
        className={`kairo-sidebar fixed inset-y-0 left-0 z-50 flex max-w-[85vw] shrink-0 flex-col border-r border-white/5 text-white transition-transform duration-200 md:sticky md:top-0 md:h-dvh md:visible md:translate-x-0 ${isOpen ? "visible translate-x-0" : "invisible -translate-x-full"}`}
      >
        <div className="flex min-h-[86px] items-center justify-between px-5">
          <Link to="/" onClick={handleNavigate} aria-label="KAIRO home" className="min-w-0 rounded-lg">
            <KairoLogo />
          </Link>
          <button ref={closeRef} type="button" onClick={onClose}
            className="rounded-lg p-2 text-slate-300 hover:bg-white/10 md:hidden"
            aria-label="Close navigation">
            <X size={20} />
          </button>
        </div>

        <div className="px-4 pb-4">
          <Link to="/chat" onClick={handleNavigate}
            className="kairo-primary-action flex items-center justify-between gap-2 rounded-lg px-4 py-3 text-sm font-semibold shadow-sm transition">
            Ask KAIRO
            <ArrowRight size={17} aria-hidden="true" />
          </Link>
        </div>

        <nav aria-label="Main navigation" className="min-h-0 flex-1 overflow-y-auto px-3 py-3">
          <p className="mb-3 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400">Workspace</p>
          <div className="space-y-1">
            {navigationItems.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink key={item.path} to={item.path} end={item.path === "/"}
                  onClick={handleNavigate}
                  className={({ isActive }) =>
                    `relative flex items-center gap-3 rounded-lg px-3 py-3 text-sm font-medium transition-colors ${isActive ? "bg-blue-500/15 text-blue-100" : "text-slate-300 hover:bg-white/8 hover:text-white"}`
                  }>
                  {({ isActive }) => (
                    <>
                      {isActive && <span aria-hidden="true" className="absolute inset-y-2 left-0 w-[3px] rounded-full bg-blue-400" />}
                      <Icon size={19} aria-hidden="true" className={isActive ? "shrink-0 text-blue-300" : "shrink-0 text-slate-400"} />
                      <span>{item.label}</span>
                    </>
                  )}
                </NavLink>
              );
            })}
          </div>
        </nav>

        <div className="border-t border-white/10 px-5 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-slate-600 bg-slate-800 text-xs font-semibold text-slate-200" aria-hidden="true">K</div>
            <p className="text-xs font-medium text-slate-300">Local workspace</p>
          </div>
        </div>
      </aside>
    </>
  );
}

export default Sidebar;
