export function AccessDenied() {
  return (
    <div role="alert" className="rounded-md border border-amber-400 bg-amber-50 p-6">
      <h2 className="text-lg font-semibold">Access denied</h2>
      <p className="mt-1 text-sm">Your account does not have the AI Reviewer permission needed for this portal.</p>
    </div>
  );
}
