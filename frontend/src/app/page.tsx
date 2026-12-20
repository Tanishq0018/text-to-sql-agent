"use client";

import { useState, useCallback, useEffect } from "react";
import { DataSource, LlmConfig } from "@/lib/types";
import { createApiKey } from "@/lib/api";
import SetupPanel from "@/components/SetupPanel";
import ChatWindow from "@/components/ChatWindow";

export default function Home() {
  const [apiKey, setApiKey] = useState("");
  const [dataSource, setDataSource] = useState<DataSource | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [llmConfig, setLlmConfig] = useState<LlmConfig>({
    provider: "auto",
    model: "",
    apiKey: "",
  });

  useEffect(() => {
    const saved = localStorage.getItem("sql-agent-api-key") || "";
    if (saved) {
      setApiKey(saved);
    } else {
      createApiKey("auto-local")
        .then((res) => {
          setApiKey(res.key);
          localStorage.setItem("sql-agent-api-key", res.key);
        })
        .catch(() => {
          // Backend might not be up yet; user can generate manually
        });
    }

    const savedLlm = localStorage.getItem("sql-agent-llm-config");
    if (savedLlm) {
      try {
        setLlmConfig(JSON.parse(savedLlm));
      } catch {
        // ignore
      }
    }
  }, []);

  const handleApiKeyChange = useCallback((key: string) => {
    setApiKey(key);
    localStorage.setItem("sql-agent-api-key", key);
  }, []);

  const handleLlmConfigChange = useCallback((cfg: LlmConfig) => {
    setLlmConfig(cfg);
    localStorage.setItem("sql-agent-llm-config", JSON.stringify(cfg));
  }, []);

  return (
    <div className="flex h-full bg-background text-foreground">
      {/* Mobile sidebar toggle */}
      <button
        onClick={() => setSidebarOpen(!sidebarOpen)}
        className="fixed top-2.5 left-3 z-50 md:hidden rounded-lg bg-card border border-border p-2 text-muted hover:text-foreground transition-colors"
      >
        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={2}
            d={sidebarOpen ? "M6 18L18 6M6 6l12 12" : "M4 6h16M4 12h16M4 18h16"}
          />
        </svg>
      </button>

      {/* Sidebar */}
      <aside
        className={`${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        } fixed md:static inset-y-0 left-0 z-40 w-80 border-r border-border bg-card flex flex-col transition-transform md:translate-x-0`}
      >
        <div className="px-4 py-3.5 border-b border-border flex items-center gap-2.5">
          <div className="w-7 h-7 rounded-lg bg-accent/20 border border-accent/40 flex items-center justify-center text-indigo-400 font-mono text-xs font-bold">
            SQL
          </div>
          <div>
            <h1 className="text-sm font-semibold tracking-tight">SQL Agent</h1>
            <p className="text-[11px] text-muted">Free Local & Cloud AI Workspace</p>
          </div>
        </div>
        <div className="flex-1 overflow-y-auto">
          <SetupPanel
            apiKey={apiKey}
            onApiKeyChange={handleApiKeyChange}
            dataSource={dataSource}
            onDataSourceReady={setDataSource}
            llmConfig={llmConfig}
            onLlmConfigChange={handleLlmConfigChange}
          />
        </div>
      </aside>

      {/* Backdrop for mobile */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/60 backdrop-blur-xs md:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Main chat area */}
      <main className="flex-1 flex flex-col min-w-0">
        <ChatWindow apiKey={apiKey} dataSource={dataSource} llmConfig={llmConfig} />
      </main>
    </div>
  );
}
