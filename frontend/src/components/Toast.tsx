import { createContext, ReactNode, useCallback, useContext, useState } from "react";

type Kind = "success" | "error" | "warning";
interface Item { id: number; kind: Kind; text: string }
const Ctx = createContext<(kind: Kind, text: string) => void>(() => {});
export const useToast = () => useContext(Ctx);

const STYLE: Record<Kind, string> = {
  success: "bg-emerald-50 border-emerald-300 text-emerald-900",
  error: "bg-red-50 border-red-300 text-red-900",
  warning: "bg-amber-50 border-amber-300 text-amber-900",
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Item[]>([]);
  const push = useCallback((kind: Kind, text: string) => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x, { id, kind, text }]);
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), kind === "success" ? 3500 : 8000);
  }, []);
  return (
    <Ctx.Provider value={push}>
      {children}
      <div className="fixed top-4 right-4 z-[60] space-y-2 w-96 max-w-[90vw]" role="status" aria-live="polite">
        {items.map((i) => (
          <div key={i.id} className={`border rounded px-4 py-3 text-sm shadow ${STYLE[i.kind]} flex justify-between gap-3`}>
            <span>{i.text}</span>
            <button className="opacity-60 hover:opacity-100" aria-label="Dismiss"
              onClick={() => setItems((x) => x.filter((y) => y.id !== i.id))}>x</button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}
