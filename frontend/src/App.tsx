import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider, useAuth } from './lib/auth';
import { Layout } from './components/Layout';
import { LoadingState } from './components/ui';
import { LoginPage } from './pages/LoginPage';
import { OverviewPage } from './pages/OverviewPage';
import { ICPBuilderPage } from './pages/ICPBuilderPage';
import { ProspectDiscoveryPage } from './pages/ProspectDiscoveryPage';
import { ProspectIntelligencePage } from './pages/ProspectIntelligencePage';
import { LeadScoringPage } from './pages/LeadScoringPage';
import { CRMManagementPage } from './pages/CRMManagementPage';
import { OutboundCampaignsPage } from './pages/OutboundCampaignsPage';
import { AutomationCenterPage } from './pages/AutomationCenterPage';
import { CampaignAnalyticsPage } from './pages/CampaignAnalyticsPage';
import { RevenueIntelligencePage } from './pages/RevenueIntelligencePage';
import { IntegrationsPage } from './pages/IntegrationsPage';
import { SettingsPage } from './pages/SettingsPage';

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, staleTime: 10_000 } },
});

function AppRoutes() {
  const { user, loading } = useAuth();
  if (loading) return <LoadingState label="Initializing Revenue Engine..." />;
  if (!user) return <LoginPage />;

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/icp" element={<ICPBuilderPage />} />
        <Route path="/discovery" element={<ProspectDiscoveryPage />} />
        <Route path="/intelligence" element={<ProspectIntelligencePage />} />
        <Route path="/scoring" element={<LeadScoringPage />} />
        <Route path="/crm" element={<CRMManagementPage />} />
        <Route path="/outbound" element={<OutboundCampaignsPage />} />
        <Route path="/automation" element={<AutomationCenterPage />} />
        <Route path="/campaigns" element={<CampaignAnalyticsPage />} />
        <Route path="/revenue" element={<RevenueIntelligencePage />} />
        <Route path="/integrations" element={<IntegrationsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
