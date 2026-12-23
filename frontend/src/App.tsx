import { BrowserRouter, Route, Routes } from 'react-router'
import Layout from './components/Layout'
import Dashboard from './pages/Dashboard'
import History from './pages/History'
import ImageAnalysis from './pages/ImageAnalysis'
import InvestigationDetail from './pages/InvestigationDetail'
import NewInvestigation from './pages/NewInvestigation'
import Planned from './pages/Planned'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="new" element={<NewInvestigation />} />
          <Route path="history" element={<History />} />
          <Route path="investigations/:id" element={<InvestigationDetail />} />
          <Route path="image" element={<ImageAnalysis />} />
          <Route path="video" element={<Planned title="Video analysis" milestone={3} what="Frame-level facial manipulation findings and temporal consistency checks" />} />
          <Route path="claims" element={<Planned title="Claim verification" milestone={3} what="Extracted factual statements with supporting and contradicting evidence" />} />
          <Route path="audio" element={<Planned title="Audio analysis" milestone={4} what="Synthetic speech indicators and extracted audio features" />} />
          <Route path="research" element={<Planned title="Research lab" milestone={5} what="Cross-modal Evidence Fusion experiments, baselines and ablation results" />} />
          <Route path="graph" element={<Planned title="Evidence graph" milestone={6} what="Relationships between media, claims, sources and findings" />} />
          <Route path="reports" element={<Planned title="Reports" milestone={7} what="Structured investigation reports with assessments and verification steps" />} />
          <Route path="settings" element={<Planned title="Settings" milestone={7} what="Processing limits and model options" />} />
          <Route path="*" element={<p>Page not found.</p>} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
