import { BrowserRouter, Route, Routes } from 'react-router'
import Layout from './components/Layout'
import ClaimAnalysis from './pages/ClaimAnalysis'
import Dashboard from './pages/Dashboard'
import History from './pages/History'
import InvestigationDetail from './pages/InvestigationDetail'
import MediaAnalysis from './pages/MediaAnalysis'
import NewInvestigation from './pages/NewInvestigation'
import Planned from './pages/Planned'
import { Graph, Reports } from './pages/Reports'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="new" element={<NewInvestigation />} />
          <Route path="history" element={<History />} />
          <Route path="investigations/:id" element={<InvestigationDetail />} />
          <Route path="image" element={<MediaAnalysis key="image" kind="image" />} />
          <Route path="video" element={<MediaAnalysis key="video" kind="video" />} />
          <Route path="claims" element={<ClaimAnalysis />} />
          <Route path="audio" element={<MediaAnalysis key="audio" kind="audio" />} />
          <Route path="research" element={<Planned title="Research lab" what="Cross-modal Evidence Fusion experiments, baselines and ablation results" />} />
          <Route path="graph" element={<Graph />} />
          <Route path="reports" element={<Reports />} />
          <Route path="settings" element={<Planned title="Settings" what="Processing limits and model options" />} />
          <Route path="*" element={<p>Page not found.</p>} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
