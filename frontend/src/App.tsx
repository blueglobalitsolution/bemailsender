import { Routes, Route, Navigate } from "react-router-dom";
import Login from "./pages/Login";
import Register from "./pages/Register";
import ForgotPassword from "./pages/ForgotPassword";
import DashboardLayout from "./components/DashboardLayout";
import Campaigns from "./pages/Campaigns";
import Wizard from "./pages/Wizard";
import Templates from "./pages/Templates";
import CampaignLogs from "./pages/CampaignLogs";
import Identities from "./pages/Identities";
import SavedCSVs from "./pages/SavedCSVs";
import Analytics from "./pages/Analytics";
import Inbox from "./pages/Inbox";
import PublicLandingPage from "./pages/PublicLandingPage";
import LandingPages from "./pages/LandingPages";
import LeadScraper from "./pages/LeadScraper";
import AIChatbot from "./pages/AIChatbot";
import Settings from "./pages/Settings";
import Onboarding from "./pages/Onboarding";
import PlatformLogin from "./pages/platform/PlatformLogin";
import PlatformLayout from "./pages/platform/PlatformLayout";
import PlatformHome from "./pages/platform/PlatformHome";
import PlatformAccounts from "./pages/platform/PlatformAccounts";
import PlatformMailboxes from "./pages/platform/PlatformMailboxes";
import PlatformPackages from "./pages/platform/PlatformPackages";
import PlatformAccount from "./pages/platform/PlatformAccount";
import PlatformQuality from "./pages/platform/PlatformQuality";
import PlatformAIEngine from "./pages/platform/PlatformAIEngine";
import UpgradeNotice from "./components/UpgradeNotice";
import { ToastProvider } from "./components/Toast";
import { TooltipLanguageProvider } from "./context/TooltipLanguageContext";
import { homeFor, SessionProvider, useSession } from "./context/SessionContext";

function AppRoutes() {
  const { user, ready } = useSession();
  if (!ready) return null;

  const caps = user?.capabilities;
  const customerHome = homeFor(user);
  const mailerOpen = Boolean(user && user.role !== "super_admin" && customerHome !== "/onboarding");

  return (
    <Routes>
      <Route path="/p/:slug" element={<PublicLandingPage />} />
      <Route path="/login" element={user ? <Navigate to={customerHome} replace /> : <Login />} />
      <Route path="/platform/login" element={user ? <Navigate to={customerHome} replace /> : <PlatformLogin />} />
      <Route path="/register" element={user ? <Navigate to={customerHome} replace /> : <Register />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />

      {user?.role === "super_admin" && (
        <Route path="/platform" element={<PlatformLayout />}>
          <Route index element={<PlatformHome />} />
          <Route path="accounts" element={<PlatformAccounts />} />
          <Route path="accounts/:id" element={<PlatformAccount />} />
          <Route path="mailboxes" element={<PlatformMailboxes />} />
          <Route path="packages" element={<PlatformPackages />} />
          <Route path="quality" element={<PlatformQuality />} />
          <Route path="ai" element={<PlatformAIEngine />} />
        </Route>
      )}

      {user && user.role !== "super_admin" && customerHome === "/onboarding" && (
        <Route path="/onboarding" element={<Onboarding />} />
      )}

      {mailerOpen && (
        <Route path="/" element={<DashboardLayout />}>
          <Route index element={<Navigate to="/analytics" replace />} />
          <Route path="analytics" element={<Analytics />} />
          <Route path="inbox" element={<Inbox />} />
          <Route path="campaigns" element={<Analytics />} />
          <Route path="campaigns/:id/logs" element={<CampaignLogs />} />
          <Route path="wizard" element={<Wizard />} />
          <Route path="templates" element={<Templates />} />
          <Route path="landing-pages" element={caps?.ai ? <LandingPages /> : <UpgradeNotice feature="Landing pages" />} />
          <Route path="chatbot" element={caps?.ai ? <AIChatbot /> : <UpgradeNotice feature="The AI chatbot" />} />
          <Route path="identities" element={<Identities />} />
          <Route path="saved-csvs" element={<SavedCSVs />} />
          <Route path="lead-scraper" element={caps?.scrape ? <LeadScraper /> : <UpgradeNotice feature="Lead scraping" />} />
          <Route path="settings" element={<Settings />} />
        </Route>
      )}

      <Route path="*" element={<Navigate to={user ? customerHome : "/login"} replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <SessionProvider>
      <ToastProvider>
        <TooltipLanguageProvider>
          <AppRoutes />
        </TooltipLanguageProvider>
      </ToastProvider>
    </SessionProvider>
  );
}
