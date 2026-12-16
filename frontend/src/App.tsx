import { FormEvent, useEffect, useRef, useState } from "react";
import { Action, extractItemPlace, runRecipe } from "./api/client";
import { Avatar, ChatMessage, Message } from "./components/ChatMessage";
import { Header } from "./components/Header";

const DEFAULT_CITY = "Munich";

interface Pending {
  itemName: string;
  place: string;
}

const GREETING: Message = {
  role: "assistant",
  content: "Hi! Tell me what you want and where (example: **pizza in Berlin**).",
};

function summary(itemName: string, place: string, weatherLabel: string, conditions: string | null): string {
  return `**Item:** ${itemName}  \n**City:** ${place}  \n**${weatherLabel}:** ${conditions ?? "Unknown"}\n\n`;
}

export default function App() {
  const [messages, setMessages] = useState<Message[]>([GREETING]);
  const [pending, setPending] = useState<Pending | null>(null);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  const say = (content: string) => setMessages((m) => [...m, { role: "assistant", content }]);

  async function startRequest(text: string) {
    const { item_name, place } = await extractItemPlace(text, DEFAULT_CITY);
    const itemName = item_name.trim();
    const city = place.trim() || DEFAULT_CITY;
    if (!itemName) {
      say("Please tell me an item and city, for example: **ramen in Tokyo**.");
      return;
    }
    setPending({ itemName, place: city });
    const pre = await runRecipe(itemName, city, null);
    const prompt =
      pre.supervisor_prompt ??
      `Got it - you want '${itemName}' in ${city}. Would you like to **order** or **prepare**?`;
    say(summary(itemName, city, "Weather context", pre.weather.conditions) + prompt);
  }

  async function finishRequest(p: Pending, action: Action) {
    const result = await runRecipe(p.itemName, p.place, action);
    const head = summary(p.itemName, p.place, "Weather", result.weather.conditions);
    say(
      action === "prepare"
        ? `${head}**Recipe:**\n\n${result.recipe ?? "No recipe generated."}`
        : `${head}**Places to order/buy nearby:**\n\n${result.places ?? "No place suggestions available."}`,
    );
    setPending(null);
  }

  async function send(text: string) {
    const trimmed = text.trim();
    if (!trimmed || busy) return;
    setMessages((m) => [...m, { role: "user", content: trimmed }]);
    setInput("");
    setBusy(true);
    try {
      if (!pending) {
        await startRequest(trimmed);
      } else {
        const action = trimmed.toLowerCase();
        if (action === "order" || action === "prepare") {
          await finishRequest(pending, action);
        } else {
          say("Please reply with exactly one option: **order** or **prepare**.");
        }
      }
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
    setPending(null);
    setInput("");
  }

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
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </main>

        {pending && !busy && (
          <div className="choices">
            <button type="button" onClick={() => void send("prepare")}>👩‍🍳 Prepare at home</button>
            <button type="button" onClick={() => void send("order")}>🛍️ Order nearby</button>
          </div>
        )}

        <form className="composer" onSubmit={onSubmit}>
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={pending ? "Type order or prepare…" : "Type your request…"}
            disabled={busy}
            autoFocus
          />
          <button type="submit" disabled={busy || !input.trim()}>Send</button>
          <button type="button" className="ghost" onClick={reset} disabled={busy} title="New conversation">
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
