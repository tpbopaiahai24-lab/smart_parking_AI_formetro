import { Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { CamerasPage } from './pages/CamerasPage'
import { LiveParkingPage } from './pages/LiveParkingPage'
import { Overview } from './pages/Overview'
import { WorkspacePage } from './pages/WorkspacePage'
import { RecordingsPage } from './pages/RecordingsPage'
import { AnalyticsPage } from './pages/AnalyticsPage'
import { PredictionsPage } from './pages/PredictionsPage'
import { RecommendationsPage } from './pages/RecommendationsPage'
import { MyParkingPage } from './pages/MyParkingPage'
import { ParkingMapPage } from './pages/ParkingMapPage'
import { GatePage } from './pages/GatePage'
import { DataImportPage } from './pages/DataImportPage'
import { ResearchPage } from './pages/ResearchPage'
export default function App() {
  return (
    <Routes><Route element={<Layout />}>
      <Route index element={<Overview />} />
      <Route path="parking-map" element={<ParkingMapPage />} />
      <Route path="gate" element={<GatePage />} />
      <Route path="data-import" element={<DataImportPage />} />
      <Route path="cctv-cameras" element={<CamerasPage />} />
      <Route path="live-parking" element={<LiveParkingPage />} />
      <Route path="recordings" element={<RecordingsPage />} />
      <Route path="analytics" element={<AnalyticsPage />} />
      <Route path="demand-prediction" element={<PredictionsPage />} />
      <Route path="predictions" element={<PredictionsPage />} />
      <Route path="recommendations" element={<RecommendationsPage />} />
      <Route path="research" element={<ResearchPage />} />
      <Route path="my-parking" element={<MyParkingPage />} />
      <Route path="find-my-vehicle" element={<MyParkingPage />} />
      <Route path="*" element={<WorkspacePage />} />
    </Route></Routes>
  )
}
