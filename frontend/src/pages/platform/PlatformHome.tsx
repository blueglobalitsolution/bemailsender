import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiFetch } from "../../lib/api";

type Signal = {
  id: number;
  name: string;
  plan: string;
  requested_plan: string;
  status: string;
  admin_email: string;
  sent_today: number;
  daily_cap: number;
  alerts: string[];
};

type HomeData = {
  counts: { pending: number; active: number; suspended: number; rejected: number };
  alerts: Signal[];
  pending: Signal[];
  volume: Signal[];
};

export default function PlatformHome() {
  const [data, setData] = useState<HomeData | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<number | null>(null);

  const load = () => {
    apiFetch("/api/platform/home/")
      .then(async (res) => {
        const body = await res.json();
        if (!res.ok) setError(body.error || body.detail || "Could not load the console.");
        else setData(body);
      })
      .catch(() => setError("Network error."));
  };

  useEffect(() => { load(); }, []);

  const decide = async (id: number, action: "approve" | "reject") => {
    setBusy(id);
    setError("");
    const res = await apiFetch(`/api/platform/accounts/${id}/decision/`, {
      method: "POST",
      body: JSON.stringify({ action }),
    });
    const body = await res.json();
    setBusy(null);
    if (!res.ok) {
      setError(body.error || "Could not update that account.");
      return;
    }
    load();
  };

  const counts = data?.counts;

  return (
    <div className="max-w-5xl">
      <h1 className="text-2xl font-bold mb-1">Control home</h1>
      <p className="text-sm text-[#9aab9f] mb-6">Pending requests, misuse, and how much each account sent today. This console does not send mail.</p>
      {error && <p className="text-red-300 text-sm mb-4">{error}</p>}

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-8">
        <Count label="Pending" value={counts?.pending ?? 0} />
        <Count label="Active" value={counts?.active ?? 0} />
        <Count label="Suspended" value={counts?.suspended ?? 0} />
        <Count label="Rejected" value={counts?.rejected ?? 0} />
      </div>

      <h2 className="text-lg font-bold mb-3">Misuse alerts</h2>
      {data && data.alerts.length === 0 && <p className="text-sm text-[#9aab9f] mb-8">No account is over the bounce, unsubscribe, or daily-cap line.</p>}
      <div className="space-y-3 mb-8">
        {data?.alerts.map((row) => (
          <div key={row.id} className="border border-[#8a5a32] bg-[#241c14] rounded-xl p-4">
            <div className="flex items-center justify-between gap-3">
              <Link to={`/platform/accounts/${row.id}`} className="font-semibold hover:underline">{row.name}</Link>
              <span className="text-xs text-[#d7b072]">{row.sent_today} / {row.daily_cap} today</span>
            </div>
            <ul className="mt-2 text-sm text-[#f0d7b4] list-disc pl-5">
              {row.alerts.map((reason) => <li key={reason}>{reason}</li>)}
            </ul>
          </div>
        ))}
      </div>

      <h2 className="text-lg font-bold mb-3">Pending queue</h2>
      <div className="border border-[#31443a] rounded-xl overflow-hidden mb-8">
        <table className="w-full text-sm">
          <thead className="bg-[#18211c] text-[#9aab9f] text-left">
            <tr>
              <th className="px-4 py-3 font-medium">Organization</th>
              <th className="px-4 py-3 font-medium">Admin</th>
              <th className="px-4 py-3 font-medium">Requested</th>
              <th className="px-4 py-3 font-medium"></th>
            </tr>
          </thead>
          <tbody>
            {data?.pending.map((row) => (
              <tr key={row.id} className="border-t border-[#31443a]">
                <td className="px-4 py-3">
                  <Link to={`/platform/accounts/${row.id}`} className="font-semibold hover:underline">{row.name}</Link>
                </td>
                <td className="px-4 py-3">{row.admin_email || "—"}</td>
                <td className="px-4 py-3 capitalize">{row.requested_plan}</td>
                <td className="px-4 py-3 text-right space-x-2">
                  <button type="button" disabled={busy === row.id} onClick={() => decide(row.id, "approve")} className="console-btn rounded-md px-3 py-1.5 text-xs cursor-pointer">Approve</button>
                  <button type="button" disabled={busy === row.id} onClick={() => decide(row.id, "reject")} className="rounded-md px-3 py-1.5 text-xs border border-[#31443a] cursor-pointer">Reject</button>
                </td>
              </tr>
            ))}
            {data && data.pending.length === 0 && (
              <tr><td className="px-4 py-6 text-[#9aab9f]" colSpan={4}>No finished onboarding is waiting.</td></tr>
            )}
          </tbody>
        </table>
      </div>

      <h2 className="text-lg font-bold mb-3">Today's volume</h2>
      <div className="border border-[#31443a] rounded-xl overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-[#18211c] text-[#9aab9f] text-left">
            <tr>
              <th className="px-4 py-3 font-medium">Organization</th>
              <th className="px-4 py-3 font-medium">Package</th>
              <th className="px-4 py-3 font-medium">Sent today</th>
              <th className="px-4 py-3 font-medium">Daily limit</th>
            </tr>
          </thead>
          <tbody>
            {data?.volume.map((row) => (
              <tr key={row.id} className="border-t border-[#31443a]">
                <td className="px-4 py-3">
                  <Link to={`/platform/accounts/${row.id}`} className="font-semibold hover:underline">{row.name}</Link>
                </td>
                <td className="px-4 py-3 capitalize">{row.plan}</td>
                <td className="px-4 py-3">{row.sent_today}</td>
                <td className="px-4 py-3">{row.daily_cap}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Count({ label, value }: { label: string; value: number }) {
  return (
    <div className="border border-[#31443a] rounded-xl p-4 bg-[#18211c]">
      <div className="text-xs uppercase tracking-widest text-[#9aab9f]">{label}</div>
      <div className="text-3xl font-bold mt-1">{value}</div>
    </div>
  );
}
