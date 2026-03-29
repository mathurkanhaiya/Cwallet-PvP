import { PageTransition, Button } from "@/components/ui";
import { Link } from "wouter";
import { AlertCircle } from "lucide-react";

export default function NotFound() {
  return (
    <PageTransition className="flex items-center justify-center h-full">
      <div className="text-center space-y-6 max-w-md">
        <div className="flex justify-center">
          <div className="w-24 h-24 rounded-full bg-destructive/10 flex items-center justify-center border border-destructive/20 relative">
            <AlertCircle className="w-12 h-12 text-destructive absolute z-10" />
            <div className="absolute inset-0 bg-destructive/20 blur-xl rounded-full" />
          </div>
        </div>
        <div>
          <h1 className="text-5xl font-display font-bold text-foreground">404</h1>
          <h2 className="text-2xl font-semibold text-muted-foreground mt-2">Area Restricted</h2>
          <p className="text-muted-foreground mt-4 leading-relaxed">
            The casino sector you are looking for does not exist or requires higher clearance.
          </p>
        </div>
        <Link href="/">
          <Button size="lg" className="w-full mt-4">
            Return to Dashboard
          </Button>
        </Link>
      </div>
    </PageTransition>
  );
}
