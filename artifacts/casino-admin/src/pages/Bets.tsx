import { useState } from "react";
import { useListBets, useCancelBetAdmin, getListBetsQueryKey } from "@workspace/api-client-react";
import { useQueryClient } from "@tanstack/react-query";
import { PageTransition, Card, CardContent, Badge, Button, Input } from "@/components/ui";
import { formatCurrency, cn } from "@/lib/utils";
import { format } from "date-fns";
import { Search, Ban, Eye, Filter } from "lucide-react";

export default function Bets() {
  const [filter, setFilter] = useState<string>("all");
  const [search, setSearch] = useState("");
  const queryClient = useQueryClient();

  const { data, isLoading } = useListBets({ 
    status: filter !== "all" ? filter : undefined,
    limit: 100 
  });

  const cancelMutation = useCancelBetAdmin({
    mutation: {
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: getListBetsQueryKey() });
      }
    }
  });

  const handleCancel = (betId: string) => {
    if (confirm(`Are you sure you want to cancel bet ${betId}?`)) {
      cancelMutation.mutate({ betId });
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'completed': return <Badge variant="default">Completed</Badge>;
      case 'pending': return <Badge variant="success">Pending</Badge>;
      case 'in_progress': return <Badge variant="info">In Progress</Badge>;
      case 'cancelled': return <Badge variant="destructive">Cancelled</Badge>;
      case 'awaiting_payment': return <Badge variant="warning">Awaiting Payment</Badge>;
      case 'awaiting_acceptance': return <Badge variant="warning">Awaiting Accept</Badge>;
      default: return <Badge>{status}</Badge>;
    }
  };

  const getGameEmoji = (type: string) => {
    const map: Record<string, string> = { dice: '🎲', football: '⚽', slot: '🎰', darts: '🎯', basketball: '🏀', bowling: '🎳' };
    return map[type] || '🎲';
  };

  const filteredBets = data?.bets?.filter(b => 
    b.bet_id.toLowerCase().includes(search.toLowerCase()) || 
    b.creator_username?.toLowerCase().includes(search.toLowerCase()) ||
    b.acceptor_username?.toLowerCase().includes(search.toLowerCase())
  ) || [];

  return (
    <PageTransition className="space-y-6 flex flex-col h-full">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 shrink-0">
        <div>
          <h1 className="text-3xl font-display font-bold text-foreground">Bets Management</h1>
          <p className="text-muted-foreground mt-1">Monitor and manage all casino activity.</p>
        </div>
      </div>

      <Card className="shrink-0">
        <CardContent className="p-4 flex flex-col md:flex-row gap-4 justify-between items-center">
          <div className="relative w-full md:w-96">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
            <Input 
              placeholder="Search by Bet ID or Username..." 
              className="pl-9 bg-background/50 border-border/50"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <div className="flex items-center gap-2 overflow-x-auto w-full md:w-auto pb-2 md:pb-0 hide-scrollbar">
            <Filter className="w-4 h-4 text-muted-foreground mr-2 shrink-0" />
            {['all', 'pending', 'in_progress', 'completed', 'cancelled'].map(f => (
              <button
                key={f}
                onClick={() => setFilter(f)}
                className={cn(
                  "px-4 py-2 rounded-xl text-sm font-medium transition-all shrink-0 capitalize",
                  filter === f 
                    ? "bg-primary text-primary-foreground shadow-md shadow-primary/20" 
                    : "bg-secondary text-muted-foreground hover:bg-secondary/80"
                )}
              >
                {f.replace('_', ' ')}
              </button>
            ))}
          </div>
        </CardContent>
      </Card>

      <Card className="flex-1 overflow-hidden flex flex-col min-h-0">
        <div className="overflow-x-auto flex-1">
          <table className="w-full text-sm text-left">
            <thead className="text-xs text-muted-foreground uppercase bg-secondary/30 sticky top-0 backdrop-blur-md z-10">
              <tr>
                <th className="px-6 py-4 font-medium">Bet ID</th>
                <th className="px-6 py-4 font-medium">Game</th>
                <th className="px-6 py-4 font-medium">Amount</th>
                <th className="px-6 py-4 font-medium">Players</th>
                <th className="px-6 py-4 font-medium">Status</th>
                <th className="px-6 py-4 font-medium">Winner</th>
                <th className="px-6 py-4 font-medium">Date</th>
                <th className="px-6 py-4 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/50">
              {isLoading ? (
                <tr>
                  <td colSpan={8} className="px-6 py-12 text-center text-muted-foreground">
                    <div className="flex justify-center mb-2"><div className="w-6 h-6 border-2 border-primary border-t-transparent rounded-full animate-spin"/></div>
                    Loading bets...
                  </td>
                </tr>
              ) : filteredBets.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-6 py-12 text-center text-muted-foreground">
                    No bets found matching your criteria.
                  </td>
                </tr>
              ) : (
                filteredBets.map((bet) => (
                  <tr key={bet.id} className="hover:bg-secondary/20 transition-colors group">
                    <td className="px-6 py-4 font-mono font-medium">{bet.bet_id}</td>
                    <td className="px-6 py-4">
                      <div className="flex items-center gap-2">
                        <span className="text-lg">{getGameEmoji(bet.game_type)}</span>
                        <span className="capitalize">{bet.game_type}</span>
                      </div>
                    </td>
                    <td className="px-6 py-4 font-medium text-emerald-400">
                      {formatCurrency(bet.amount)} USDT
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex flex-col text-xs space-y-1">
                        <span className="text-foreground">C: @{bet.creator_username || 'Unknown'}</span>
                        {bet.acceptor_username && <span className="text-muted-foreground">A: @{bet.acceptor_username}</span>}
                      </div>
                    </td>
                    <td className="px-6 py-4">
                      {getStatusBadge(bet.status)}
                    </td>
                    <td className="px-6 py-4">
                      {bet.winner_username ? (
                        <span className="text-primary font-medium flex items-center gap-1">
                          🏆 @{bet.winner_username}
                        </span>
                      ) : (
                        <span className="text-muted-foreground">-</span>
                      )}
                    </td>
                    <td className="px-6 py-4 text-muted-foreground">
                      {bet.created_at ? format(new Date(bet.created_at), 'MMM d, HH:mm') : '-'}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <div className="flex items-center justify-end gap-2 opacity-0 group-hover:opacity-100 transition-opacity">
                        <Button variant="ghost" size="icon" className="h-8 w-8 text-blue-400 hover:text-blue-300 hover:bg-blue-500/10">
                          <Eye className="w-4 h-4" />
                        </Button>
                        {['pending', 'awaiting_payment', 'awaiting_acceptance'].includes(bet.status) && (
                          <Button 
                            variant="ghost" 
                            size="icon" 
                            className="h-8 w-8 text-red-400 hover:text-red-300 hover:bg-red-500/10"
                            onClick={() => handleCancel(bet.bet_id)}
                            disabled={cancelMutation.isPending}
                          >
                            <Ban className="w-4 h-4" />
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </PageTransition>
  );
}
