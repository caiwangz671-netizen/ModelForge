import { lazy, Suspense } from 'react';
import { useTranslation } from 'react-i18next';
import { BrowserRouter, HashRouter, Navigate, Routes, Route, useLocation } from 'react-router-dom';
import { AnimatePresence } from 'framer-motion';
import { PageTransition } from '@/components/layout/PageTransition';
import { Layout } from '@/components/layout/Layout';
import { Home } from '@/pages/Home';
import { Toaster } from '@/components/ui/toaster';
import { FirstLaunchGuide } from '@/components/onboarding/FirstLaunchGuide';

const Models = lazy(() => import('@/pages/Models').then(module => ({ default: module.Models })));
const Chat = lazy(() => import('@/pages/Chat').then(module => ({ default: module.Chat })));
const Memory = lazy(() => import('@/pages/Memory').then(module => ({ default: module.Memory })));
const Settings = lazy(() => import('@/pages/Settings').then(module => ({ default: module.Settings })));
const ComputerUse = lazy(() => import('@/pages/ComputerUse').then(module => ({ default: module.ComputerUse })));
const MathTest = lazy(() => import('@/components/MathTest').then(module => ({ default: module.MathTest })));

function AnimatedRoutes() {
  const location = useLocation();

  return (
    <AnimatePresence mode="wait">
      <Routes location={location} key={location.pathname}>
        <Route path="/" element={<PageTransition><Home /></PageTransition>} />
        <Route path="/models" element={<PageTransition><Models /></PageTransition>} />
        <Route path="/chat" element={<PageTransition><Chat /></PageTransition>} />
        <Route path="/downloads" element={<Navigate to="/models?tab=transfers" replace />} />
        <Route path="/memory" element={<PageTransition><Memory /></PageTransition>} />
        <Route path="/settings" element={<PageTransition><Settings /></PageTransition>} />
        <Route path="/computer-use" element={<PageTransition><ComputerUse /></PageTransition>} />
        <Route path="/test/math" element={<PageTransition><MathTest /></PageTransition>} />
      </Routes>
    </AnimatePresence>
  );
}

function App() {
  const { t } = useTranslation();
  const Router = import.meta.env.VITE_DESKTOP === 'true' ? HashRouter : BrowserRouter;

  return (
    <Router>
      <Layout>
        <Suspense fallback={<div role="status" className="p-6">{t('common.loading')}</div>}>
          <AnimatedRoutes />
        </Suspense>
      </Layout>
      <FirstLaunchGuide />
      <Toaster />
    </Router>
  );
}

export default App;
