import React, { useState, useEffect } from "react";
import { Cpu, RefreshCw, Save, Zap, CheckCircle2, AlertCircle, Terminal, Sparkles } from "lucide-react";
import { apiFetch } from "../../lib/api";

export default function PlatformAIEngine() {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [available, setAvailable] = useState(false);
  const [models, setModels] = useState<any[]>([]);
  const [variants, setVariants] = useState<any[]>([]);
  
  // Settings
  const [activeModel, setActiveModel] = useState("auto");
  const [activeVariant, setActiveVariant] = useState("standard");
  const [temperature, setTemperature] = useState(0.7);
  const [customInstructions, setCustomInstructions] = useState("");
  
  // Notices
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  
  // Live Test Sandbox
  const [testPrompt, setTestPrompt] = useState("Write a high-converting B2B cold email to a marketing agency offering lead automation.");
  const [testModel, setTestModel] = useState("auto");
  const [testVariant, setTestVariant] = useState("standard");
  const [testResult, setTestResult] = useState("");
  const [testing, setTesting] = useState(false);

  const loadData = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await apiFetch("/api/platform/ai/");
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Could not load AI configuration.");

      setAvailable(Boolean(data.available));
      if (data.models) setModels(data.models);
      if (data.variants) setVariants(data.variants);
      if (data.active_model) {
        setActiveModel(data.active_model);
        setTestModel(data.active_model);
      }
      if (data.active_variant) {
        setActiveVariant(data.active_variant);
        setTestVariant(data.active_variant);
      }
      if (data.temperature !== undefined) setTemperature(Number(data.temperature));
      if (data.custom_instructions !== undefined) setCustomInstructions(data.custom_instructions);
    } catch (err: any) {
      setError(err.message || "Network error loading AI settings.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setNotice("");
    setError("");
    try {
      const res = await apiFetch("/api/platform/ai/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          model: activeModel,
          variant: activeVariant,
          temperature,
          custom_instructions: customInstructions,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Failed to save AI configuration.");
      setNotice("Platform AI Engine settings saved successfully. All user campaigns & chatbots will use this configuration.");
    } catch (err: any) {
      setError(err.message || "Failed to save AI settings.");
    } finally {
      setSaving(false);
    }
  };

  const handleRunTest = async () => {
    if (!testPrompt.trim()) return;
    setTesting(true);
    setTestResult("");
    try {
      const res = await apiFetch("/api/platform/ai/test/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: testPrompt.trim(),
          model: testModel,
          variant: testVariant,
          custom_instructions: customInstructions,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Test execution failed.");
      setTestResult(data.output || "No output returned.");
    } catch (err: any) {
      setTestResult(`Error: ${err.message}`);
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="max-w-6xl space-y-8">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-[#31443a] pb-6">
        <div>
          <p className="text-[11px] tracking-[0.22em] uppercase text-[#d7b072]">Infrastructure</p>
          <h1 className="text-2xl font-bold tracking-tight text-white mt-1">Platform AI Engine Control</h1>
          <p className="text-xs text-[#9aab9f] mt-1">
            Centrally manage the OpenCode model, persona variation, and generation rules for all tenants.
          </p>
        </div>

        <button
          onClick={loadData}
          disabled={loading}
          className="self-start md:self-auto px-4 py-2 rounded border border-[#31443a] bg-[#18211c] hover:bg-[#243028] text-xs font-semibold text-[#f4f7f4] flex items-center gap-2 transition-colors cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Models
        </button>
      </div>

      {notice && (
        <div className="p-4 rounded-md border border-emerald-800/40 bg-emerald-950/20 text-emerald-300 text-xs flex items-center gap-2.5">
          <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-400" />
          <span>{notice}</span>
        </div>
      )}

      {error && (
        <div className="p-4 rounded-md border border-rose-800/40 bg-rose-950/20 text-rose-300 text-xs flex items-center gap-2.5">
          <AlertCircle className="w-4 h-4 shrink-0 text-rose-400" />
          <span>{error}</span>
        </div>
      )}

      {/* Main Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
        {/* Left Form: Super Admin Settings */}
        <div className="lg:col-span-7 space-y-6">
          <form onSubmit={handleSave} className="bg-[#18211c] border border-[#31443a] rounded-lg p-6 space-y-5">
            <div className="flex items-center justify-between border-b border-[#31443a] pb-4">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded bg-[#243028] border border-[#31443a] text-[#d7b072]">
                  <Cpu className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-white">Global AI Engine Configuration</h3>
                  <p className="text-[11px] text-[#9aab9f]">Enforced across all customer campaigns, chatbots & scrapers</p>
                </div>
              </div>

              <div className="flex items-center gap-2">
                <span className={`w-2 h-2 rounded-full ${available ? "bg-emerald-400 animate-pulse" : "bg-rose-400"}`} />
                <span className="text-[11px] font-mono text-[#9aab9f]">
                  {available ? "OpenCode v2 Active" : "OpenCode Offline"}
                </span>
              </div>
            </div>

            {/* Model & Variation Selectors */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-[#d7b072] mb-1.5 uppercase tracking-wider">
                  Platform AI Model
                </label>
                <select
                  value={activeModel}
                  onChange={(e) => setActiveModel(e.target.value)}
                  className="w-full bg-[#101614] border border-[#31443a] rounded p-2.5 text-xs text-white focus:outline-none focus:border-[#d7b072]"
                >
                  {models.map((m: any) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </select>
                <p className="text-[10px] text-[#9aab9f] mt-1">
                  Default model powering the entire SaaS platform.
                </p>
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#d7b072] mb-1.5 uppercase tracking-wider">
                  Model Variation / Persona
                </label>
                <select
                  value={activeVariant}
                  onChange={(e) => setActiveVariant(e.target.value)}
                  className="w-full bg-[#101614] border border-[#31443a] rounded p-2.5 text-xs text-white focus:outline-none focus:border-[#d7b072]"
                >
                  {variants.map((v: any) => (
                    <option key={v.id} value={v.id}>
                      {v.name}
                    </option>
                  ))}
                </select>
                <p className="text-[10px] text-[#9aab9f] mt-1">
                  Styling persona applied during generation.
                </p>
              </div>
            </div>

            {/* Creativity Slider */}
            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="block text-xs font-semibold text-[#d7b072] uppercase tracking-wider">
                  Temperature / Randomness: <span className="text-white font-mono">{temperature}</span>
                </label>
                <span className="text-[11px] text-[#9aab9f]">
                  {temperature <= 0.3 ? "Strict & Fact-Driven" : temperature >= 0.8 ? "Highly Creative" : "Balanced"}
                </span>
              </div>
              <input
                type="range"
                min="0.1"
                max="1.0"
                step="0.05"
                value={temperature}
                onChange={(e) => setTemperature(parseFloat(e.target.value))}
                className="w-full accent-[#d7b072] cursor-pointer"
              />
            </div>

            {/* Platform Instructions */}
            <div>
              <label className="block text-xs font-semibold text-[#d7b072] mb-1.5 uppercase tracking-wider">
                Platform-Wide System Rules & Guardrails
              </label>
              <textarea
                rows={3}
                value={customInstructions}
                onChange={(e) => setCustomInstructions(e.target.value)}
                placeholder="e.g. Always write professional, punchy B2B cold emails under 90 words with high readability and personalized merge tags {{name}} and {{company}}..."
                className="w-full bg-[#101614] border border-[#31443a] rounded p-3 text-xs text-white placeholder-[#5d7366] focus:outline-none focus:border-[#d7b072]"
              />
              <p className="text-[10px] text-[#9aab9f] mt-1">
                These rules are automatically injected into all user AI tasks.
              </p>
            </div>

            <div className="flex justify-end pt-2">
              <button
                type="submit"
                disabled={saving}
                className="bg-[#d7b072] hover:bg-[#c69f62] disabled:opacity-40 text-[#1a140c] font-bold text-xs px-6 py-2.5 rounded flex items-center gap-2 transition-colors cursor-pointer"
              >
                {saving ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
                {saving ? "Saving Configuration..." : "Save Platform Configuration"}
              </button>
            </div>
          </form>

          {/* Super Admin Live Interactive Sandbox */}
          <div className="bg-[#18211c] border border-[#31443a] rounded-lg p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-[#31443a] pb-3">
              <div className="flex items-center gap-2">
                <Terminal className="w-4 h-4 text-[#d7b072]" />
                <h3 className="text-sm font-bold text-white">Super Admin Live Sandbox</h3>
              </div>
              <span className="text-[11px] text-[#9aab9f]">Test changes live before deploying</span>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <span className="text-[10px] uppercase tracking-wider text-[#9aab9f] block mb-1">Test Model</span>
                <select
                  value={testModel}
                  onChange={(e) => setTestModel(e.target.value)}
                  className="w-full bg-[#101614] border border-[#31443a] rounded p-2 text-xs text-white"
                >
                  {models.map((m: any) => (
                    <option key={m.id} value={m.id}>{m.name}</option>
                  ))}
                </select>
              </div>

              <div>
                <span className="text-[10px] uppercase tracking-wider text-[#9aab9f] block mb-1">Test Variation</span>
                <select
                  value={testVariant}
                  onChange={(e) => setTestVariant(e.target.value)}
                  className="w-full bg-[#101614] border border-[#31443a] rounded p-2 text-xs text-white"
                >
                  {variants.map((v: any) => (
                    <option key={v.id} value={v.id}>{v.name}</option>
                  ))}
                </select>
              </div>
            </div>

            <textarea
              rows={3}
              value={testPrompt}
              onChange={(e) => setTestPrompt(e.target.value)}
              placeholder="Enter test prompt..."
              className="w-full bg-[#101614] border border-[#31443a] rounded p-3 text-xs text-white placeholder-[#5d7366] focus:outline-none focus:border-[#d7b072]"
            />

            <div className="flex justify-end">
              <button
                type="button"
                onClick={handleRunTest}
                disabled={testing || !testPrompt.trim()}
                className="px-5 py-2 rounded bg-white hover:bg-neutral-200 text-[#101614] text-xs font-bold flex items-center gap-2 transition-colors cursor-pointer"
              >
                {testing ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Zap className="w-3.5 h-3.5 fill-[#101614]" />}
                {testing ? "Executing in OpenCode..." : "Execute Test Prompt"}
              </button>
            </div>

            {testResult && (
              <div className="p-4 rounded bg-[#101614] border border-[#31443a] text-xs font-mono text-[#d7b072] whitespace-pre-wrap leading-relaxed">
                {testResult}
              </div>
            )}
          </div>
        </div>

        {/* Right Info & Model Pool */}
        <div className="lg:col-span-5 space-y-6">
          <div className="bg-[#18211c] border border-[#31443a] rounded-lg p-6 space-y-4">
            <div className="flex items-center gap-2 border-b border-[#31443a] pb-3">
              <Sparkles className="w-4 h-4 text-[#d7b072]" />
              <h3 className="text-sm font-bold text-white">OpenCode Model Catalog ({models.length})</h3>
            </div>

            <p className="text-xs text-[#9aab9f] leading-relaxed">
              OpenCode CLI is executing on the server. Models detected dynamically from local config and cloud registry:
            </p>

            <div className="space-y-2">
              {models.map((m: any) => (
                <div
                  key={m.id}
                  className={`p-3 rounded border text-xs flex items-center justify-between ${
                    m.id === activeModel
                      ? "border-[#d7b072] bg-[#243028]"
                      : "border-[#31443a] bg-[#101614]"
                  }`}
                >
                  <div>
                    <p className="font-semibold text-white">{m.name}</p>
                    <p className="text-[10px] font-mono text-[#9aab9f]">{m.id}</p>
                  </div>
                  {m.id === activeModel && (
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#d7b072] text-[#1a140c] font-bold">
                      ACTIVE
                    </span>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="bg-[#18211c] border border-[#31443a] rounded-lg p-6 space-y-3 text-xs text-[#9aab9f]">
            <h4 className="font-bold text-white uppercase text-[11px] tracking-wider text-[#d7b072]">
              Security & Tenant Isolation
            </h4>
            <p className="leading-relaxed">
              Customers never see API keys, model parameters, or OpenCode configuration. The platform server delegates tasks through local headless runners in isolated workspaces.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
