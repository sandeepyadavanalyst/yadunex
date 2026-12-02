"use client";

/** Last-resort boundary (the root layout itself failed): plain markup, no app styles assumed. */
export default function GlobalError({ reset }: { error: Error; reset: () => void }) {
  return (
    <html lang="en">
      <body style={{ fontFamily: "system-ui, sans-serif", padding: "4rem 1rem", textAlign: "center" }}>
        <h1>Something went wrong</h1>
        <p>Please reload the page. If the problem continues, contact your administrator.</p>
        <button type="button" onClick={reset} style={{ padding: "0.5rem 1rem", marginTop: "1rem" }}>
          Reload
        </button>
      </body>
    </html>
  );
}
