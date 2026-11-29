import { useUi } from "../stores/ui";

export function Toasts() {
  const toasts = useUi((s) => s.toasts);
  const dismiss = useUi((s) => s.dismissToast);

  return (
    <div
      aria-live="assertive"
      className="pointer-events-none fixed right-4 bottom-4 z-50 flex max-w-sm flex-col gap-2"
    >
      {toasts.map((t) => (
        <div
          key={t.id}
          role="alert"
          className="pointer-events-auto flex items-start gap-3 rounded-lg border border-red-200 bg-white px-4 py-3 text-sm text-stone-800 shadow-lg dark:border-red-900 dark:bg-stone-800 dark:text-stone-100"
        >
          <span className="flex-1">{t.message}</span>
          <button
            type="button"
            className="text-stone-400 hover:text-stone-700"
            aria-label="Dismiss"
            onClick={() => dismiss(t.id)}
          >
            ×
          </button>
        </div>
      ))}
    </div>
  );
}
