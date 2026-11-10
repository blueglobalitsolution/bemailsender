import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { apiFetch } from "../../lib/api";

type Member = { id: number; email: string; role: string; name: string; is_active: boolean };
type Quality = {
  sent: number;
  failed: number;
  bounce_rate: number;
  unsubscribes: number;
  paused_campaigns: number;
  running_campaigns: number;
  recent_subjects: { campaign: string; subject: string; status: string }[];
};

export default function PlatformAccount() {
  const { id } = useParams();
  const [account, setAccount] = useState<any>(null);
  const [members, setMembers] = useState<Member[]>([]);
  const [quality, setQuality] = useState<Quality | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [plan, setPlan] = useState("basic");
  const [status, setStatus] = useState("pending");
  const [notes, setNotes] = useState("");
  const [daily, setDaily] = useState("");
  const [weekly, setWeekly] = useState("");
  const [memberEmail, setMemberEmail] = useState("");
  const [memberPassword, setMemberPassword] = useState("");
  const [memberName, setMemberName] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [features, setFeatures] = useState({ mail: true, scrape: false, ai: false, team: false });
  const [catalog, setCatalog] = useState<any[]>([]);
  const [mailboxes, setMailboxes] = useState<any[]>([]);
  const [events, setEvents] = useState<any[]>([]);

  const load = async () => {
    const res = await apiFetch(`/api/platform/accounts/${id}/`);
    const data = await res.json();
    if (!res.ok) {
      setError(data.error || data.detail || "Could not load this account.");
      return;
    }
    setAccount(data.account);
    setMembers(data.members || []);
    setQuality(data.quality);
    setMailboxes(data.mailboxes || []);
    setEvents(data.events || []);
    setPlan(data.account.plan);
    setStatus(data.account.status);
    setNotes(data.account.notes || "");
    setDaily(String(data.account.daily_cap ?? ""));
    setWeekly(String(data.account.weekly_cap ?? ""));
    if (data.account.features) setFeatures(data.account.features);
  };

  useEffect(() => { load().catch(() => setError("Network error.")); }, [id]);

  useEffect(() => {
    apiFetch("/api/platform/packages/")
      .then(async (res) => {
        if (!res.ok) return;
        const data = await res.json();
        setCatalog(data.packages || []);
      })
      .catch(() => undefined);
  }, []);

  const choosePlan = (next: string) => {
    setPlan(next);
    const pack = catalog.find((item) => item.key === next);
    if (!pack) return;
    setFeatures({ mail: pack.mail, scrape: pack.scrape, ai: pack.ai, team: pack.team });
    setDaily(String(pack.daily_send_cap));
    setWeekly(String(pack.weekly_scrape_cap));
  };

  const save = async () => {
    setError("");
    setNotice("");
    const res = await apiFetch(`/api/platform/accounts/${id}/assign/`, {
      method: "POST",
      body: JSON.stringify({
        plan,
        status,
        notes,
        ...features,
        daily_send_cap: daily,
        weekly_scrape_cap: weekly,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      setError(data.error || "Could not update the account.");
      return;
    }
    setNotice(status === "suspended" ? "Account suspended and running campaigns paused." : "Account updated.");
    await load();
  };

  const addMember = async () => {
    setError("");
    setNotice("");
    const res = await apiFetch(`/api/platform/accounts/${id}/members/`, {
      method: "POST",
      body: JSON.stringify({
        email: memberEmail,
        password: memberPassword,
        first_name: memberName,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      setError(data.error || "Could not add the member.");
      return;
    }
    setMemberEmail("");
    setMemberPassword("");
    setMemberName("");
    setNotice("Team member added.");
    await load();
  };

  const removeMember = async (userId: number) => {
    const res = await apiFetch(`/api/platform/accounts/${id}/members/${userId}/`, { method: "DELETE" });
    if (!res.ok) {
      const data = await res.json();
      setError(data.error || "Could not remove the member.");
      return;
    }
    await load();
  };

  const controlAdmin = async (action: string) => {
    setError("");
    setNotice("");
    const res = await apiFetch(`/api/platform/accounts/${id}/admin/`, {
      method: "POST",
      body: JSON.stringify({ action, password: newPassword }),
    });
    const data = await res.json();
    if (!res.ok) {
      setError(data.error || "Could not update the admin login.");
      return;
    }
    setNewPassword("");
    setNotice(data.message || "Admin login updated.");
    await load();
  };

  if (!account) return <p className="text-[#9aab9f]">{error || "Loading..."}</p>;

  return (
    <div className="max-w-3xl">
      <Link to="/platform/accounts" className="text-sm text-[#9aab9f] hover:text-white">Back to accounts</Link>
      <h1 className="text-2xl font-bold mt-2">{account.name || `Organization ${account.id}`}</h1>
      <p className="text-sm text-[#9aab9f] mb-2">{account.admin_email} · requested {account.requested_plan}{account.admin_active ? "" : " · login disabled"}</p>
      <p className="text-sm text-[#d7b072] mb-4">Sent today {account.sent_today} of {account.daily_cap}</p>
      {account.alerts?.length > 0 && (
        <ul className="mb-4 text-sm text-[#f0d7b4] list-disc pl-5">
          {account.alerts.map((reason: string) => <li key={reason}>{reason}</li>)}
        </ul>
      )}
      {account.use_case && <p className="text-sm mb-4 text-[#e7efe6]">{account.use_case}</p>}
      {error && <p className="text-red-300 text-sm mb-3">{error}</p>}
      {notice && <p className="text-emerald-300 text-sm mb-3">{notice}</p>}

      <div className="grid grid-cols-2 gap-4 mb-6">
        <label className="text-sm">Package
          <select value={plan} onChange={(e) => choosePlan(e.target.value)} className="mt-1 w-full bg-[#18211c] border border-[#31443a] rounded-md px-3 py-2">
            <option value="basic">Basic</option>
            <option value="standard">Standard</option>
            <option value="professional">Professional</option>
            <option value="enterprise">Enterprise</option>
          </select>
        </label>
        <label className="text-sm">Status
          <select value={status} onChange={(e) => setStatus(e.target.value)} className="mt-1 w-full bg-[#18211c] border border-[#31443a] rounded-md px-3 py-2">
            <option value="pending">Pending</option>
            <option value="active">Active</option>
            <option value="suspended">Suspended</option>
            <option value="rejected">Rejected</option>
          </select>
        </label>
      </div>
      <h2 className="text-lg font-bold mb-2">Features for this account</h2>
      <p className="text-sm text-[#9aab9f] mb-3">Tick only what this user can use. Saving writes these choices onto the account, even if the package default is different.</p>
      <div className="flex flex-wrap gap-4 mb-4 text-sm">
        {([
          ["mail", "Mail"],
          ["scrape", "Scraping"],
          ["ai", "AI"],
          ["team", "Team seats"],
        ] as const).map(([key, label]) => (
          <label key={key} className="inline-flex items-center gap-2">
            <input type="checkbox" checked={features[key]} onChange={(e) => setFeatures((prev) => ({ ...prev, [key]: e.target.checked }))} />
            {label}
          </label>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-4 mb-6">
        <label className="text-sm">Emails per day
          <input value={daily} onChange={(e) => setDaily(e.target.value)} className="mt-1 w-full bg-[#18211c] border border-[#31443a] rounded-md px-3 py-2" />
        </label>
        <label className="text-sm">Scraped contacts per week
          <input value={weekly} onChange={(e) => setWeekly(e.target.value)} className="mt-1 w-full bg-[#18211c] border border-[#31443a] rounded-md px-3 py-2" />
        </label>
      </div>
      <label className="text-sm block mb-4">Internal notes
        <textarea value={notes} onChange={(e) => setNotes(e.target.value)} className="mt-1 w-full bg-[#18211c] border border-[#31443a] rounded-md px-3 py-2 min-h-24" />
      </label>
      <button type="button" onClick={save} className="console-btn font-bold rounded-md px-4 py-2 text-sm cursor-pointer">Save account</button>
      <p className="text-xs text-[#9aab9f] mt-2">Suspending or rejecting pauses campaigns that are running or scheduled.</p>

      <h2 className="text-lg font-bold mt-8 mb-3">Admin login</h2>
      <p className="text-sm text-[#9aab9f] mb-3">{account.admin_email || "No admin login"}</p>
      <div className="flex flex-wrap gap-2 mb-3">
        <input type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} placeholder="New password" className="bg-[#18211c] border border-[#31443a] rounded-md px-3 py-2 text-sm" />
        <button type="button" onClick={() => controlAdmin("reset_password")} className="console-btn rounded-md px-3 py-2 text-sm cursor-pointer">Reset password</button>
        {account.admin_active ? (
          <button type="button" onClick={() => controlAdmin("disable_login")} className="border border-[#31443a] rounded-md px-3 py-2 text-sm cursor-pointer">Disable login</button>
        ) : (
          <button type="button" onClick={() => controlAdmin("enable_login")} className="border border-[#31443a] rounded-md px-3 py-2 text-sm cursor-pointer">Enable login</button>
        )}
      </div>

      <h2 className="text-lg font-bold mt-8 mb-3">Mailboxes</h2>
      {mailboxes.length === 0 && <p className="text-sm text-[#9aab9f]">No SMTP or Brevo mailbox is connected.</p>}
      <ul className="space-y-2">
        {mailboxes.map((box) => (
          <li key={box.id} className="border border-[#31443a] rounded-md px-3 py-2 text-sm">
            <span className="font-semibold">{box.name}</span>
            <span className="text-[#9aab9f]"> · {box.provider} · {box.from_email} · {box.state === "failing" ? "Failing" : box.state === "verified" ? "Verified" : "Not verified"}</span>
            {box.failure && <div className="text-xs text-[#f0c2b8] mt-1">{box.failure}</div>}
          </li>
        ))}
      </ul>

      <h2 className="text-lg font-bold mt-8 mb-3">Change history</h2>
      {events.length === 0 && <p className="text-sm text-[#9aab9f]">No changes recorded yet.</p>}
      <ul className="space-y-2">
        {events.map((event) => (
          <li key={event.id} className="text-sm border-t border-[#31443a] pt-2">
            <div>{event.summary}</div>
            <div className="text-xs text-[#9aab9f]">{event.actor || "System"} · {new Date(event.created_at).toLocaleString()}</div>
          </li>
        ))}
      </ul>

      {quality && (
        <div className="mt-8 grid grid-cols-4 gap-3 text-sm">
          <Stat label="Sent" value={quality.sent} />
          <Stat label="Failed" value={quality.failed} />
          <Stat label="Bounce %" value={quality.bounce_rate} />
          <Stat label="Unsubscribes" value={quality.unsubscribes} />
        </div>
      )}

      <h2 className="text-lg font-bold mt-8 mb-3">People</h2>
      <ul className="space-y-2 mb-4">
        {members.map((member) => (
          <li key={member.id} className="flex items-center justify-between border border-[#31443a] rounded-md px-3 py-2 text-sm">
            <span>{member.email} <span className="text-[#9aab9f] capitalize">· {member.role}{member.is_active ? "" : " · inactive"}</span></span>
            {member.role === "member" && member.is_active && (
              <button onClick={() => removeMember(member.id)} className="text-red-300 cursor-pointer">Deactivate</button>
            )}
          </li>
        ))}
      </ul>
      {features.team && (
        <div className="grid grid-cols-3 gap-2">
          <input value={memberName} onChange={(e) => setMemberName(e.target.value)} placeholder="Name" className="bg-[#18211c] border border-[#31443a] rounded-md px-3 py-2 text-sm" />
          <input value={memberEmail} onChange={(e) => setMemberEmail(e.target.value)} placeholder="Email" className="bg-[#18211c] border border-[#31443a] rounded-md px-3 py-2 text-sm" />
          <input value={memberPassword} onChange={(e) => setMemberPassword(e.target.value)} placeholder="Password" type="password" className="bg-[#18211c] border border-[#31443a] rounded-md px-3 py-2 text-sm" />
          <button onClick={addMember} className="col-span-3 border border-[#31443a] rounded-md py-2 text-sm cursor-pointer">Add team member</button>
        </div>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className="border border-[#31443a] rounded-md p-3">
      <div className="text-[#9aab9f] text-xs">{label}</div>
      <div className="text-xl font-bold">{value}</div>
    </div>
  );
}
