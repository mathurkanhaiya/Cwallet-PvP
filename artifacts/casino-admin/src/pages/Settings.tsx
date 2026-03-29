import { useState } from "react";
import { useListSettings, useUpdateSetting, getListSettingsQueryKey } from "@workspace/api-client-react";
import { useQueryClient } from "@tanstack/react-query";
import { PageTransition, Card, CardContent, CardHeader, CardTitle, Input, Button } from "@/components/ui";
import { Settings as SettingsIcon, Save, Edit2, X } from "lucide-react";

export default function Settings() {
  const { data, isLoading } = useListSettings();
  const queryClient = useQueryClient();
  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [editValue, setEditValue] = useState("");

  const updateMutation = useUpdateSetting({
    mutation: {
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: getListSettingsQueryKey() });
        setEditingKey(null);
      }
    }
  });

  const handleEdit = (key: string, value: string) => {
    setEditingKey(key);
    setEditValue(value);
  };

  const handleSave = () => {
    if (editingKey) {
      updateMutation.mutate({ key: editingKey, data: { value: editValue } });
    }
  };

  const formatKeyName = (key: string) => {
    return key.split('_').map(word => word.charAt(0).toUpperCase() + word.slice(1)).join(' ');
  };

  return (
    <PageTransition className="space-y-6 max-w-4xl mx-auto">
      <div>
        <h1 className="text-3xl font-display font-bold text-foreground">Global Settings</h1>
        <p className="text-muted-foreground mt-1">Configure casino parameters, fees, and operational modes.</p>
      </div>

      <Card>
        <CardHeader className="border-b border-border/40 bg-secondary/20">
          <CardTitle className="flex items-center gap-2">
            <SettingsIcon className="w-5 h-5 text-primary" />
            Configuration Variables
          </CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          {isLoading ? (
            <div className="p-12 flex justify-center">
              <div className="animate-spin w-8 h-8 border-4 border-primary/30 border-t-primary rounded-full" />
            </div>
          ) : (
            <div className="divide-y divide-border/50">
              {data?.settings?.map((setting) => (
                <div key={setting.key} className="flex flex-col sm:flex-row sm:items-center justify-between p-6 gap-4 hover:bg-secondary/10 transition-colors">
                  <div className="flex-1">
                    <h4 className="font-semibold text-foreground mb-1">{formatKeyName(setting.key)}</h4>
                    <p className="text-xs text-muted-foreground font-mono bg-secondary/50 inline-block px-2 py-1 rounded-md">{setting.key}</p>
                  </div>
                  
                  <div className="flex-1 flex justify-end">
                    {editingKey === setting.key ? (
                      <div className="flex items-center gap-2 w-full max-w-sm">
                        <Input 
                          value={editValue} 
                          onChange={(e) => setEditValue(e.target.value)}
                          className="font-mono bg-background border-primary/50 ring-2 ring-primary/20"
                          autoFocus
                        />
                        <Button 
                          size="icon" 
                          variant="default"
                          onClick={handleSave}
                          isLoading={updateMutation.isPending}
                        >
                          <Save className="w-4 h-4" />
                        </Button>
                        <Button 
                          size="icon" 
                          variant="ghost"
                          onClick={() => setEditingKey(null)}
                          disabled={updateMutation.isPending}
                        >
                          <X className="w-4 h-4" />
                        </Button>
                      </div>
                    ) : (
                      <div className="flex items-center gap-4">
                        <span className="font-mono text-lg text-emerald-400 bg-emerald-500/10 px-3 py-1 rounded-lg border border-emerald-500/20">
                          {setting.value}
                        </span>
                        <Button 
                          variant="ghost" 
                          size="icon"
                          onClick={() => handleEdit(setting.key, setting.value)}
                          className="text-muted-foreground hover:text-primary hover:bg-primary/10"
                        >
                          <Edit2 className="w-4 h-4" />
                        </Button>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </PageTransition>
  );
}
