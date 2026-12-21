export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ||
  "http://localhost:8000";

async function parseError(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
    if (Array.isArray(data?.detail)) {
      return data.detail.map((d: { msg?: string }) => d.msg || "").join(", ");
    }
    return data?.message || `Request failed (${res.status})`;
  } catch {
    return `Request failed (${res.status})`;
  }
}

export async function createApiKey(
  name = "local-dev"
): Promise<{ id: string; key: string; key_prefix: string; name: string }> {
  const res = await fetch(`${API_BASE_URL}/v1/api/keys`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function uploadCsv(
  apiKey: string,
  files: File[]
): Promise<{ tables_schema_xml: string }> {
  const form = new FormData();
  for (const file of files) {
    form.append("files", file);
  }
  const res = await fetch(`${API_BASE_URL}/v1/api/data/upload`, {
    method: "POST",
    headers: { "X-API-Key": apiKey },
    body: form,
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function loadSampleData(
  apiKey: string
): Promise<{ tables_schema_xml: string }> {
  const res = await fetch(`${API_BASE_URL}/v1/api/data/sample`, {
    method: "POST",
    headers: { "X-API-Key": apiKey },
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function createConnection(
  apiKey: string,
  payload: {
    name: string;
    connector_type: "postgres" | "mysql";
    config: Record<string, unknown>;
  }
): Promise<{ id: string; schema_xml?: string }> {
  const res = await fetch(`${API_BASE_URL}/v1/api/connections`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": apiKey,
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export function getChatStreamUrl(userId: string, threadId: string): string {
  return `${API_BASE_URL}/v1/api/stream/${userId}/${threadId}`;
}

export function parseSchemaXml(xml: string): {
  name: string;
  columns: { name: string; data_type: string }[];
}[] {
  const parser = new DOMParser();
  const doc = parser.parseFromString(xml, "text/xml");
  const tables: {
    name: string;
    columns: { name: string; data_type: string }[];
  }[] = [];
  for (const tbl of Array.from(doc.querySelectorAll("table"))) {
    const name = tbl.getAttribute("name") || "";
    const columns = Array.from(tbl.querySelectorAll("column")).map((col) => ({
      name: col.getAttribute("name") || "",
      data_type: col.getAttribute("data_type") || "",
    }));
    tables.push({ name, columns });
  }
  return tables;
}
