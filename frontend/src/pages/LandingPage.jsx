import { Link } from "react-router-dom";
import { ArrowRight, CheckCircle2, Eye, FileLock2, History, Lock, Shield, Zap } from "lucide-react";
import { useAuth } from "../context/AuthContext";

export function LandingPage() {
  const { user } = useAuth();

  const pillars = [
    {
      icon: Lock,
      title: "Zero-Trust Server Authorization",
      desc: "Every document preview and download is verified on the backend against live PostgreSQL ownership and share records.",
    },
    {
      icon: Zap,
      title: "Instant Revocation",
      desc: "Revoking a recipient terminates access immediately. No cached tokens, no public bucket URLs, no stale signed links.",
    },
    {
      icon: Eye,
      title: "Granular View vs. Download",
      desc: "Recipients with VIEW permission can inspect documents securely without being allowed to call download endpoints.",
    },
    {
      icon: History,
      title: "Tamper-Evident Audit Trail",
      desc: "Every upload, share, view, download, and revocation is SHA-256 hash-chained and protected by append-only database triggers.",
    },
  ];

  return (
    <div className="min-h-screen bg-white text-slate-900">
      <header className="border-b border-slate-200 bg-navy-900 text-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-500/20 text-teal-400">
              <Shield className="h-5 w-5" />
            </div>
            <span className="text-xl font-bold tracking-tight">TrustVault</span>
          </div>
          <div className="flex items-center gap-3">
            {user ? (
              <Link
                to="/dashboard"
                className="rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 transition"
              >
                Open Dashboard
              </Link>
            ) : (
              <>
                <Link
                  to="/login"
                  className="rounded-xl px-4 py-2 text-sm font-medium text-slate-200 hover:text-white transition"
                >
                  Sign In
                </Link>
                <Link
                  to="/register"
                  className="rounded-xl bg-teal-500 px-4 py-2 text-sm font-semibold text-navy-950 hover:bg-teal-400 transition"
                >
                  Create Account
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <section className="bg-gradient-to-b from-navy-900 via-navy-800 to-navy-900 text-white py-20 px-6">
        <div className="mx-auto max-w-5xl text-center">
          <div className="inline-flex items-center gap-2 rounded-full border border-teal-400/30 bg-teal-500/10 px-4 py-1.5 text-xs font-semibold text-teal-300 mb-6">
            <FileLock2 className="h-3.5 w-3.5" />
            Private Storage • Real-Time Revocation • SHA-256 Audit Chain
          </div>
          <h1 className="text-4xl sm:text-5xl font-extrabold tracking-tight leading-tight">
            Share Sensitive Documents Without Losing Control
          </h1>
          <p className="mx-auto mt-5 max-w-2xl text-lg text-slate-300 leading-relaxed">
            TrustVault keeps every file private behind an authenticated FastAPI proxy, enforces VIEW vs. DOWNLOAD permissions on every request, and logs every access in an append-only hash chain.
          </p>
          <div className="mt-8 flex flex-wrap justify-center gap-4">
            <Link
              to={user ? "/dashboard" : "/register"}
              className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-6 py-3 text-sm font-semibold text-white shadow-lg hover:bg-blue-500 transition"
            >
              {user ? "Go to Workspace" : "Get Started Securely"}
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              to="/login"
              className="inline-flex items-center gap-2 rounded-xl border border-slate-600 bg-navy-800/70 px-6 py-3 text-sm font-semibold text-slate-100 hover:bg-navy-700 transition"
            >
              Sign In to Vault
            </Link>
          </div>
        </div>
      </section>

      <section className="py-16 px-6 bg-slate-50">
        <div className="mx-auto max-w-6xl">
          <div className="text-center mb-12">
            <h2 className="text-2xl sm:text-3xl font-bold text-navy-900">
              Built Around Five Security Hard Gates
            </h2>
            <p className="mt-2 text-slate-600">
              Security is enforced in the backend and PostgreSQL database—never in client UI visibility.
            </p>
          </div>
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {pillars.map((p) => {
              const Icon = p.icon;
              return (
                <div
                  key={p.title}
                  className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm hover:shadow-md transition"
                >
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-navy-900 text-teal-400">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h3 className="mt-4 text-base font-bold text-navy-900">{p.title}</h3>
                  <p className="mt-2 text-sm text-slate-600 leading-relaxed">{p.desc}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      <section className="py-14 px-6 border-t border-slate-200 bg-white">
        <div className="mx-auto max-w-4xl rounded-2xl bg-navy-900 p-8 text-white flex flex-col sm:flex-row items-center justify-between gap-6">
          <div>
            <h3 className="text-xl font-bold">Cryptographic Integrity You Can Verify</h3>
            <ul className="mt-3 space-y-1.5 text-sm text-slate-300">
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-teal-400" />
                Argon2id password hashing + HTTP-only CSRF-protected sessions
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-teal-400" />
                Magic-byte upload inspection &amp; randomized private object keys
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-teal-400" />
                Database triggers blocking UPDATE/DELETE on audit history
              </li>
            </ul>
          </div>
          <Link
            to={user ? "/audit" : "/register"}
            className="shrink-0 rounded-xl bg-teal-500 px-5 py-3 text-sm font-semibold text-navy-950 hover:bg-teal-400 transition"
          >
            {user ? "Inspect Audit Trail" : "Create Free Account"}
          </Link>
        </div>
      </section>
    </div>
  );
}
