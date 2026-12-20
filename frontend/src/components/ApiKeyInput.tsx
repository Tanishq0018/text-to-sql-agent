"use client";

import { useState } from "react";
import { createApiKey } from "@/lib/api";

interface Props {
  apiKey: string;
  onChange: (key: string) => void;
}

export default function ApiKeyInput({ apiKey, onChange }: Props) {
  const [editing, setEditing] = useState(!apiKey);
  const [draft, setDraft] = useState(apiKey);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");

  const handleAutoCreate = async () => {
    setError("");
    setCreating(true);
    try {
      const res = await createApiKey("local-ui");
      onChange(res.key);
      setDraft(res.key);
      setEditing(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create key");
    } finally {
      setCreating(false);
    }
  };

  if (!editing && apiKey) {
    return (
      <div className="flex items-center gap-2">
        <div className="flex-1 min-w-0 flex items-center gap-2 px-3 py-2 rounded-lg bg-background/80 border border-border text-xs font-mono truncate text-zinc-300">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 shrink-0" />
          <span className="truncate">
            {apiKey.slice(0, 10)}••••••
          </span>
        </div>
        <button
          type="button"
          onClick={() => {
            setDraft(apiKey);
            setEditing(true);
          }}
          className="shrink-0 px-2.5 py-2 rounded-lg border border-border text-xs text-muted hover:text-foreground hover:bg-white/[0.04] transition-colors"
        >
          Edit
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-2">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (draft.trim()) {
            onChange(draft.trim());
            setEditing(false);
          }
        }}
        className="flex gap-1.5"
      >
        <input
          type="password"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="sk-..."
          className="flex-1 min-w-0 px-3 py-2 rounded-lg bg-background border border-border text-xs font-mono placeholder:text-zinc-600 focus:outline-none focus:border-accent"
        />
        <button
          type="submit"
          className="shrink-0 px-3 py-2 rounded-lg bg-accent text-white text-xs font-medium hover:bg-accent/90 transition-colors"
        >
          Save
        </button>
      </form>
      <button
        type="button"
        onClick={handleAutoCreate}
        disabled={creating}
        className="w-full py-1.5 px-3 rounded-lg border border-border bg-white/[0.02] hover:bg-white/[0.05] text-xs text-zinc-300 transition-colors disabled:opacity-50"
      >
        {creating ? "Generating key..." : "Generate Free Local Key"}
      </button>
      {error && <p className="text-xs text-red-400">{error}</p>}
    </div>
  );
}
