/** Sidebar navigation. Each item is shown only if the user holds `perm` (RBAC mirrors app/rbac.py). */
export interface NavItem {
  href: string;
  label: string;
  perm: string;
  icon: string;
}

export const NAV: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", perm: "view_dashboard", icon: "LayoutDashboard" },
  { href: "/actions", label: "Action Center", perm: "view_actions", icon: "ListChecks" },
  { href: "/copilot", label: "AI Copilot", perm: "use_copilot", icon: "Bot" },
  { href: "/forecast", label: "Demand forecast", perm: "view_forecasts", icon: "TrendingUp" },
  { href: "/inventory", label: "Inventory", perm: "view_inventory", icon: "Boxes" },
  { href: "/customers", label: "Customers", perm: "view_customers", icon: "Users" },
  { href: "/suppliers", label: "Suppliers", perm: "view_suppliers", icon: "Truck" },
  { href: "/anomalies", label: "Anomalies", perm: "view_anomalies", icon: "Activity" },
  { href: "/documents", label: "Documents", perm: "view_documents", icon: "FileText" },
  { href: "/data", label: "Data hub", perm: "upload_data", icon: "Upload" },
  { href: "/models", label: "Models", perm: "view_dashboard", icon: "FlaskConical" },
  { href: "/admin", label: "Admin & audit", perm: "view_audit", icon: "Shield" },
];
