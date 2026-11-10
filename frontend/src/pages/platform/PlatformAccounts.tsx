import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiFetch } from "../../lib/api";

type AccountRow = {
  id: number;
  name: string;
  plan: string;
  requested_plan: string;
  status: string;
  onboarding_completed: boolean;
  admin_email: string;
  member_count: number;
  last_login: string | null;
  sent_today: number;
  daily_cap: number;
  alerts: string[];
};

export default function PlatformAccounts() {
  const [rows, setRows] = useState<AccountRow[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch("/api/platform/accounts/")
      .then(async (res) => {
        const data = await res.json();
        if (!res.ok) setError(data.error || data.detail || "Could not load accounts.");
        else setRows(data.accounts || []);
      })
      .catch(() => setError("Network error."));
  }, []);

  return (
    <div>
      <h1 className="text-2xl font-bold mb-1">Accounts</h1>
      <p className="text-sm text-[#9aab9f] mb-6">Assign a package, suspend misuse, and add Enterprise seats. This console does not send mail.</p>
      {error && <p className="text-red-300 text-sm mb-4">{error}</p>}
      <div className="border border-[#31443a] rounded-xl overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-[#18211c] text-[#9aab9f] text-left">
            <tr>
              <th className="px-4 py-3 font-medium">Organization</th>
              <th className="px-4 py-3 font-medium">Admin</th>
              <th className="px-4 py-3 font-medium">Requested</th>
              <th className="px-4 py-3 font-medium">Plan</th>
              <th className="px-4 py-3 font-medium">Status</th>
              <th className="px-4 py-3 font-medium">Today</th>
              <th className="px-4 py-3 font-medium">Alerts</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="border-t border-[#31443a]">
                <td className="px-4 py-3">
                  <Link to={`/platform/accounts/${row.id}`} className="font-semibold hover:underline">
                    {row.name || `Organization ${row.id}`}
                  </Link>
                  {!row.onboarding_completed && <div className="text-xs text-[#9aab9f]">Onboarding incomplete</div>}
                </td>
                <td className="px-4 py-3 text-[#e7efe6]">{row.admin_email || "—"}</td>
                <td className="px-4 py-3 capitalize">{row.requested_plan}</td>
                <td className="px-4 py-3 capitalize">{row.plan}</td>
                <td className="px-4 py-3 capitalize">{row.status}</td>
                <td className="px-4 py-3">{row.sent_today} / {row.daily_cap}</td>
                <td className="px-4 py-3 text-[#f0d7b4]">{row.alerts?.length ? row.alerts.length : "—"}</td>
              </tr>
            ))}
            {rows.length === 0 && !error && (
              <tr><td className="px-4 py-6 text-[#9aab9f]" colSpan={7}>No organizations yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
