export type ChatMode = "generate" | "explain" | "optimize";

export type LlmProvider =
  | "auto"
  | "demo"
  | "gemini"
  | "groq"
  | "openrouter"
  | "ollama"
  | "anthropic";

export interface LlmConfig {
  provider: LlmProvider;
  model: string;
  apiKey: string;
}

export interface SchemaColumn {
  name: string;
  data_type: string;
}

export interface SchemaTable {
  name: string;
  columns: SchemaColumn[];
}

export type DataSource =
  | {
      type: "csv";
      tablesSchemaXml: string;
      tables: SchemaTable[];
      label?: string;
    }
  | {
      type: "connection";
      connectionId: string;
      tables: SchemaTable[];
      label?: string;
    };

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  sql?: string;
  results?: Record<string, unknown>[];
}
