"use client";

import { Button } from "@yadunex/ui";
import { AlertTriangle } from "lucide-react";
import { useEffect } from "react";

/** Error boundary for every portal page: the shell (navigation, switchers) stays usable. */
export default function PageError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error); // reaches the browser console / error tracker; no details shown to the user
  }, [error]);
  return (
    <div role="alert" className="mx-auto flex max-w-md flex-col items-center gap-3 py-16 text-center">
      <AlertTriangle aria-hidden size={36} className="text-warning" />
      <h1 className="text-xl font-semibold">This page ran into a problem</h1>
      <p className="text-sm text-text-muted">
        Nothing was lost. Try again, or go back to the dashboard. If it keeps happening, tell your administrator
        {error.digest ? (
          <>
            {" "}
            and quote reference <code className="font-mono">{error.digest}</code>
          </>
        ) : null}
        .
      </p>
      <div className="flex gap-2">
        <Button onClick={reset}>Try again</Button>
        <Button variant="secondary" onClick={() => window.location.assign("/")}>
          Dashboard
        </Button>
      </div>
    </div>
  );
}
