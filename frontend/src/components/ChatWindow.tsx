"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import { Message, DataSource, ChatMode, LlmConfig } from "@/lib/types";
import { getChatStreamUrl } from "@/lib/api";
import { streamSSE } from "@/lib/sse";
import ChatInput from "./ChatInput";
import MessageBubble from "./MessageBubble";

interface Props {
  apiKey: string;
  dataSource: DataSource | null;
  llmConfig: LlmConfig;
}

function generateId() {
  return crypto.randomUUID();
}

const STARTER_PROMPTS = [
  "Show top 5 orders by total_amount",
  "Count customers by tier",
  "What is the average order total_amount?",
  "Show all products in sample_products",
];

export default function ChatWindow({ apiKey, dataSource, llmConfig }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const userIdRef = useRef(generateId());
  const threadIdRef = useRef(generateId());

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages]);

  const handleSend = useCallback(
    async (content: string, mode: ChatMode) => {
      if (!apiKey || !dataSource) return;

      const userMsg: Message = { id: generateId(), role: "user", content };
      const assistantMsg: Message = { id: generateId(), role: "assistant", content: "" };

      setMessages((prev) => [...prev, userMsg, assistantMsg]);
      setStreaming(true);
      setError("");

      const controller = new AbortController();
      abortRef.current = controller;

      const body: Record<string, unknown> = {
        content,
        mode,
        chat_model_settings: {
          provider: llmConfig.provider,
          primary_model: llmConfig.model || "",
          secondary_model: "",
          llm_api_key: llmConfig.apiKey || null,
        },
      };
      if (dataSource.type === "connection") {
        body.connection_id = dataSource.connectionId;
      } else {
        body.tables_schema_xml = dataSource.tablesSchemaXml;
      }

      const url = getChatStreamUrl(userIdRef.current, threadIdRef.current);

      let currentText = "";
      let currentSql = "";
      let currentResults: Record<string, unknown>[] = [];
      let blockType = "";
      let toolInputBuffer = "";

      try {
        for await (const event of streamSSE(url, body, apiKey, controller.signal)) {
          const parsed = JSON.parse(event.data);

          switch (event.event) {
            case "block-start": {
              blockType = typeof parsed === "string" ? parsed : String(parsed);
              if (blockType === "tool-input") {
                toolInputBuffer = "";
              }
              break;
            }
            case "text": {
              const delta = typeof parsed === "string" ? parsed : String(parsed);
              currentText += delta;
              setMessages((prev) => {
                const updated = [...prev];
                const last = updated[updated.length - 1];
                if (last.role === "assistant") {
                  updated[updated.length - 1] = {
                    ...last,
                    content: currentText,
                    sql: currentSql || undefined,
                    results: currentResults.length ? currentResults : undefined,
                  };
                }
                return updated;
              });
              break;
            }
            case "tool-input": {
              const delta = typeof parsed === "string" ? parsed : String(parsed);
              toolInputBuffer += delta;
              break;
            }
            case "tool-output": {
              const outputStr = typeof parsed === "string" ? parsed : JSON.stringify(parsed);
              try {
                const toolResult = JSON.parse(outputStr);
                if (toolResult.results) {
                  currentResults = toolResult.results;
                }
              } catch {
                // non-JSON tool output
              }
              break;
            }
            case "block-end": {
              if (blockType === "tool-input" && toolInputBuffer) {
                try {
                  const toolInput = JSON.parse(toolInputBuffer);
                  if (toolInput.query) {
                    currentSql = toolInput.query;
                  }
                } catch {
                  // malformed tool input JSON
                }
              }
              setMessages((prev) => {
                const updated = [...prev];
                const last = updated[updated.length - 1];
                if (last.role === "assistant") {
                  updated[updated.length - 1] = {
                    ...last,
                    content: currentText,
                    sql: currentSql || undefined,
                    results: currentResults.length ? currentResults : undefined,
                  };
                }
                return updated;
              });
              blockType = "";
              break;
            }
            case "error": {
              const errMsg = parsed.error || "An error occurred";
              setError(errMsg);
              break;
            }
            case "complete":
              break;
          }
        }
      } catch (e) {
        if ((e as Error).name !== "AbortError") {
          setError(e instanceof Error ? e.message : "Stream failed");
        }
      } finally {
        setStreaming(false);
        abortRef.current = null;
      }
    },
    [apiKey, dataSource, llmConfig]
  );

  const handleStop = () => {
    abortRef.current?.abort();
  };

  const handleNewChat = () => {
    setMessages([]);
    setError("");
    threadIdRef.current = generateId();
  };

  const isReady = !!apiKey && !!dataSource;

  return (
    <div className="flex flex-col h-full ambient-glow">
      {/* Header */}
      <header className="flex items-center justify-between px-5 py-3.5 border-b border-border bg-card/60 backdrop-blur-md">
        <div className="flex items-center gap-2.5 pl-10 md:pl-0">
          <div
            className={`w-2 h-2 rounded-full ${
              isReady ? "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.6)]" : "bg-zinc-600"
            }`}
          />
          <span className="text-xs font-medium text-zinc-300">
            {!apiKey
              ? "Initializing workspace..."
              : !dataSource
              ? "No data source connected"
              : `${dataSource.tables.length} table${dataSource.tables.length !== 1 ? "s" : ""} ready`}
          </span>
          <span className="hidden sm:inline-flex items-center px-2 py-0.5 rounded-full text-[11px] bg-white/[0.05] border border-border text-muted">
            {llmConfig.provider === "auto" ? "Auto Free" : llmConfig.provider}
          </span>
        </div>
        {messages.length > 0 && (
          <button
            onClick={handleNewChat}
            className="px-2.5 py-1 rounded-lg text-xs text-muted hover:text-foreground hover:bg-white/[0.05] transition-colors"
          >
            New chat
          </button>
        )}
      </header>

      {/* Messages */}
      <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 py-6">
        <div className="max-w-4xl mx-auto space-y-5">
          {messages.length === 0 && (
            <div className="flex flex-col items-center justify-center min-h-[55vh] text-center px-4">
              <div className="w-12 h-12 rounded-2xl bg-accent/15 border border-accent/30 flex items-center justify-center mb-4">
                <svg className="w-6 h-6 text-indigo-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={1.75}
                    d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4"
                  />
                </svg>
              </div>
              <h2 className="text-xl font-semibold tracking-tight text-foreground">
                Ask your database anything
              </h2>
              <p className="text-sm text-muted mt-1.5 max-w-md">
                {isReady
                  ? "Ask in plain English to generate, execute, explain, or optimize SQL queries."
                  : "Click '1-Click Load Sample Dataset' or upload a CSV in the sidebar to begin."}
              </p>

              {isReady && (
                <div className="mt-6 flex flex-wrap justify-center gap-2 max-w-xl">
                  {STARTER_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => handleSend(prompt, "generate")}
                      className="px-3 py-1.5 rounded-full text-xs text-zinc-300 bg-white/[0.04] hover:bg-white/[0.09] border border-border transition-all"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {messages.map((msg) => (
            <MessageBubble key={msg.id} message={msg} />
          ))}

          {streaming && (
            <div className="flex items-center gap-2 text-xs text-muted px-1">
              <span className="inline-flex gap-1">
                <span className="w-1.5 h-1.5 bg-indigo-400 rounded-full animate-bounce" style={{ animationDelay: "0ms" }} />
                <span className="w-1.5 h-1.5 bg-indigo-400 rounded-full animate-bounce" style={{ animationDelay: "150ms" }} />
                <span className="w-1.5 h-1.5 bg-indigo-400 rounded-full animate-bounce" style={{ animationDelay: "300ms" }} />
              </span>
              <span>Thinking & querying...</span>
            </div>
          )}
        </div>
      </div>

      {error && (
        <div className="max-w-4xl mx-auto w-full px-4 mb-2">
          <div className="px-3.5 py-2.5 rounded-xl bg-red-500/10 border border-red-500/20 text-xs text-red-400">
            {error}
          </div>
        </div>
      )}

      <ChatInput
        onSend={handleSend}
        disabled={!isReady}
        streaming={streaming}
        onStop={handleStop}
      />
    </div>
  );
}
