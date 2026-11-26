import { Link, Outlet, useLocation } from "react-router-dom";
import { Building2, LayoutDashboard, Mail, ShieldCheck, Tags, Cpu } from "lucide-react";
import { cn } from "../../lib/utils";
import { useSession } from "../../context/SessionContext";

export default function PlatformLayout() {
  const { pathname } = useLocation();
  const { signOut, user } = useSession();
  const items = [
    { name: "Home", path: "/platform", icon: LayoutDashboard },
    { name: "Organizations", path: "/platform/accounts", icon: Building2 },
    { name: "Packages", path: "/platform/packages", icon: Tags },
    { name: "Mailboxes", path: "/platform/mailboxes", icon: Mail },
    { name: "Sending quality", path: "/platform/quality", icon: ShieldCheck },
    { name: "AI Engine", path: "/platform/ai", icon: Cpu },
  ];

  return (
    <div className="control-console min-h-screen bg-[#101614] text-[#f4f7f4] flex">
      <aside className="w-72 border-r border-[#31443a] flex flex-col bg-[#18211c]">
        <div className="px-6 py-5 border-b border-[#31443a]">
          <p className="text-[11px] tracking-[0.22em] uppercase text-[#d7b072]">Control</p>
          <p className="text-lg font-bold tracking-tight mt-1">ReachEngine</p>
          <p className="text-xs text-[#9aab9f] mt-1">{user?.email}</p>
        </div>
        <nav className="p-3 space-y-1 flex-1">
          {items.map((item) => {
            const active = item.path === "/platform" ? pathname === "/platform" : pathname === item.path || pathname.startsWith(`${item.path}/`);
            return (
              <Link
                key={item.path}
                to={item.path}
                className={cn(
                  "flex items-center gap-3 px-4 py-2.5 rounded-md text-sm",
                  active ? "bg-[#d7b072] text-[#1a140c] font-bold" : "text-[#9aab9f] hover:bg-[#243028] hover:text-[#f4f7f4]"
                )}
              >
                <item.icon className="w-4 h-4" />
                {item.name}
              </Link>
            );
          })}
        </nav>
        <p className="px-6 pb-2 text-xs text-[#9aab9f]">This console reviews accounts. It does not send mail.</p>
        <button onClick={signOut} className="m-3 text-sm text-[#d7b072] hover:text-[#f4f7f4] text-left px-4 py-2 cursor-pointer">
          Sign out
        </button>
      </aside>
      <main className="flex-1 p-8 overflow-auto">
        <Outlet />
      </main>
    </div>
  );
}
