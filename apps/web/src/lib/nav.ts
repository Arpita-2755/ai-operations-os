/** Sidebar navigation. Each item is shown only if the user holds `perm` (RBAC mirrors app/rbac.py). */
export interface NavItem {
  href: string;
  label: string;
  perm: string;
  icon: string;
}

export const NAV: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", perm: "view_dashboard", icon: "LayoutDashboard" },
];
