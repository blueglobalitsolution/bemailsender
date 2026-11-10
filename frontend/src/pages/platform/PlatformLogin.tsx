import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Eye, EyeOff, Lock, Shield } from "lucide-react";
import { getApiUrl } from "../../lib/api";
import { useSession } from "../../context/SessionContext";

export default function PlatformLogin() {
  const { signIn } = useSession();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");

  const handleLogin = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      const res = await fetch(getApiUrl("/api/auth/login/"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
        credentials: "include",
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.error || "Invalid credentials");
        return;
      }
      if (data.user?.role !== "super_admin") {
        await fetch(getApiUrl("/api/auth/logout/"), {
          method: "POST",
          headers: { Authorization: `Bearer ${data.access}` },
          credentials: "include",
        });
        setError("This console is only for Super Admin. Mail accounts use the main sign-in.");
        return;
      }
      signIn(data.access, data.user);
      navigate("/platform");
    } catch {
      setError("Network error. Please try again later.");
    }
  };

  return (
    <div className="control-console min-h-screen bg-[#101614] text-[#f4f7f4] flex items-center justify-center p-6">
      <div className="w-full max-w-md">
        <p className="text-[11px] tracking-[0.22em] uppercase text-[#d7b072] mb-3">Control console</p>
        <h1 className="text-4xl font-bold tracking-tight leading-none mb-3">Manage the accounts that send mail.</h1>
        <p className="text-sm text-[#9aab9f] mb-8">Super Admin reviews packages, mail quality, and misuse. This sign-in cannot launch a campaign.</p>

        <form onSubmit={handleLogin} className="bg-[#18211c] border border-[#31443a] rounded-xl p-8 space-y-5">
          {error && (
            <div className="bg-[#3a2420] border border-[#6b3a32] text-[#f0c2b8] text-sm rounded-md p-3">{error}</div>
          )}
          <label className="block text-xs uppercase tracking-widest text-[#9aab9f]">
            Email
            <span className="relative block mt-2">
              <Shield className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[#d7b072]" />
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                placeholder="you@example.com"
                className="w-full bg-[#101614] border border-[#31443a] rounded-md py-3 pl-10 pr-3 text-sm focus:outline-none focus:border-[#d7b072]"
              />
            </span>
          </label>
          <label className="block text-xs uppercase tracking-widest text-[#9aab9f]">
            Password
            <span className="relative block mt-2">
              <Lock className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[#d7b072]" />
              <input
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                className="w-full bg-[#101614] border border-[#31443a] rounded-md py-3 pl-10 pr-11 text-sm focus:outline-none focus:border-[#d7b072]"
              />
              <button
                type="button"
                onClick={() => setShowPassword((open) => !open)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-[#9aab9f] cursor-pointer"
                aria-label={showPassword ? "Hide password" : "Show password"}
              >
                {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </span>
          </label>
          <button type="submit" className="console-btn w-full font-bold rounded-md py-3 text-sm flex items-center justify-center gap-2 cursor-pointer">
            Open console <ArrowRight className="w-4 h-4" />
          </button>
        </form>
        <p className="mt-6 text-sm text-[#9aab9f]">
          Sending mail? <Link to="/login" className="text-[#f4f7f4] font-semibold hover:underline">Use the mail sign-in</Link>
        </p>
      </div>
    </div>
  );
}
