"use client";

import { useState, useRef } from "react";
import { ChatMode } from "@/lib/types";

interface Props {
  onSend: (content: string, mode: ChatMode) => void;
  disabled: boolean;
  streaming: boolean;
  onStop: () => void;
}

const MODES: { id: ChatMode; label: string }[] = [
  { id: "generate", label: "Generate SQL" },
  { id: "explain", label: "Explain" },
  { id: "optimize", label: "Optimize" },
];

export default function ChatInput({ onSend, disabled, streaming, onStop }: Props) {
  const [text, setText] = useState("");
  const [mode, setMode] = useState<ChatMode>("generate");
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const handleSubmit = () => {
    const trimmed = text.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed, mode);
    setText("");
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }
  };

  return (
    <div className="px-4 pb-4 pt-2">
      <div className="max-w-4xl mx-auto rounded-2xl border border-border bg-card/90 backdrop-blur-md shadow-lg p-3 space-y-2.5">
        <div className="flex items-center gap-1.5">
          {MODES.map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => setMode(m.id)}
              className={`px-2.5 py-1 rounded-lg text-xs font-medium transition-all ${
                mode === m.id
                  ? "bg-accent/20 text-indigo-300 border border-accent/30"
                  : "text-muted hover:text-foreground hover:bg-white/[0.04]"
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>

        <div className="flex gap-2 items-end">
          <textarea
            ref={textareaRef}
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              e.target.style.height = "auto";
              e.target.style.height = Math.min(e.target.scrollHeight, 160) + "px";
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSubmit();
              }
            }}
            placeholder={
              disabled && !streaming
                ? "Load sample dataset or upload CSV in the sidebar to start..."
                : mode === "generate"
                ? "Ask a question about your data in plain English..."
                : mode === "explain"
                ? "Paste a SQL query to explain..."
                : "Paste a SQL query to optimize..."
            }
            disabled={disabled && !streaming}
            rows={1}
            className="flex-1 resize-none px-3 py-2 rounded-xl bg-background/80 border border-border text-sm placeholder:text-zinc-600 focus:outline-none focus:border-accent disabled:opacity-50"
          />

          {streaming ? (
            <button
              type="button"
              onClick={onStop}
              className="shrink-0 px-4 py-2 rounded-xl bg-red-500/20 text-red-400 border border-red-500/30 text-sm font-medium hover:bg-red-500/30 transition-colors"
            >
              Stop
            </button>
          ) : (
            <button
              type="button"
              onClick={handleSubmit}
              disabled={disabled || !text.trim()}
              className="shrink-0 px-4 py-2 rounded-xl bg-accent text-white text-sm font-medium hover:bg-accent/90 disabled:opacity-30 transition-all"
            >
              Ask
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
