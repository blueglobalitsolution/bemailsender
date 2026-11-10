import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Building2, MapPin, Package, Clock } from "lucide-react";
import { apiFetch, getApiUrl } from "../lib/api";
import { homeFor, useSession } from "../context/SessionContext";
import { ReachEngineLogo } from "../components/ReachEngineLogo";

const FALLBACK_PLANS = [
  {
    id: "basic",
    name: "Basic",
    detail: "Add contacts and send email. No scraping and no AI.",
  },
  {
    id: "standard",
    name: "Standard",
    detail: "Email plus a weekly contact scrape.",
  },
  {
    id: "professional",
    name: "Professional",
    detail: "Email, scraping, and AI writing, chat, and lead tools.",
  },
  {
    id: "enterprise",
    name: "Enterprise",
    detail: "Talk to the team for a custom plan and extra seats.",
  },
];

export default function Onboarding() {
  const { user, refresh, signOut } = useSession();
  const navigate = useNavigate();
  const org = user?.organization;
  const waiting = Boolean(org?.onboarding_completed && org.status !== "active");
  const [step, setStep] = useState(waiting ? 5 : 1);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [plans, setPlans] = useState(FALLBACK_PLANS);
  const [form, setForm] = useState({
    name: org?.name || "",
    website: org?.website || "",
    phone: org?.phone || "",
    address: org?.address || "",
    country: org?.country || "",
    use_case: org?.use_case || "",
    expected_monthly_volume: org?.expected_monthly_volume ? String(org.expected_monthly_volume) : "",
    requested_plan: org?.requested_plan || "basic",
  });

  useEffect(() => {
    if (org?.onboarding_completed && org.status !== "active") setStep(5);
  }, [org?.onboarding_completed, org?.status]);

  useEffect(() => {
    fetch(getApiUrl("/api/plans/"))
      .then((res) => res.ok ? res.json() : null)
      .then((data) => {
        if (!data?.packages?.length) return;
        setPlans(data.packages.map((item: { key: string; name: string; summary: string }) => ({
          id: item.key,
          name: item.name,
          detail: item.summary,
        })));
      })
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    if (step !== 5) return;
    const timer = setInterval(async () => {
      const next = await refresh();
      if (next && homeFor(next) !== "/onboarding") navigate(homeFor(next));
    }, 15000);
    return () => clearInterval(timer);
  }, [step, refresh, navigate]);

  const set = (key: string, value: string) => setForm((prev) => ({ ...prev, [key]: value }));

  const save = async (complete = false) => {
    setSaving(true);
    setError("");
    try {
      const res = await apiFetch("/api/auth/onboarding/", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          expected_monthly_volume: form.expected_monthly_volume || null,
          complete,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.error || "Could not save these details.");
        setSaving(false);
        return;
      }
      await refresh();
      if (complete) setStep(5);
      setSaving(false);
      return true;
    } catch {
      setError("Network error. Try again.");
    }
    setSaving(false);
    return false;
  };

  return (
    <div className="min-h-screen bg-[#161B1F] text-white flex flex-col">
      <header className="h-16 border-b border-[#2C353D] px-6 flex items-center justify-between">
        <ReachEngineLogo size={26} textSize="text-lg" />
        <button onClick={signOut} className="text-sm text-[#8E9BA8] hover:text-white cursor-pointer">
          Sign out
        </button>
      </header>
      <main className="flex-1 flex items-center justify-center p-6">
        <div className="w-full max-w-xl bg-[#1C2227] border border-[#2C353D] rounded-xl p-8">
          {step < 5 && (
            <p className="text-xs uppercase tracking-widest text-[#8E9BA8] mb-3">Step {step} of 4</p>
          )}
          {error && (
            <div className="mb-4 rounded-md border border-red-900/60 bg-red-950/40 px-3 py-2 text-sm text-red-300">
              {error}
            </div>
          )}

          {step === 1 && (
            <>
              <div className="flex items-center gap-2 mb-2">
                <Building2 className="w-5 h-5 text-[#CBD5E1]" />
                <h1 className="text-2xl font-bold">Company details</h1>
              </div>
              <p className="text-sm text-[#8E9BA8] mb-6">This is the business the mailbox will represent.</p>
              <label className="block text-xs text-[#8E9BA8] mb-1">Company name</label>
              <input value={form.name} onChange={(e) => set("name", e.target.value)} className="w-full mb-4 bg-[#161B1F] border border-[#2C353D] rounded-md px-3 py-2.5 text-sm" required />
              <label className="block text-xs text-[#8E9BA8] mb-1">Website</label>
              <input value={form.website} onChange={(e) => set("website", e.target.value)} className="w-full mb-4 bg-[#161B1F] border border-[#2C353D] rounded-md px-3 py-2.5 text-sm" placeholder="https://" />
              <label className="block text-xs text-[#8E9BA8] mb-1">Phone</label>
              <input value={form.phone} onChange={(e) => set("phone", e.target.value)} className="w-full mb-6 bg-[#161B1F] border border-[#2C353D] rounded-md px-3 py-2.5 text-sm" />
              <button
                disabled={!form.name.trim() || saving}
                onClick={async () => { if (await save(false)) setStep(2); }}
                className="w-full bg-white text-[#161B1F] font-bold rounded-md py-3 text-sm cursor-pointer disabled:opacity-50"
              >
                Continue
              </button>
            </>
          )}

          {step === 2 && (
            <>
              <div className="flex items-center gap-2 mb-2">
                <MapPin className="w-5 h-5 text-[#CBD5E1]" />
                <h1 className="text-2xl font-bold">Postal address</h1>
              </div>
              <p className="text-sm text-[#8E9BA8] mb-6">This address is added to the footer of mail you send.</p>
              <label className="block text-xs text-[#8E9BA8] mb-1">Street address</label>
              <textarea value={form.address} onChange={(e) => set("address", e.target.value)} className="w-full mb-4 bg-[#161B1F] border border-[#2C353D] rounded-md px-3 py-2.5 text-sm min-h-24" />
              <label className="block text-xs text-[#8E9BA8] mb-1">Country</label>
              <input value={form.country} onChange={(e) => set("country", e.target.value)} className="w-full mb-6 bg-[#161B1F] border border-[#2C353D] rounded-md px-3 py-2.5 text-sm" />
              <div className="flex gap-3">
                <button onClick={() => setStep(1)} className="flex-1 border border-[#2C353D] rounded-md py-3 text-sm cursor-pointer">Back</button>
                <button
                  disabled={!form.address.trim() || !form.country.trim()}
                  onClick={() => setStep(3)}
                  className="flex-1 bg-white text-[#161B1F] font-bold rounded-md py-3 text-sm cursor-pointer disabled:opacity-50"
                >
                  Continue
                </button>
              </div>
            </>
          )}

          {step === 3 && (
            <>
              <h1 className="text-2xl font-bold mb-2">How you will use ReachEngine</h1>
              <p className="text-sm text-[#8E9BA8] mb-6">This helps the team review the account.</p>
              <label className="block text-xs text-[#8E9BA8] mb-1">Use case</label>
              <textarea value={form.use_case} onChange={(e) => set("use_case", e.target.value)} className="w-full mb-4 bg-[#161B1F] border border-[#2C353D] rounded-md px-3 py-2.5 text-sm min-h-24" placeholder="Who you email and why" />
              <label className="block text-xs text-[#8E9BA8] mb-1">Expected emails per month</label>
              <input type="number" min={0} value={form.expected_monthly_volume} onChange={(e) => set("expected_monthly_volume", e.target.value)} className="w-full mb-6 bg-[#161B1F] border border-[#2C353D] rounded-md px-3 py-2.5 text-sm" />
              <div className="flex gap-3">
                <button onClick={() => setStep(2)} className="flex-1 border border-[#2C353D] rounded-md py-3 text-sm cursor-pointer">Back</button>
                <button onClick={() => setStep(4)} className="flex-1 bg-white text-[#161B1F] font-bold rounded-md py-3 text-sm cursor-pointer">Continue</button>
              </div>
            </>
          )}

          {step === 4 && (
            <>
              <div className="flex items-center gap-2 mb-2">
                <Package className="w-5 h-5 text-[#CBD5E1]" />
                <h1 className="text-2xl font-bold">Choose a package</h1>
              </div>
              <p className="text-sm text-[#8E9BA8] mb-6">A Super Admin approves the package before mail can go out. Enterprise is a conversation with the team.</p>
              <div className="space-y-2 mb-6">
                {plans.map((plan) => (
                  <button
                    key={plan.id}
                    type="button"
                    onClick={() => set("requested_plan", plan.id)}
                    className={`w-full text-left rounded-md border px-4 py-3 cursor-pointer ${form.requested_plan === plan.id ? "border-white bg-[#222930]" : "border-[#2C353D]"}`}
                  >
                    <div className="font-semibold">{plan.name}</div>
                    <div className="text-sm text-[#8E9BA8]">{plan.detail}</div>
                  </button>
                ))}
              </div>
              {form.requested_plan === "enterprise" && (
                <p className="text-sm text-amber-200/90 mb-4">Enterprise limits and team seats are set after you contact the team. Submit the request and we will follow up.</p>
              )}
              <div className="flex gap-3">
                <button onClick={() => setStep(3)} className="flex-1 border border-[#2C353D] rounded-md py-3 text-sm cursor-pointer">Back</button>
                <button
                  disabled={saving}
                  onClick={() => save(true)}
                  className="flex-1 bg-white text-[#161B1F] font-bold rounded-md py-3 text-sm cursor-pointer disabled:opacity-50"
                >
                  {saving ? "Submitting..." : "Submit request"}
                </button>
              </div>
            </>
          )}

          {step === 5 && (
            <div className="text-center">
              <Clock className="w-8 h-8 mx-auto mb-4 text-[#CBD5E1]" />
              <h1 className="text-2xl font-bold mb-2">
                {org?.status === "suspended" ? "This account is suspended" : "Waiting for approval"}
              </h1>
              <p className="text-sm text-[#8E9BA8]">
                {org?.status === "suspended"
                  ? "Sending is turned off until a Super Admin restores the organization. Campaigns that were running have been paused."
                  : `Requested package: ${org?.requested_plan || "basic"}. Mail, scraping, and AI stay off until this account is approved.`}
              </p>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
