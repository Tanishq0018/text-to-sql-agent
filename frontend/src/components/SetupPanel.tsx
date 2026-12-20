"use client";

import { useState } from "react";
import { DataSource, LlmConfig, LlmProvider } from "@/lib/types";
import { loadSampleData, parseSchemaXml } from "@/lib/api";
import ApiKeyInput from "./ApiKeyInput";
import CsvUpload from "./CsvUpload";
import ConnectionForm from "./ConnectionForm";
import SchemaViewer from "./SchemaViewer";

interface Props {
  apiKey: string;
  onApiKeyChange: (key: string) => void;
  dataSource: DataSource | null;
  onDataSourceReady: (ds: DataSource | null) => void;
  llmConfig: LlmConfig;
  onLlmConfigChange: (cfg: LlmConfig) => void;
}

type Tab = "csv" | "database";

const PROVIDERS: { id: LlmProvider; label: string; hint: string; needsKey: boolean }[] = [
  { id: "auto", label: "Auto (Free Default)", hint: "Uses .env key or Local Demo", needsKey: false },
  { id: "demo", label: "Local Demo (No Key)", hint: "Runs real SQL on DuckDB", needsKey: false },
  { id: "gemini", label: "Google Gemini (Free)", hint: "gemini-3.5-flash-lite via AI Studio", needsKey: true },
  { id: "groq", label: "Groq (Free)", hint: "llama-3.3-70b-versatile", needsKey: true },
  { id: "openrouter", label: "OpenRouter (Free)", hint: "llama-3.3-70b-instruct:free", needsKey: true },
  { id: "ollama", label: "Ollama (Local)", hint: "localhost:11434 (100% offline)", needsKey: false },
];

export default function SetupPanel({
  apiKey,
  onApiKeyChange,
  dataSource,
  onDataSourceReady,
  llmConfig,
  onLlmConfigChange,
}: Props) {
  const [tab, setTab] = useState<Tab>("csv");
  const [loadingSample, setLoadingSample] = useState(false);
  const [sampleError, setSampleError] = useState("");

  const handleLoadSample = async () => {
    if (!apiKey) return;
    setSampleError("");
    setLoadingSample(true);
    try {
      const res = await loadSampleData(apiKey);
      const tables = parseSchemaXml(res.tables_schema_xml);
      onDataSourceReady({
        type: "csv",
        tablesSchemaXml: res.tables_schema_xml,
        tables,
        label: "Sample E-Commerce DB",
      });
    } catch (e) {
      setSampleError(e instanceof Error ? e.message : "Failed to load sample");
    } finally {
      setLoadingSample(false);
    }
  };

  const tabCls = (t: Tab) =>
    `flex-1 py-1.5 text-xs font-medium rounded-md transition-all ${tab === t
      ? "bg-zinc-800 text-foreground shadow-sm"
      : "text-muted hover:text-foreground"
    }`;

  const activeProviderMeta =
    PROVIDERS.find((p) => p.id === llmConfig.provider) || PROVIDERS[0];

  return (
    <div className="p-4 space-y-6">
      {/* Data Source */}
      <section>
        <div className="flex items-center justify-between mb-2.5">
          <span className="text-[11px] text-muted font-medium uppercase tracking-wider">
            Data Source
          </span>
          {dataSource && (
            <button
              onClick={() => onDataSourceReady(null)}
              className="text-xs text-muted hover:text-red-400 transition-colors"
            >
              Disconnect
            </button>
          )}
        </div>

        {!apiKey ? (
          <div className="rounded-xl border border-border bg-background/50 p-3 text-xs text-muted">
            Generating local workspace key...
          </div>
        ) : dataSource ? (
          <div className="space-y-3">
            <div className="flex items-center gap-2 px-3 py-2 rounded-xl bg-emerald-500/10 border border-emerald-500/20">
              <span className="w-2 h-2 rounded-full bg-emerald-400 shrink-0" />
              <span className="text-xs font-medium text-emerald-300 truncate">
                {dataSource.label ||
                  (dataSource.type === "csv" ? "DuckDB CSV Workspace" : "Connected Database")}
              </span>
            </div>
            <SchemaViewer tables={dataSource.tables} />
          </div>
        ) : (
          <div className="space-y-3">
            <button
              type="button"
              onClick={handleLoadSample}
              disabled={loadingSample}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-3 rounded-xl bg-accent/15 hover:bg-accent/25 border border-accent/30 text-xs font-medium text-indigo-300 transition-all disabled:opacity-50"
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={1.75}
                  d="M13 10V3L4 14h7v7l9-11h-7z"
                />
              </svg>
              {loadingSample ? "Loading Sample DB..." : "1-Click Load Sample Dataset"}
            </button>
            {sampleError && (
              <p className="text-xs text-red-400">{sampleError}</p>
            )}

            <div className="flex gap-1 p-1 bg-background rounded-lg border border-border">
              <button className={tabCls("csv")} onClick={() => setTab("csv")}>
                Upload CSV
              </button>
              <button className={tabCls("database")} onClick={() => setTab("database")}>
                Connect DB
              </button>
            </div>

            {tab === "csv" ? (
              <CsvUpload apiKey={apiKey} onUploaded={onDataSourceReady} />
            ) : (
              <ConnectionForm apiKey={apiKey} onConnected={onDataSourceReady} />
            )}
          </div>
        )}
      </section>

      {/* Free AI Provider */}
      <section className="pt-4 border-t border-border space-y-2.5">
        <div className="flex items-center justify-between">
          <span className="text-[11px] text-muted font-medium uppercase tracking-wider">
            AI Provider (Free)
          </span>
        </div>
        <select
          value={llmConfig.provider}
          onChange={(e) =>
            onLlmConfigChange({
              ...llmConfig,
              provider: e.target.value as LlmProvider,
            })
          }
          className="w-full px-3 py-2 rounded-lg bg-background border border-border text-xs text-foreground focus:outline-none focus:border-accent"
        >
          {PROVIDERS.map((p) => (
            <option key={p.id} value={p.id}>
              {p.label}
            </option>
          ))}
        </select>
        <p className="text-[11px] text-zinc-500">{activeProviderMeta.hint}</p>

        {activeProviderMeta.needsKey && (
          <input
            type="password"
            value={llmConfig.apiKey}
            onChange={(e) =>
              onLlmConfigChange({ ...llmConfig, apiKey: e.target.value })
            }
            placeholder={`Optional ${activeProviderMeta.label.split(" ")[0]} API key`}
            className="w-full px-3 py-2 rounded-lg bg-background border border-border text-xs font-mono placeholder:text-zinc-600 focus:outline-none focus:border-accent"
          />
        )}
      </section>

      {/* Workspace API Key */}
      <section className="pt-4 border-t border-border">
        <label className="block text-[11px] text-muted font-medium uppercase tracking-wider mb-2">
          Workspace Key
        </label>
        <ApiKeyInput apiKey={apiKey} onChange={onApiKeyChange} />
      </section>
    </div>
  );
}
