import { useEffect, useState } from "react";
import { apiFetch } from "../../lib/api";

type PackageRow = {
  key: string;
  name: string;
  price_label: string;
  summary: string;
  mail: boolean;
  scrape: boolean;
  ai: boolean;
  team: boolean;
  daily_send_cap: number;
  weekly_scrape_cap: number;
};

const flags = [
  ["mail", "Mail"],
  ["scrape", "Scraping"],
  ["ai", "AI"],
  ["team", "Team seats"],
] as const;

export default function PlatformPackages() {
  const [rows, setRows] = useState<PackageRow[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");

  useEffect(() => {
    apiFetch("/api/platform/packages/")
      .then(async (res) => {
        const data = await res.json();
        if (!res.ok) setError(data.error || data.detail || "Could not load packages.");
        else setRows(data.packages || []);
      })
      .catch(() => setError("Network error."));
  }, []);

  const update = (key: string, patch: Partial<PackageRow>) => {
    setRows((current) => current.map((row) => (row.key === key ? { ...row, ...patch } : row)));
  };

  const save = async (row: PackageRow) => {
    setBusy(row.key);
    setError("");
    setNotice("");
    const res = await apiFetch(`/api/platform/packages/${row.key}/`, {
      method: "PUT",
      body: JSON.stringify(row),
    });
    const data = await res.json();
    setBusy("");
    if (!res.ok) {
      setError(data.error || "Could not save that package.");
      return;
    }
    setNotice(`${data.package.name} saved. New accounts and sends use these limits.`);
  };

  return (
    <div className="max-w-5xl">
      <h1 className="text-2xl font-bold mb-1">Packages</h1>
      <p className="text-sm text-[#9aab9f] mb-6">Edit the price line, what each package includes, and the default send and scrape caps. The four package keys stay fixed. Enterprise accounts can still have their own caps.</p>
      {error && <p className="text-red-300 text-sm mb-4">{error}</p>}
      {notice && <p className="text-emerald-300 text-sm mb-4">{notice}</p>}
      <div className="grid md:grid-cols-2 gap-4">
        {rows.map((row) => (
          <form key={row.key} className="border border-[#31443a] rounded-xl p-4 bg-[#18211c] space-y-3" onSubmit={(event) => { event.preventDefault(); save(row); }}>
            <p className="text-[11px] tracking-[0.18em] uppercase text-[#d7b072]">{row.key}</p>
            <label className="block text-sm">Name
              <input value={row.name} onChange={(e) => update(row.key, { name: e.target.value })} className="mt-1 w-full bg-[#101614] border border-[#31443a] rounded-md px-3 py-2" />
            </label>
            <label className="block text-sm">Price line
              <input value={row.price_label} onChange={(e) => update(row.key, { price_label: e.target.value })} placeholder="₹2,000 / month or Custom" className="mt-1 w-full bg-[#101614] border border-[#31443a] rounded-md px-3 py-2" />
            </label>
            <label className="block text-sm">Summary
              <textarea value={row.summary} onChange={(e) => update(row.key, { summary: e.target.value })} className="mt-1 w-full bg-[#101614] border border-[#31443a] rounded-md px-3 py-2 min-h-20" />
            </label>
            <div className="grid grid-cols-2 gap-3">
              <label className="text-sm">Emails per day
                <input type="number" min={0} value={row.daily_send_cap} onChange={(e) => update(row.key, { daily_send_cap: Number(e.target.value) })} className="mt-1 w-full bg-[#101614] border border-[#31443a] rounded-md px-3 py-2" />
              </label>
              <label className="text-sm">Scraped contacts / week
                <input type="number" min={0} value={row.weekly_scrape_cap} onChange={(e) => update(row.key, { weekly_scrape_cap: Number(e.target.value) })} className="mt-1 w-full bg-[#101614] border border-[#31443a] rounded-md px-3 py-2" />
              </label>
            </div>
            <div className="flex flex-wrap gap-3 text-sm">
              {flags.map(([flag, label]) => (
                <label key={flag} className="inline-flex items-center gap-2">
                  <input type="checkbox" checked={row[flag]} onChange={(e) => update(row.key, { [flag]: e.target.checked })} />
                  {label}
                </label>
              ))}
            </div>
            <button type="submit" disabled={busy === row.key} className="console-btn rounded-md px-4 py-2 text-sm cursor-pointer">Save {row.name || row.key}</button>
          </form>
        ))}
      </div>
    </div>
  );
}
