import React from "react";
import { Link, useLocation } from "wouter";
import { LayoutDashboard, ListFilter, Settings, Activity, Coins } from "lucide-react";
import { cn } from "@/lib/utils";

const navItems = [
  { name: "Dashboard", href: "/", icon: LayoutDashboard },
  { name: "Bets Management", href: "/bets", icon: ListFilter },
  { name: "Casino Settings", href: "/settings", icon: Settings },
  { name: "Admin Logs", href: "/logs", icon: Activity },
];

export function Layout({ children }: { children: React.ReactNode }) {
  const [location] = useLocation();

  return (
    <div className="flex h-screen w-full bg-background overflow-hidden relative">
      {/* Abstract Background Elements */}
      <div className="absolute top-0 left-0 w-full h-full overflow-hidden pointer-events-none z-0">
        <div className="absolute -top-[20%] -left-[10%] w-[50%] h-[50%] rounded-full bg-primary/5 blur-[120px]" />
        <div className="absolute top-[60%] -right-[10%] w-[40%] h-[60%] rounded-full bg-primary/5 blur-[150px]" />
        <img 
          src={`${import.meta.env.BASE_URL}images/casino-bg.png`} 
          alt="Background" 
          className="absolute inset-0 w-full h-full object-cover opacity-10 mix-blend-overlay"
        />
      </div>

      {/* Sidebar */}
      <aside className="w-72 border-r border-border/40 bg-card/40 backdrop-blur-2xl flex flex-col z-10 hidden md:flex shrink-0">
        <div className="h-20 flex items-center px-8 border-b border-border/40">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-primary to-amber-600 flex items-center justify-center shadow-lg shadow-primary/20">
              <Coins className="text-primary-foreground w-6 h-6" />
            </div>
            <span className="font-display font-bold text-xl tracking-wide gold-gradient-text">CwalletAdmin</span>
          </div>
        </div>

        <nav className="flex-1 py-6 px-4 space-y-2 overflow-y-auto">
          {navItems.map((item) => {
            const isActive = location === item.href || (item.href !== "/" && location.startsWith(item.href));
            return (
              <Link 
                key={item.href} 
                href={item.href}
                className={cn(
                  "flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 group",
                  isActive 
                    ? "bg-primary/10 text-primary border border-primary/20 gold-glow" 
                    : "text-muted-foreground hover:bg-secondary hover:text-foreground border border-transparent"
                )}
              >
                <item.icon className={cn("w-5 h-5 transition-transform group-hover:scale-110", isActive && "text-primary")} />
                <span className="font-medium">{item.name}</span>
              </Link>
            );
          })}
        </nav>

        <div className="p-6 border-t border-border/40">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-full bg-secondary flex items-center justify-center border border-border">
              <span className="text-sm font-bold text-muted-foreground">AD</span>
            </div>
            <div className="flex flex-col">
              <span className="text-sm font-semibold text-foreground">Super Admin</span>
              <span className="text-xs text-muted-foreground">ID: 2139807311</span>
            </div>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 flex flex-col h-full z-10 overflow-hidden relative">
        {/* Mobile Header */}
        <header className="h-16 border-b border-border/40 bg-card/40 backdrop-blur-md flex items-center px-4 md:hidden shrink-0">
          <div className="flex items-center gap-2">
            <Coins className="text-primary w-6 h-6" />
            <span className="font-display font-bold text-lg gold-gradient-text">CwalletAdmin</span>
          </div>
        </header>

        <div className="flex-1 overflow-y-auto p-4 md:p-8">
          <div className="max-w-7xl mx-auto w-full h-full">
            {children}
          </div>
        </div>
      </main>
    </div>
  );
}
