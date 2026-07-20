"use client";

import {
  Activity,
  LayoutDashboard,
  Search,
  LogOut,
  Boxes,
  Siren,
  BookOpen,
  Wrench,
  DatabaseZap,
  Menu,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuth } from "./auth-provider";
import { useCurrentUser } from "@/hooks/use-current-user";
import { ThemeToggle } from "./theme-toggle";
import { Dialog } from "./dialog";
import { product } from "@/config/product";
import { publicEnvironment } from "@/config/environment";

const navigation = [
  { label: "Overview", href: "/", icon: LayoutDashboard },
  { label: "Incidents", href: "/incidents", icon: Siren },
  { label: "Services", href: "/services", icon: Boxes },
  { label: "Runbooks", href: "/runbooks", icon: BookOpen },
  { label: "Search", href: "/search", icon: Search },
];
const adminNavigation = [
  { label: "Operations", href: "/operations/outbox", icon: Wrench },
  {
    label: "Semantic Index",
    href: "/operations/semantic-index",
    icon: DatabaseZap,
  },
];
export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const { accessToken, initializing, logout } = useAuth();
  const currentUser = useCurrentUser();

  useEffect(() => {
    if (!initializing && !accessToken) router.replace("/login");
  }, [accessToken, initializing, router]);

  if (
    initializing ||
    (!accessToken && !initializing) ||
    (accessToken && currentUser.isLoading)
  ) {
    return (
      <div className="grid min-h-screen place-items-center bg-background">
        <div className="text-center">
          <Activity className="mx-auto animate-pulse text-primary" />
          <p className="mt-3 text-sm text-muted-foreground">
            Securing your workspace…
          </p>
        </div>
      </div>
    );
  }
  if (currentUser.isError) {
    return (
      <div className="grid min-h-screen place-items-center bg-background p-6">
        <div className="surface-card max-w-md rounded-xl p-6 text-center">
          <p className="font-semibold">Unable to load your account</p>
          <p className="mt-2 text-sm text-muted-foreground">
            {currentUser.error.message}
          </p>
          <button
            className="btn-primary mt-4"
            onClick={() => void currentUser.refetch()}
          >
            Retry
          </button>
        </div>
      </div>
    );
  }
  const user = currentUser.data;
  const items = [
    ...navigation,
    ...(user?.role === "admin" ? adminNavigation : []),
  ];
  return (
    <div className="min-h-screen bg-background">
      <a
        href="#main-content"
        className="fixed left-3 top-3 z-[70] -translate-y-20 rounded-md bg-primary px-3 py-2 text-sm font-semibold text-primary-foreground focus:translate-y-0"
      >
        Skip to content
      </a>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-subtle bg-surface/95 shadow-surface backdrop-blur lg:block">
        <div className="flex h-16 items-center gap-3 border-b border-subtle px-5">
          <span className="grid h-8 w-8 place-items-center rounded-md bg-primary text-primary-foreground shadow-sm">
            <Activity size={18} />
          </span>
          <div>
            <p className="text-sm font-semibold">{product.name}</p>
            <p className="text-xs text-muted-foreground">
              Investigation workspace
            </p>
          </div>
        </div>
        <Navigation items={items} pathname={pathname} />
        <div className="absolute inset-x-3 bottom-4 rounded-lg border border-subtle bg-surface-inset p-3">
          {publicEnvironment.environmentLabel && (
            <div className="flex items-center gap-2 text-xs font-medium">
              <span className="h-2 w-2 rounded-full bg-success" />
              {publicEnvironment.environmentLabel}
            </div>
          )}
          <p className="mt-1 truncate text-xs text-muted-foreground">
            {user?.organization.name}
          </p>
        </div>
      </aside>
      {mobileOpen && (
        <Dialog
          onClose={() => setMobileOpen(false)}
          labelledBy="mobile-navigation-title"
          className="!block !p-0 lg:hidden"
        >
          <aside className="absolute inset-y-0 left-0 w-[min(19rem,88vw)] border-r border-border bg-surface-elevated shadow-elevated">
            <div className="flex h-16 items-center justify-between border-b border-subtle px-4">
              <span
                id="mobile-navigation-title"
                className="flex items-center gap-2 font-semibold"
              >
                <span className="grid h-8 w-8 place-items-center rounded-md bg-primary text-primary-foreground">
                  <Activity size={17} />
                </span>
                {product.name}
              </span>
              <button
                className="icon-button"
                aria-label="Close navigation"
                onClick={() => setMobileOpen(false)}
              >
                <X size={17} />
              </button>
            </div>
            <Navigation
              items={items}
              pathname={pathname}
              onNavigate={() => setMobileOpen(false)}
            />
          </aside>
        </Dialog>
      )}
      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-subtle bg-background/88 px-4 backdrop-blur-xl md:px-7">
          <div className="flex items-center gap-3">
            <button
              className="icon-button lg:hidden"
              aria-label="Open navigation"
              aria-expanded={mobileOpen}
              onClick={() => setMobileOpen(true)}
            >
              <Menu size={18} />
            </button>
            <Link
              href="/search"
              className="hidden h-9 min-w-64 items-center gap-2 rounded-md border border-border bg-surface-elevated px-3 text-sm text-muted-foreground shadow-sm outline-none hover:border-foreground/20 hover:text-foreground focus-visible:ring-2 focus-visible:ring-focus sm:flex"
            >
              <Search size={15} />
              Search workspace
              <span className="ml-auto rounded border border-border bg-surface-inset px-1.5 py-0.5 font-mono text-[10px]">
                /
              </span>
            </Link>
          </div>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <div className="hidden text-right sm:block">
              <p className="text-xs font-medium">{user?.displayName}</p>
              <p className="text-xs capitalize text-muted-foreground">
                {user?.role}
              </p>
            </div>
            <button
              className="icon-button"
              aria-label="Log out"
              onClick={() => void logout().then(() => router.replace("/login"))}
            >
              <LogOut size={16} />
            </button>
          </div>
        </header>
        <main
          id="main-content"
          className="mx-auto w-full max-w-[90rem] px-[var(--page-gutter)] py-6 md:py-8"
        >
          {children}
        </main>
      </div>
    </div>
  );
}

function Navigation({
  items,
  pathname,
  onNavigate,
}: {
  items: typeof navigation;
  pathname: string;
  onNavigate?: () => void;
}) {
  const isActive = (href: string) =>
    href === "/" ? pathname === href : pathname.startsWith(href);
  return (
    <nav className="space-y-1 p-3" aria-label="Primary navigation">
      {items.map(({ label, href, icon: Icon }, index) => {
        const adminStart = index === navigation.length;
        return (
          <div key={href}>
            {adminStart && (
              <p className="mb-2 mt-5 px-3 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
                Administration
              </p>
            )}
            <Link
              href={href}
              aria-current={isActive(href) ? "page" : undefined}
              onClick={onNavigate}
              className={`group flex items-center gap-3 rounded-md px-3 py-2.5 text-sm font-medium outline-none transition-colors focus-visible:ring-2 focus-visible:ring-focus ${
                isActive(href)
                  ? "bg-primary/10 text-primary"
                  : "text-muted-foreground hover:bg-surface-interactive hover:text-foreground"
              }`}
            >
              <Icon size={17} aria-hidden="true" />
              {label}
              {isActive(href) && (
                <span className="ml-auto h-1.5 w-1.5 rounded-full bg-primary" />
              )}
            </Link>
          </div>
        );
      })}
    </nav>
  );
}
