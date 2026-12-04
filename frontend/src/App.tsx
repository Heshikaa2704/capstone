import { useAuth } from './AuthContext'
import Inventory from './Inventory'
import LoginPage from './LoginPage'

export default function App() {
  const { user } = useAuth()
  return user ? <Inventory /> : <LoginPage />
}