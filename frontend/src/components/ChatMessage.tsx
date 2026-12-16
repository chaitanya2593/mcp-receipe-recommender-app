import ReactMarkdown from "react-markdown";

export interface Message {
  role: "user" | "assistant";
  content: string;
}

export function Avatar({ role }: { role: Message["role"] }) {
  return (
    <div className="avatar" aria-hidden>
      {role === "user" ? "🙂" : <img src="/icon1.png" alt="" />}
    </div>
  );
}

export function ChatMessage({ role, content }: Message) {
  return (
    <div className={`msg-row ${role}`}>
      <Avatar role={role} />
      <div className={`bubble ${role}`}>
        <ReactMarkdown>{content}</ReactMarkdown>
      </div>
    </div>
  );
}
