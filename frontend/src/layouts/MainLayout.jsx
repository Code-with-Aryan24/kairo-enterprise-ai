import { useCallback, useEffect, useRef, useState } from "react";
import Sidebar from "../components/layout/Sidebar";
import Header from "../components/layout/Header";

function MainLayout({ children }) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const menuRef = useRef(null);

  const closeNavigation = useCallback(() => {
    setSidebarOpen(false);
    // Restore focus only when the mobile trigger is visible.
    window.requestAnimationFrame(() => {
      if (menuRef.current?.getClientRects().length) {
        menuRef.current.focus();
      }
    });
  }, []);

  useEffect(() => {
    if (!sidebarOpen) return;
    const desktop = window.matchMedia("(min-width: 768px)");
    function handleDesktop(event) {
      if (event.matches) closeNavigation();
    }
    if (desktop.matches) {
      // A resize between the click and this effect must not lock desktop.
      const frame = window.requestAnimationFrame(closeNavigation);
      return () => window.cancelAnimationFrame(frame);
    }
    desktop.addEventListener("change", handleDesktop);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      desktop.removeEventListener("change", handleDesktop);
      document.body.style.overflow = previousOverflow;
    };
  }, [sidebarOpen, closeNavigation]);

  return (
    <div className="kairo-shell flex min-w-0">
      <Sidebar isOpen={sidebarOpen} onClose={closeNavigation} />
      <div className="flex min-w-0 flex-1 flex-col" inert={sidebarOpen ? true : undefined}>
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-blue-600 focus:px-4 focus:py-3 focus:text-white"
        >
          Skip to main content
        </a>
        <Header
          menuRef={menuRef}
          sidebarOpen={sidebarOpen}
          onMenuClick={() => setSidebarOpen(true)}
        />
        <main id="main-content" tabIndex={-1} className="min-w-0 flex-1">
          {children}
        </main>
      </div>
    </div>
  );
}

export default MainLayout;
