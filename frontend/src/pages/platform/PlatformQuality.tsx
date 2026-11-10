import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiFetch } from "../../lib/api";

type Row = {
  id: number;
  name: string;
  plan: string;
  status: string;
  sent: number;
  failed: number;
  bounce_rate: number;
  unsubscribes: number;
  paused_campaigns: number;
  recent_subjects: { campaign: string; subject: string; status: string }[];
};

export default function PlatformQuality() {
  const [rows, setRows] = useState<Row[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch("/api/platform/quality/")
      .then(async (res) => {
        const data = await res.json();
        if (!res.ok) setError(data.error || data.detail || "Could not load quality.");
        else setRows(data.accounts || []);
      })
      .catch(() => setError("Network error."));
  }, []);

  return (
    <div>
      <h1 className="text-2xl font-bold mb-1">Mail quality</h1>
      <p className="text-sm text-[#9aab9f] mb-6">Bounce rate, unsubscribes, paused campaigns, and recent subjects. Nothing here sends mail.</p>
      {error && <p className="text-red-300 text-sm mb-4">{error}</p>}
      <div className="space-y-4">
        {rows.map((row) => (
          <div key={row.id} className="border border-[#31443a] rounded-xl p-4">
            <div className="flex items-center justify-between mb-3">
              <Link to={`/platform/accounts/${row.id}`} className="font-semibold hover:underline">{row.name}</Link>
              <span className="text-xs uppercase text-[#9aab9f]">{row.plan} · {row.status}</span>
            </div>
            <div className="grid grid-cols-5 gap-3 text-sm mb-3">
              <Metric label="Sent" value={row.sent} />
              <Metric label="Failed" value={row.failed} />
              <Metric label="Bounce %" value={row.bounce_rate} />
              <Metric label="Unsubscribes" value={row.unsubscribes} />
              <Metric label="Paused" value={row.paused_campaigns} />
            </div>
            {row.recent_subjects?.length > 0 && (
              <ul className="text-xs text-[#e7efe6] space-y-1">
                {row.recent_subjects.map((item, index) => (
                  <li key={index}>{item.campaign}: {item.subject || "(no subject)"} · {item.status}</li>
                ))}
              </ul>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <div className="text-[#9aab9f] text-xs">{label}</div>
      <div className="font-bold">{value}</div>
    </div>
  );
}
