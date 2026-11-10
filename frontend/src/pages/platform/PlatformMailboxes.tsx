import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiFetch } from "../../lib/api";

type Mailbox = {
  id: number;
  name: string;
  provider: string;
  host: string;
  from_email: string;
  organization_id: number;
  organization_name: string;
  state: "failing" | "verified" | "not_verified";
  failure: string;
  daily_sent: number;
  daily_limit: number;
};

const stateLabel = {
  failing: "Failing",
  verified: "Verified",
  not_verified: "Not verified",
};

export default function PlatformMailboxes() {
  const [rows, setRows] = useState<Mailbox[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch("/api/platform/mailboxes/")
      .then(async (res) => {
        const data = await res.json();
        if (!res.ok) setError(data.error || data.detail || "Could not load mailboxes.");
        else setRows(data.mailboxes || []);
      })
      .catch(() => setError("Network error."));
  }, []);

  return (
    <div>
      <h1 className="text-2xl font-bold mb-1">Mailbox health</h1>
      <p className="text-sm text-[#9aab9f] mb-6">SMTP and Brevo senders connected by each account. Passwords and API keys stay hidden.</p>
      {error && <p className="text-red-300 text-sm mb-4">{error}</p>}
      <div className="border border-[#31443a] rounded-xl overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-[#18211c] text-[#9aab9f] text-left">
            <tr>
              <th className="px-4 py-3 font-medium">Organization</th>
              <th className="px-4 py-3 font-medium">Mailbox</th>
              <th className="px-4 py-3 font-medium">Provider</th>
              <th className="px-4 py-3 font-medium">State</th>
              <th className="px-4 py-3 font-medium">Today</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="border-t border-[#31443a] align-top">
                <td className="px-4 py-3">
                  <Link to={`/platform/accounts/${row.organization_id}`} className="hover:underline">{row.organization_name}</Link>
                </td>
                <td className="px-4 py-3">
                  <div className="font-semibold">{row.name}</div>
                  <div className="text-xs text-[#9aab9f]">{row.from_email}{row.host ? ` · ${row.host}` : ""}</div>
                  {row.failure && <div className="text-xs text-[#f0c2b8] mt-1">{row.failure}</div>}
                </td>
                <td className="px-4 py-3">{row.provider}</td>
                <td className={`px-4 py-3 ${row.state === "failing" ? "text-[#f0c2b8]" : "text-[#e7efe6]"}`}>{stateLabel[row.state]}</td>
                <td className="px-4 py-3">{row.daily_sent} / {row.daily_limit}</td>
              </tr>
            ))}
            {rows.length === 0 && !error && (
              <tr><td className="px-4 py-6 text-[#9aab9f]" colSpan={5}>No mailboxes connected yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
