"use client";

import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Message } from "@/lib/types";

interface Props {
  message: Message;
}

function SqlBlock({ sql }: { sql: string }) {
  const [open, setOpen] = useState(true);
  const [copied, setCopied] = useState(false);

  const handleCopy = (e: React.MouseEvent) => {
    e.stopPropagation();
    navigator.clipboard.writeText(sql);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="my-2 rounded-xl border border-border bg-zinc-950/90 overflow-hidden">
      <div
        role="button"
        tabIndex={0}
        onClick={() => setOpen(!open)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") setOpen(!open);
        }}
        className="w-full flex items-center gap-2 px-3 py-2 text-xs text-muted bg-white/[0.03] hover:bg-white/[0.05] transition-colors cursor-pointer select-none"
      >
        <svg className="w-3.5 h-3.5 text-indigo-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4" />
        </svg>
        <span className="font-medium text-zinc-300">SQL Query</span>
        <div className="ml-auto flex items-center gap-2">
          <button
            type="button"
            onClick={handleCopy}
            className="px-2 py-0.5 rounded bg-white/[0.06] hover:bg-white/[0.12] text-[11px] text-zinc-300 transition-colors"
          >
            {copied ? "Copied" : "Copy"}
          </button>
          <svg
            className={`w-3.5 h-3.5 transition-transform ${open ? "rotate-180" : ""}`}
            fill="currentColor"
            viewBox="0 0 20 20"
          >
            <path
              fillRule="evenodd"
              d="M5.23 7.21a.75.75 0 011.06.02L10 11.168l3.71-3.938a.75.75 0 111.08 1.04l-4.25 4.5a.75.75 0 01-1.08 0l-4.25-4.5a.75.75 0 01.02-1.06z"
              clipRule="evenodd"
            />
          </svg>
        </div>
      </div>
      {open && (
        <pre className="p-3.5 text-xs font-mono overflow-x-auto text-indigo-200/90 leading-relaxed">
          {sql}
        </pre>
      )}
    </div>
  );
}

function downloadCsv(results: Record<string, unknown>[]) {
  if (!results.length) return;
  const cols = Object.keys(results[0]);
  const escape = (v: unknown) => {
    const s = String(v ?? "");
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const lines = [
    cols.map(escape).join(","),
    ...results.map((r) => cols.map((c) => escape(r[c])).join(",")),
  ];
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "query-results.csv";
  a.click();
  URL.revokeObjectURL(url);
}

function ResultsTable({ results }: { results: Record<string, unknown>[] }) {
  if (!results.length) {
    return <p className="text-xs text-muted italic py-1">Query returned 0 rows.</p>;
  }
  const cols = Object.keys(results[0]);
  return (
    <div className="my-2 rounded-xl border border-border bg-zinc-950/70 overflow-hidden">
      <div className="flex items-center justify-between px-3 py-1.5 bg-white/[0.03] border-b border-border">
        <span className="text-[11px] font-medium text-muted">
          {results.length} row{results.length !== 1 ? "s" : ""}
        </span>
        <button
          type="button"
          onClick={() => downloadCsv(results)}
          className="text-[11px] text-indigo-300 hover:text-indigo-200 transition-colors"
        >
          Export CSV
        </button>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="bg-white/[0.02]">
              {cols.map((c) => (
                <th
                  key={c}
                  className="px-3 py-2 text-left font-medium text-zinc-400 whitespace-nowrap font-mono text-[11px]"
                >
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {results.slice(0, 25).map((row, i) => (
              <tr
                key={i}
                className="border-t border-border hover:bg-white/[0.03] transition-colors"
              >
                {cols.map((c) => (
                  <td
                    key={c}
                    className="px-3 py-1.5 whitespace-nowrap text-zinc-200 font-mono text-[11px]"
                  >
                    {String(row[c] ?? "")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {results.length > 25 && (
        <p className="px-3 py-1.5 text-[11px] text-muted border-t border-border bg-white/[0.02]">
          Showing first 25 of {results.length} rows
        </p>
      )}
    </div>
  );
}

export default function MessageBubble({ message }: Props) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[80%] px-4 py-2.5 rounded-2xl rounded-br-sm bg-accent text-white text-sm leading-relaxed shadow-sm">
          {message.content}
        </div>
      </div>
    );
  }

  return (
    <div className="flex justify-start">
      <div className="w-full max-w-[90%] space-y-2">
        {message.sql && <SqlBlock sql={message.sql} />}
        {message.results && message.results.length > 0 && (
          <ResultsTable results={message.results} />
        )}
        {message.content && (
          <div className="prose prose-invert prose-sm max-w-none text-sm leading-relaxed text-zinc-200 rounded-2xl rounded-tl-sm bg-card border border-border px-4 py-3">
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              components={{
                table: ({ children, ...props }) => (
                  <div className="overflow-x-auto my-2">
                    <table className="w-full text-xs border-collapse" {...props}>
                      {children}
                    </table>
                  </div>
                ),
                code: ({ children, className, ...props }) => (
                  <code
                    className={`font-mono text-xs px-1.5 py-0.5 rounded bg-zinc-800/80 text-indigo-200 ${className || ""}`}
                    {...props}
                  >
                    {children}
                  </code>
                ),
              }}
            >
              {message.content}
            </ReactMarkdown>
          </div>
        )}
      </div>
    </div>
  );
}
