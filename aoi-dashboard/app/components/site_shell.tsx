"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { apiUrl, getApiBase } from "../../lib/api";
import { IconFiducial } from "./icons";

export interface HealthState {
  status: string;
  version: string;
  opencv: string;
}

export function useHealth(refreshKey = 0) {
  const [health, setHealth] = useState<HealthState | null>(null);
  const [live, setLive] = useState(false);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const h = await fetch(apiUrl("/api/health", getApiBase())).then((r) => r.json());
        if (active && h?.status === "ok") {
          setHealth(h);
          setLive(true);
        } else if (active) {
          setHealth(null);
          setLive(false);
        }
      } catch {
        if (active) {
          setHealth(null);
          setLive(false);
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [refreshKey]);

  return { health, live };
}

const NAV_ITEMS = [
  { href: "/", label: "Overview" },
  { href: "/inspect/", label: "Live Inspection" },
  { href: "/case-study/", label: "Case Studies" },
  { href: "/method/", label: "Platform Guide" },
];

function isActive(pathname: string, href: string) {
  const norm = pathname.endsWith("/") ? pathname : `${pathname}/`;
  const target = href.endsWith("/") ? href : `${href}/`;
  return norm === target;
}

export function SiteShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || "/";
  const { health, live } = useHealth();

  return (
    <div className="page-shell">
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>
      <header className="header">
        <div className="container header-inner">
          <Link href="/" className="brand">
            <span className="brand-mark">
              <IconFiducial size={16} />
            </span>
            <span>
              Smart PCB AOI{" "}
              <span className="mono" style={{ color: "var(--text-dim)", fontWeight: 400, fontSize: 12 }}>
                v3.0
              </span>
            </span>
          </Link>
          <nav className="nav" aria-label="Primary navigation">
            {NAV_ITEMS.map((item) => {
              const active = isActive(pathname, item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={active ? "active" : ""}
                  aria-current={active ? "page" : undefined}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
          <div className="status-pill mono" role="status" aria-live="polite">
            <span className={`dot ${live ? "" : "off"}`} aria-hidden="true" />
            {live
              ? `OpenCV ${health?.opencv ?? ""} · Live`
              : "Static Mode · Browser Engine"}
          </div>
        </div>
      </header>

      <main id="main-content" className="page-main">
        {children}
      </main>

      <footer className="footer">
        <div className="container cols">
          <div>
            <h3 className="mini">Decision Support — Not an Acceptance Authority</h3>
            <p style={{ margin: 0 }}>
              Smart PCB AOI ranks copper defects by severity and proposes an advisory board
              disposition. Final acceptance or rejection requires a qualified inspector applying the
              full board specification (IPC-A-600 Class 2 label) and electrical continuity testing.
            </p>
          </div>
          <div>
            <h3 className="mini">Runtime &amp; Data Handling</h3>
            <p className="mono" style={{ margin: 0, fontSize: 12 }}>
              {live
                ? `Backend online · v${health?.version} · OpenCV ${health?.opencv}`
                : "Static GitHub Pages build · browser Canvas engine active"}
              <br />
              Live Inspection (/inspect/) executes statelessly in memory — uploaded images are not
              persisted to disk or SQLite.
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}
