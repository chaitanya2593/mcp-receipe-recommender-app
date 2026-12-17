import { FormEvent, useEffect, useRef, useState } from "react";
import { INITIAL_PLAN, PlanState, step } from "./api/client";
import { Avatar, ChatMessage, Message } from "./components/ChatMessage";
import { Header } from "./components/Header";

const GREETING: Message = {
  role: "assistant",
  content:
    "Hi hiker! 🥾 Where would you like to hike, and what are you looking for? " +
    "Tell me the **area**, **difficulty**, your **experience** and **age** — for example: " +
    "*moderate hike near Garmisch, intermediate, 34*.",
};

interface Choice {
  label: string;
  message: string;
}

function choicesFor(plan: PlanState): Choice[] {
  switch (plan.stage) {
    case "profile":
      if (!plan.difficulty) {
        return [
          { label: "🌿 Easy", message: "easy" },
          { label: "⛰️ Moderate", message: "moderate" },
          { label: "🏔️ Hard", message: "hard" },
        ];
      }
      if (!plan.experience) {
        return [
          { label: "Beginner", message: "beginner" },
          { label: "Intermediate", message: "intermediate" },
          { label: "Experienced", message: "experienced" },
        ];
      }
      return [];
    case "hikes":
      return plan.hikes.map((h, i) => ({ label: `${i + 1}. ${h.name}`, message: String(i + 1) }));
    case "food":
      return [
        { label: "🛖 Mountain hut", message: "a mountain hut" },
        { label: "🥗 Vegetarian", message: "vegetarian" },
        { label: "Skip", message: "skip" },
      ];
    case "recipe":
      return [
        { label: "👩‍🍳 Surprise me", message: "surprise me" },
        { label: "No thanks", message: "no thanks" },
      ];
    default:
      return [];
  }
}

/** What the backend is (probably) doing while a request runs, shown in the typing bubble. */
function busyStatus(plan: PlanState): string {
  switch (plan.stage) {
    case "profile": {
      const radius = Math.max(plan.search_radius_km ?? 15, 15);
      return `Checking the weather and searching marked trails within ${radius} km… big cities can take up to a minute`;
    }
    case "hikes":
    case "food":
      return "Looking for places to eat along the route…";
    case "recipe":
      return "Cooking up a recipe…";
    default:
      return "Thinking…";
  }
}

export default function App() {
  const [messages, setMessages] = useState<Message[]>([GREETING]);
  const [plan, setPlan] = useState<PlanState>(INITIAL_PLAN);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  const say = (content: string) => setMessages((m) => [...m, { role: "assistant", content }]);

  async function send(text: string) {
    const trimmed = text.trim();
    if (!trimmed || busy) return;
    setMessages((m) => [...m, { role: "user", content: trimmed }]);
    setInput("");
    setStatus(busyStatus(plan));
    setBusy(true);
    try {
      const res = await step(trimmed, plan);
      setPlan(res.state);
      say(res.reply);
    } catch (err) {
      say(`⚠️ Something went wrong: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void send(input);
  }

  function reset() {
    setMessages([GREETING]);
    setPlan(INITIAL_PLAN);
    setInput("");
  }

  const choices = busy ? [] : choicesFor(plan);

  return (
    <div className="page">
      <div className="card">
        <Header />

        <main className="chat">
          {messages.map((m, i) => (
            <ChatMessage key={i} {...m} />
          ))}
          {busy && (
            <div className="msg-row assistant">
              <Avatar role="assistant" />
              <div className="bubble assistant typing">
                <span /><span /><span />
                {status && <em className="status">{status}</em>}
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </main>

        {choices.length > 0 && (
          <div className="choices">
            {choices.map((c) => (
              <button key={c.message} type="button" onClick={() => void send(c.message)}>
                {c.label}
              </button>
            ))}
          </div>
        )}

        <form className="composer" onSubmit={onSubmit}>
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Type your message…"
            disabled={busy}
            autoFocus
          />
          <button type="submit" disabled={busy || !input.trim()}>Send</button>
          <button type="button" className="ghost" onClick={reset} disabled={busy} title="New plan">
            ↺
          </button>
        </form>
      </div>

      <footer className="footer">
        Built by{" "}
        <a href="https://www.linkedin.com/in/v-s-chaitanya-madduri-2886447a/" target="_blank" rel="noreferrer">
          Chaitanya Madduri
        </a>
        . Powered by React + FastAPI + LangChain + LangGraph + MCP.
      </footer>
    </div>
  );
}
