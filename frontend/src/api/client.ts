// Typed client for the FastAPI backend (app/api/main.py).

export type Action = "order" | "prepare";

export interface ExtractResponse {
  item_name: string;
  place: string;
}

export interface RunResponse {
  item_name: string;
  place: string;
  action: Action | null;
  weather: { conditions: string | null };
  clarification_needed: boolean;
  supervisor_prompt?: string | null;
  recipe?: string | null;
  places?: string | null;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
    this.name = "ApiError";
  }
}

async function postJson<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    let message = res.statusText || `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") message = data.detail;
    } catch {
      // non-JSON error body — keep status text
    }
    throw new ApiError(res.status, message);
  }
  return res.json() as Promise<T>;
}

export function extractItemPlace(text: string, defaultCity = "Munich"): Promise<ExtractResponse> {
  return postJson("/api/extract", { text, default_city: defaultCity });
}

export function runRecipe(itemName: string, place: string, action: Action | null): Promise<RunResponse> {
  return postJson("/api/run", { item_name: itemName, place, action });
}
