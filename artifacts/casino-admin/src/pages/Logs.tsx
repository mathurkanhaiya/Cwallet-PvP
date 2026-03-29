import { useGetAdminLogs } from "@workspace/api-client-react";
import { PageTransition, Card, CardContent } from "@/components/ui";
import { format } from "date-fns";
import { Activity, ShieldAlert } from "lucide-react";

export default function Logs() {
  const { data, isLoading } = useGetAdminLogs({ limit: 100 });

  return (
    <PageTransition className="space-y-6 flex flex-col h-full">
      <div className="shrink-0">
        <h1 className="text-3xl font-display font-bold text-foreground">Audit Logs</h1>
        <p className="text-muted-foreground mt-1">Immutable record of all administrative actions.</p>
      </div>

      <Card className="flex-1 overflow-hidden flex flex-col min-h-0 border-primary/10 shadow-[0_0_40px_-15px_rgba(234,179,8,0.1)]">
        <div className="h-14 border-b border-border/40 bg-secondary/30 flex items-center px-6 gap-3 shrink-0">
          <ShieldAlert className="w-5 h-5 text-primary" />
          <span className="font-semibold text-foreground">System Audit Trail</span>
        </div>
        
        <div className="overflow-x-auto flex-1 p-0">
          <table className="w-full text-sm text-left">
            <thead className="text-xs text-muted-foreground uppercase bg-background/50 sticky top-0 backdrop-blur-xl z-10 border-b border-border/40">
              <tr>
                <th className="px-6 py-4 font-medium">Time</th>
                <th className="px-6 py-4 font-medium">Admin ID</th>
                <th className="px-6 py-4 font-medium">Action</th>
                <th className="px-6 py-4 font-medium">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/30">
              {isLoading ? (
                <tr>
                  <td colSpan={4} className="px-6 py-12 text-center text-muted-foreground">
                    <div className="flex justify-center mb-2"><div className="w-6 h-6 border-2 border-primary border-t-transparent rounded-full animate-spin"/></div>
                    Loading audit trail...
                  </td>
                </tr>
              ) : data?.logs?.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-6 py-12 text-center text-muted-foreground flex flex-col items-center justify-center">
                    <Activity className="w-12 h-12 text-muted/50 mb-3" />
                    No administrative actions recorded yet.
                  </td>
                </tr>
              ) : (
                data?.logs?.map((log) => (
                  <tr key={log.id} className="hover:bg-secondary/20 transition-colors font-mono text-[13px]">
                    <td className="px-6 py-4 text-muted-foreground whitespace-nowrap">
                      {log.created_at ? format(new Date(log.created_at), 'yyyy-MM-dd HH:mm:ss') : '-'}
                    </td>
                    <td className="px-6 py-4 text-blue-400">
                      {log.admin_id}
                    </td>
                    <td className="px-6 py-4">
                      <span className="bg-primary/10 text-primary border border-primary/20 px-2 py-1 rounded-md font-semibold tracking-tight">
                        {log.action.toUpperCase()}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-foreground break-all">
                      {log.details || '-'}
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
