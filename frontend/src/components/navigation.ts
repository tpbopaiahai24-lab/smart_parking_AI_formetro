import { LayoutDashboard, ParkingSquare, Cctv, ChartNoAxesCombined, TrendingUp, CarFront, Film, ListChecks, FlaskConical } from 'lucide-react'
export const navigation = [
  { label: 'Overview', path: '/', icon: LayoutDashboard, description: 'Your parking operations at a glance.' },
  { label: 'Live Parking', path: '/live-parking', icon: ParkingSquare, description: 'Monitor parking availability when live data is connected.' },
  { label: 'CCTV Cameras', path: '/cctv-cameras', icon: Cctv, description: 'View connected cameras and feed status.' },
  { label: 'Video Analysis', path: '/recordings', icon: Film, description: 'Process recorded CCTV videos.' },
  { label: 'Analytics', path: '/analytics', icon: ChartNoAxesCombined, description: 'Explore parking trends when operational data is available.' },
  { label: 'Availability Forecasts', path: '/demand-prediction', icon: TrendingUp, description: 'Review estimated future parking occupancy.' },
  { label: 'Recommendations', path: '/recommendations', icon: ListChecks, description: 'Compare eligible parking facilities.' },
  { label: 'Research', path: '/research', icon: FlaskConical, description: 'Review simulations and real-data experiments.' },
  { label: 'My Parking', path: '/my-parking', icon: CarFront, description: 'Record and review manually saved parking locations.' },
]
