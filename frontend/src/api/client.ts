// Typed client for the FastAPI backend (app/api/main.py).

export type Stage = "profile" | "hikes" | "food" | "recipe" | "done";

export interface Hike {
  name: string;
  distance_km: number | null;
  gain_m: number | null;
  start_lat: number | null;
  start_lon: number | null;
  summary: string;
  osm_relation_id?: number | null;
}

/** Conversation state: held here, sent with every message, returned updated. */
export interface PlanState {
  stage: Stage;
  location: string | null;
  difficulty: "easy" | "moderate" | "hard" | null;
  experience: "beginner" | "intermediate" | "experienced" | null;
  age: number | null;
  search_radius_km?: number | null;
  weather_summary: string | null;
  hikes: Hike[];
  selected_hike: Hike | null;
  food_preferences: string | null;
  eateries: string | null;
  dish: string | null;
  recipe: string | null;
}

export const INITIAL_PLAN: PlanState = {
  stage: "profile",
  location: null,
  difficulty: null,
  experience: null,
  age: null,
  weather_summary: null,
  hikes: [],
  selected_hike: null,
  food_preferences: null,
  eateries: null,
  dish: null,
  recipe: null,
};

export interface StepResponse {
  reply: string;
  state: PlanState;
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

export function step(message: string, state: PlanState): Promise<StepResponse> {
  return postJson("/api/step", { message, state });
}
