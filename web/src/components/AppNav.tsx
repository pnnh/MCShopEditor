"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import styles from "./AppNav.module.css";

const LINKS = [
  { href: "/", label: "物品搜索" },
  { href: "/shops", label: "商店列表" },
];

export function AppNav() {
  const pathname = usePathname();
  return (
    <nav className={styles.nav}>
      <span className={styles.brand}>MCShopEditor</span>
      <div className={styles.links}>
        {LINKS.map((link) => {
          const active =
            link.href === "/"
              ? pathname === "/"
              : pathname === link.href || pathname.startsWith(`${link.href}/`);
          return (
            <Link
              key={link.href}
              href={link.href}
              className={active ? `${styles.link} ${styles.active}` : styles.link}
            >
              {link.label}
            </Link>
          );
        })}
      </div>
    </nav>
  );
}
