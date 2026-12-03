"use client";

import { createContext, Fragment, useCallback, useContext, useEffect, useState, useSyncExternalStore } from "react";
import type { ShoppingIntent } from "@/lib/api";
import { getServerSessionSnapshot, getSession, getSessionSnapshot, isAuthChanging, logout, refreshPeerSession, subscribeAuthChanges, subscribeSession, type SessionSnapshot } from "@/lib/session";
import { ErrorState } from "./ErrorState";
import { LoadingState } from "./LoadingState";

type Replay = { id: string; epoch: number; intent: ShoppingIntent };
type AccountContextValue = SessionSnapshot & {
  replay: Replay | null;
  replaySearch: (intent: ShoppingIntent) => void;
  clearReplay: () => void;
  logout: () => Promise<void>;
};
const AccountContext = createContext<AccountContextValue | null>(null);

export function AccountProvider({ children }: { children: React.ReactNode }) {
  const session = useSyncExternalStore(subscribeSession, getSessionSnapshot, getServerSessionSnapshot);
  const [replay, setReplay] = useState<Replay | null>(null);
  useEffect(() => { void getSession().catch(() => {}); }, []);
  useEffect(() => {
    const channel = typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel("saleai-auth");
    const unsubscribe = subscribeAuthChanges(() => channel?.postMessage({ type: "changed", nonce: crypto.randomUUID() }));
    if (channel) channel.onmessage = (event: MessageEvent<unknown>) => {
      if (!event.data || typeof event.data !== "object" || !("type" in event.data) || event.data.type !== "changed") return;
      void refreshPeerSession().catch(() => {});
    };
    const refresh = () => {
      if (document.visibilityState === "visible" && !isAuthChanging()) void getSession(true).catch(() => {});
    };
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => { unsubscribe(); channel?.close(); window.removeEventListener("focus", refresh); document.removeEventListener("visibilitychange", refresh); };
  }, []);
  useEffect(() => { setReplay(null); }, [session.epoch]);
  const replaySearch = useCallback((intent: ShoppingIntent) => {
    setReplay({ id: crypto.randomUUID(), epoch: getSessionSnapshot().epoch, intent: structuredClone(intent) });
  }, []);
  const clearReplay = useCallback(() => setReplay(null), []);
  return (
    <AccountContext.Provider value={{ ...session, replay, replaySearch, clearReplay, logout }}>
      {session.status === "loading" ? (
        <main className="mx-auto w-full max-w-lg p-4"><LoadingState title="Đang kiểm tra phiên đăng nhập…" /></main>
      ) : session.status === "error" ? (
        <main className="mx-auto w-full max-w-lg p-4"><ErrorState message={session.error ?? "Chưa kiểm tra được phiên đăng nhập."} onRetry={() => void getSession(true).catch(() => {})} /></main>
      ) : (
        <Fragment key={session.epoch}>
          {session.error ? <p role="status" className="bg-amber-50 px-4 py-2 text-center text-sm text-amber-950">{session.error}</p> : null}
          {children}
        </Fragment>
      )}
    </AccountContext.Provider>
  );
}
export function useAccount(): AccountContextValue {
  const context = useContext(AccountContext);
  if (!context) throw new Error("Thiếu AccountProvider.");
  return context;
}
