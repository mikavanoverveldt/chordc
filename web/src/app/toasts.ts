import { useCallback, useState } from "react";
import type { Toast, ToastKind } from "./types";

export function useToasts() {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) =>
      prev.map((toast) => (toast.id === id ? { ...toast, leaving: true } : toast)),
    );
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((toast) => toast.id !== id));
    }, 150);
  }, []);

  const toast = useCallback(
    (message: string, kind: ToastKind = "info", action?: Toast["action"]) => {
      const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev.slice(-4), { id, kind, message, action }]);
      return id; // ToastHost times it out, so hover and focus can pause it.
    },
    [],
  );

  return { toasts, toast, dismissToast };
}

export type ShowToast = ReturnType<typeof useToasts>["toast"];

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
