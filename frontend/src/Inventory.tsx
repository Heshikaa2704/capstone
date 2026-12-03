import { useEffect, useState } from 'react'
import { Activity, Cable, CircleAlert, Network, Router, Server } from 'lucide-react'

type Device = {
  device_id: string
  name: string
  device_type: 'router' | 'switch' | 'server'
  ip_address: string
  status: 'online' | 'offline'
}

type LoadState =
  | { kind: 'loading' }
  | { kind: 'error' }
  | { kind: 'ready'; devices: Device[] }

const deviceIcons = { router: Router, switch: Cable, server: Server }

function Inventory() {
  const [state, setState] = useState<LoadState>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    fetch('/devices', { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error('Unable to load devices')
        return response.json() as Promise<Device[]>
      })
      .then((devices) => {
        if (!Array.isArray(devices)) throw new Error('Invalid device response')
        setState({ kind: 'ready', devices })
      })
      .catch(() => {
        if (!controller.signal.aborted) setState({ kind: 'error' })
      })
    return () => controller.abort()
  }, [attempt])

  const devices = state.kind === 'ready' ? state.devices : []
  const online = devices.filter((device) => device.status === 'online').length
  const offline = devices.filter((device) => device.status === 'offline').length
  const metrics = [
    { label: 'Total Devices', value: devices.length, tone: 'total', icon: Network },
    { label: 'Online Devices', value: online, tone: 'online', icon: Activity },
    { label: 'Offline Devices', value: offline, tone: 'offline', icon: CircleAlert },
  ]

  return (
    <main className="dashboard">
      <header className="topbar">
        <div className="brand-mark" aria-hidden="true"><Activity size={21} strokeWidth={2.2} /></div>
        <div>
          <h1>NetPulse</h1>
          <p>Network Monitoring Dashboard</p>
        </div>
        <div className="topbar-label"><span className="topbar-dot" /> INVENTORY</div>
      </header>

      <section className="metrics" aria-label="Device summary">
        {metrics.map(({ label, value, tone, icon: Icon }) => (
          <div className={`metric metric-${tone}`} key={label}>
            <div className="metric-top"><span>{label}</span><Icon size={18} aria-hidden="true" /></div>
            <strong>{state.kind === 'ready' ? value : '-'}</strong>
            <span className="metric-caption">{tone === 'total' ? 'In inventory' : tone === 'online' ? 'Available' : 'Unavailable'}</span>
          </div>
        ))}
      </section>

      <section className="inventory" aria-labelledby="inventory-title">
        <div className="inventory-heading">
          <div>
            <p className="eyebrow">OVERVIEW</p>
            <h2 id="inventory-title">Device Inventory</h2>
          </div>
          {state.kind === 'ready' && <span className="device-count">{devices.length} {devices.length === 1 ? 'device' : 'devices'}</span>}
        </div>

        {state.kind === 'loading' && <div className="state" role="status">Loading devices...</div>}
        {state.kind === 'error' && (
          <div className="state error-state" role="alert">
            <CircleAlert size={20} aria-hidden="true" />
            <div><strong>Unable to load devices</strong><p>Check that the API is running, then try again.</p></div>
            <button type="button" onClick={() => { setState({ kind: 'loading' }); setAttempt((value) => value + 1) }}>Try again</button>
          </div>
        )}
        {state.kind === 'ready' && devices.length === 0 && <div className="state" role="status">No devices found.</div>}
        {state.kind === 'ready' && devices.length > 0 && (
          <div className="table-scroll" role="region" aria-label="Device inventory" tabIndex={0}>
            <table>
              <thead><tr><th scope="col">Device ID</th><th scope="col">Device Name</th><th scope="col">Device Type</th><th scope="col">IP Address</th><th scope="col">Status</th></tr></thead>
              <tbody>
                {devices.map((device) => {
                  const Icon = deviceIcons[device.device_type]
                  return (
                    <tr key={device.device_id}>
                      <td className="device-id">{device.device_id}</td>
                      <td className="device-name">{device.name}</td>
                      <td><span className="device-type"><Icon size={14} aria-hidden="true" />{device.device_type}</span></td>
                      <td className="device-ip">{device.ip_address}</td>
                      <td><span className={`status status-${device.status}`}><span aria-hidden="true" />{device.status}</span></td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <footer>NETPULSE <span>/</span> DEVICE INVENTORY</footer>
    </main>
  )
}

export default Inventory