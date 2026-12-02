import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col items-center justify-center gap-3 p-6 text-center">
      <p className="text-sm font-bold tracking-widest text-brand">404</p>
      <h1 className="text-2xl font-semibold">Page not found</h1>
      <p className="text-sm text-text-muted">The page doesn&apos;t exist, or you don&apos;t have access to it.</p>
      <Link href="/" className="rounded-md bg-brand px-4 py-2 text-sm font-medium text-on-brand">
        Go to dashboard
      </Link>
    </main>
  );
}
