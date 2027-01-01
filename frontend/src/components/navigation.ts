import { LayoutDashboard, ParkingSquare, Cctv, ChartNoAxesCombined, TrendingUp, CarFront, Film, ListChecks, FlaskConical, Grid3x3, TicketCheck, FileSpreadsheet } from 'lucide-react'
export const navigation = [
  { label: 'Overview', path: '/', icon: LayoutDashboard, description: 'Your parking operations at a glance.' },
  { label: 'Parking Map', path: '/parking-map', icon: Grid3x3, description: 'See and update every parking bay.' },
  { label: 'Entry & Exit', path: '/gate', icon: TicketCheck, description: 'Check vehicles in and out and estimate fees.' },
  { label: 'Live Parking', path: '/live-parking', icon: ParkingSquare, description: 'Monitor parking availability when live data is connected.' },
  { label: 'CCTV Cameras', path: '/cctv-cameras', icon: Cctv, description: 'View connected cameras and feed status.' },
  { label: 'Photo & Video', path: '/recordings', icon: Film, description: 'Find free bays in photos and videos.' },
  { label: 'Analytics', path: '/analytics', icon: ChartNoAxesCombined, description: 'Explore parking trends when operational data is available.' },
  { label: 'Data Import', path: '/data-import', icon: FileSpreadsheet, description: 'Load past occupancy from Excel, CSV or JSON.' },
  { label: 'Availability Forecasts', path: '/demand-prediction', icon: TrendingUp, description: 'Review estimated future parking occupancy.' },
  { label: 'Recommendations', path: '/recommendations', icon: ListChecks, description: 'Compare eligible parking facilities.' },
  { label: 'Research', path: '/research', icon: FlaskConical, description: 'Review simulations and real-data experiments.' },
  { label: 'My Parking', path: '/my-parking', icon: CarFront, description: 'Record and review manually saved parking locations.' },
]
