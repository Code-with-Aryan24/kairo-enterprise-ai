
import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";

import {
  Search,
  CircleUserRound,
  Menu,
  ChevronRight,
  ArrowUpRight,
} from "lucide-react";

import { getSystemInfo } from "../../services/api";
import { navigationItems } from "../../config/navigation";

function Header({ onMenuClick, sidebarOpen }) {
  const location = useLocation();

  const [backendStatus, setBackendStatus] =
    useState("checking");

  const [search, setSearch] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);

  const currentPage = navigationItems.find(
    (item) => item.path === location.pathname
  );

  const normalizedSearch = search.trim().toLowerCase();

  const filteredItems = navigationItems.filter(
    (item) =>
      item.label.toLowerCase().includes(normalizedSearch) ||
      item.description.toLowerCase().includes(normalizedSearch)
  );

  useEffect(() => {
    let active = true;
    let pending = false;

    async function checkBackend() {
      if (pending) return;

      pending = true;

      try {
        await getSystemInfo();

        if (active) {
          setBackendStatus("connected");
        }
      } catch {
        if (active) {
          setBackendStatus("unavailable");
        }
      } finally {
        pending = false;
      }
    }

    checkBackend();

    const interval = window.setInterval(
      checkBackend,
      60000
    );

    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, []);

  function closeSearch() {
    setSearch("");
    setSearchOpen(false);
  }

  const statusLabel =
    backendStatus === "connected"
      ? "Backend connected"
      : backendStatus === "checking"
      ? "Checking connection"
      : "Backend unverified";

  const statusColor =
    backendStatus === "connected"
      ? "bg-emerald-500"
      : backendStatus === "checking"
      ? "bg-slate-400 animate-pulse"
      : "bg-amber-500";

  return (
    <header className="sticky top-0 z-30 flex min-h-16 flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white/95 px-4 py-3 backdrop-blur sm:px-6">
      {/* Current page */}
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onMenuClick}
          className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 md:hidden"
          aria-label="Open navigation"
          aria-expanded={sidebarOpen}
          aria-controls="workspace-navigation"
        >
          <Menu size={21} />
        </button>

        <div className="flex min-w-0 items-center gap-2 text-sm">
          <span className="hidden text-slate-400 lg:block">
            Workspace
          </span>

          <ChevronRight
            size={15}
            className="hidden text-slate-300 lg:block"
          />

          <span className="truncate font-semibold text-slate-800">
            {currentPage?.label || "Workspace"}
          </span>
        </div>
      </div>

      {/* Navigation search */}
      <div
        className="relative order-last w-full sm:order-none sm:w-52 lg:w-64"
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) {
            setSearchOpen(false);
          }
        }}
        onKeyDown={(event) => {
          if (event.key === "Escape") {
            setSearchOpen(false);
          }
        }}
      >
        <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2">
          <Search size={17} className="shrink-0 text-slate-400" />

          <input
            type="search"
            value={search}
            onFocus={() => setSearchOpen(true)}
            onChange={(event) => {
              setSearch(event.target.value);
              setSearchOpen(true);
            }}
            placeholder="Find a page..."
            aria-label="Search workspace pages"
            aria-expanded={searchOpen}
            aria-controls="navigation-search-results"
            className="w-full min-w-0 bg-transparent text-sm text-slate-700 outline-none placeholder:text-slate-400"
          />
        </div>

        {searchOpen && (
          <div
            id="navigation-search-results"
            className="absolute left-0 right-0 top-full z-50 mt-2 max-h-72 overflow-y-auto rounded-xl border border-slate-200 bg-white p-2 shadow-xl"
          >
            {filteredItems.length === 0 ? (
              <p className="p-3 text-sm text-slate-500">
                No matching pages.
              </p>
            ) : (
              filteredItems.map((item) => {
                const Icon = item.icon;

                return (
                  <Link
                    key={item.path}
                    to={item.path}
                    onClick={closeSearch}
                    className="flex items-center gap-3 rounded-lg p-3 hover:bg-slate-50"
                  >
                    <Icon
                      size={17}
                      className="shrink-0 text-blue-600"
                    />

                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium text-slate-800">
                        {item.label}
                      </p>

                      <p className="truncate text-xs text-slate-500">
                        {item.description}
                      </p>
                    </div>

                    <ArrowUpRight
                      size={14}
                      className="shrink-0 text-slate-400"
                    />
                  </Link>
                );
              })
            )}
          </div>
        )}
      </div>

      {/* Connectivity and workspace identity */}
      <div className="flex items-center gap-3 sm:gap-4">
        <div
          role="status"
          title={statusLabel}
          className="flex items-center gap-2 rounded-full border border-slate-200 px-2.5 py-1.5"
        >
          <span
            className={`h-2 w-2 shrink-0 rounded-full ${statusColor}`}
          />

          <span className="text-xs font-medium text-slate-600">
            {statusLabel}
          </span>
        </div>

        <div className="hidden items-center gap-2 border-l border-slate-200 pl-4 xl:flex">
          <CircleUserRound
            size={27}
            className="text-slate-500"
          />

          <div>
            <p className="text-sm font-medium text-slate-800">
              Local Workspace
            </p>

            <p className="text-xs text-slate-400">
              Enterprise Intelligence
            </p>
          </div>
        </div>
      </div>
    </header>
  );
}

export default Header;
