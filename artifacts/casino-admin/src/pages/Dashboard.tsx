import { useGetStats } from "@workspace/api-client-react";
import { PageTransition, Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { formatCurrency } from "@/lib/utils";
import { Activity, CircleDollarSign, CheckCircle2, XCircle, Clock, TrendingUp } from "lucide-react";
import { motion } from "framer-motion";

export default function Dashboard() {
  const { data: stats, isLoading, error } = useGetStats();

  if (isLoading) {
    return (
      <PageTransition className="flex items-center justify-center">
        <div className="animate-spin w-12 h-12 border-4 border-primary/30 border-t-primary rounded-full" />
      </PageTransition>
    );
  }

  if (error) {
    return (
      <PageTransition>
        <Card className="border-destructive/50 bg-destructive/5">
          <CardContent className="pt-6">
            <p className="text-destructive font-medium">Failed to load statistics.</p>
          </CardContent>
        </Card>
      </PageTransition>
    );
  }

  const statCards = [
    {
      title: "Total Volume",
      value: `${formatCurrency(stats?.total_volume)} USDT`,
      icon: TrendingUp,
      color: "text-emerald-400",
      bg: "bg-emerald-500/10 border-emerald-500/20",
      featured: true
    },
    {
      title: "Total Fees Earned",
      value: `${formatCurrency(stats?.total_fees)} USDT`,
      icon: CircleDollarSign,
      color: "text-primary",
      bg: "bg-primary/10 border-primary/20",
      featured: true
    },
    {
      title: "Total Bets",
      value: stats?.total_bets || 0,
      icon: Activity,
      color: "text-blue-400",
      bg: "bg-blue-500/10 border-blue-500/20"
    },
    {
      title: "Completed",
      value: stats?.completed_bets || 0,
      icon: CheckCircle2,
      color: "text-emerald-400",
      bg: "bg-emerald-500/10 border-emerald-500/20"
    },
    {
      title: "Pending & Active",
      value: stats?.pending_bets || 0,
      icon: Clock,
      color: "text-amber-400",
      bg: "bg-amber-500/10 border-amber-500/20"
    },
    {
      title: "Cancelled",
      value: stats?.cancelled_bets || 0,
      icon: XCircle,
      color: "text-red-400",
      bg: "bg-red-500/10 border-red-500/20"
    }
  ];

  return (
    <PageTransition className="space-y-8">
      <div>
        <h1 className="text-3xl font-display font-bold text-foreground">Casino Overview</h1>
        <p className="text-muted-foreground mt-1">Real-time statistics and performance metrics.</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {statCards.map((stat, idx) => (
          <motion.div
            key={stat.title}
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: idx * 0.1, duration: 0.4 }}
          >
            <Card className={`relative overflow-hidden h-full ${stat.featured ? 'border-primary/30 gold-glow' : ''}`}>
              {stat.featured && (
                <div className="absolute inset-0 bg-gradient-to-br from-primary/5 to-transparent z-0" />
              )}
              <CardContent className="p-6 relative z-10 flex items-center gap-4">
                <div className={`p-4 rounded-2xl border ${stat.bg}`}>
                  <stat.icon className={`w-8 h-8 ${stat.color}`} />
                </div>
                <div>
                  <p className="text-sm font-medium text-muted-foreground mb-1">{stat.title}</p>
                  <h3 className={`text-2xl font-bold font-display ${stat.featured ? 'gold-gradient-text' : 'text-foreground'}`}>
                    {stat.value}
                  </h3>
                </div>
              </CardContent>
            </Card>
          </motion.div>
        ))}
      </div>
    </PageTransition>
  );
}
