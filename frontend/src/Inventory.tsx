import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Activity, Cable, CircleAlert, LogOut, Network, Plus, Router, Search, Server } from 'lucide-react'
import { ApiError } from './api'
import { useAuth } from './AuthContext'

type Device = {
  device_id: string
  name: string
  device_type: 'router' | 'switch' | 'server'
  ip_address: string
  status: 'online' | 'offline'
}

type LoadState =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'ready'; devices: Device[] }

type Analytics = {
  total_devices: number
  online_count: number
  offline_count: number
  device_groups: { device_type: string; status: string; count: number }[]
  total_alerts: number
  alerts_per_device: { device_id: string; name: string; alert_count: number }[]
  repeated_alert_devices: { device_id: string; name: string; alert_count: number }[]
  latest_alerts: { id: number; device_id: string; name: string; message: string; timestamp: string }[]
}

type AnalyticsState = { kind: 'loading' } | { kind: 'error'; message: string } | { kind: 'ready'; data: Analytics }

const deviceIcons = { router: Router, switch: Cable, server: Server }

function requestError(error: unknown): string {
  if (error instanceof ApiError && error.status === 403) return 'You do not have permission to perform this action.'
  if (error instanceof ApiError && error.status === 422) return 'Check the submitted fields and try again.'
  if (error instanceof ApiError && error.status === 409) return 'A device with this ID already exists.'
  return 'Unable to complete the request. Please try again.'
}

function Inventory() {
  const { user, logout, request } = useAuth()
  const [state, setState] = useState<LoadState>({ kind: 'loading' })
  const [analytics, setAnalytics] = useState<AnalyticsState>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')
  const [statusError, setStatusError] = useState('')
  const [updating, setUpdating] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    request<Device[]>('/devices', { signal: controller.signal })
      .then((devices) => {
        if (!Array.isArray(devices)) throw new Error('Invalid device response')
        setState({ kind: 'ready', devices })
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setState({ kind: 'error', message: requestError(error) })
      })
    return () => controller.abort()
  }, [attempt, request])

  useEffect(() => {
    const controller = new AbortController()
    request<Analytics>('/analytics/devices', { signal: controller.signal })
      .then((data) => setAnalytics({ kind: 'ready', data }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setAnalytics({ kind: 'error', message: requestError(error) })
      })
    return () => controller.abort()
  }, [attempt, request])

  function refresh() {
    setState({ kind: 'loading' })
    setAnalytics({ kind: 'loading' })
    setAttempt((value) => value + 1)
  }

  async function registerDevice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const fields = new FormData(form)
    setSaving(true)
    setFormError('')
    try {
      await request<Device>('/devices', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(Object.fromEntries(fields.entries())),
      })
      form.reset()
      setShowForm(false)
      refresh()
    } catch (error) {
      if (!(error instanceof DOMException && error.name === 'AbortError')) setFormError(requestError(error))
    } finally {
      setSaving(false)
    }
  }

  async function updateStatus(device: Device, status: Device['status']) {
    if (device.status === status) return
    setUpdating(device.device_id)
    setStatusError('')
    try {
      await request<Device>(`/devices/${encodeURIComponent(device.device_id)}/status`, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status }),
      })
      refresh()
    } catch (error) {
      if (!(error instanceof DOMException && error.name === 'AbortError')) setStatusError(requestError(error))
    } finally {
      setUpdating('')
    }
  }

  const devices = state.kind === 'ready' ? state.devices : []
  const filteredDevices = devices.filter((device) =>
    device.name.toLowerCase().includes(search.toLowerCase()) &&
    (!statusFilter || device.status === statusFilter) && (!typeFilter || device.device_type === typeFilter))
  const data = analytics.kind === 'ready' ? analytics.data : null
  const metrics = [
    { label: 'Total Devices', value: data?.total_devices, tone: 'total', icon: Network },
    { label: 'Online Devices', value: data?.online_count, tone: 'online', icon: Activity },
    { label: 'Offline Devices', value: data?.offline_count, tone: 'offline', icon: CircleAlert },
  ]

  return (
    <main className="dashboard">
      <header className="topbar">
        <div className="brand-mark" aria-hidden="true"><Activity size={21} strokeWidth={2.2} /></div>
        <div>
          <h1>NetPulse</h1>
          <p>Network Monitoring Dashboard</p>
        </div>
        <div className="account"><div><strong>{user?.username}</strong><span>{user?.role}</span></div><button type="button" className="logout-button" onClick={logout} title="Log out"><LogOut size={16} aria-hidden="true" /> Log out</button></div>
      </header>

      <section className="metrics" aria-label="Device summary">
        {metrics.map(({ label, value, tone, icon: Icon }) => (
          <div className={`metric metric-${tone}`} key={label}>
            <div className="metric-top"><span>{label}</span><Icon size={18} aria-hidden="true" /></div>
            <strong>{value ?? '-'}</strong>
            <span className="metric-caption">{tone === 'total' ? 'In inventory' : tone === 'online' ? 'Available' : 'Unavailable'}</span>
          </div>
        ))}
      </section>

      <section className="analytics" aria-labelledby="analytics-title">
        <div className="section-heading"><div><p className="eyebrow">INSIGHTS</p><h2 id="analytics-title">Device Analytics</h2></div></div>
        {analytics.kind === 'loading' && <div className="analytics-state" role="status">Loading analytics...</div>}
        {analytics.kind === 'error' && <div className="analytics-state error-state" role="alert">{analytics.message} <button type="button" onClick={refresh}>Try again</button></div>}
        {data && <>
          <div className="bar-legend"><span><i className="legend-online" />Online</span><span><i className="legend-offline" />Offline</span></div>
          <div className="bars">
            {(['router', 'switch', 'server'] as const).map((type) => {
              const online = data.device_groups.find((group) => group.device_type === type && group.status === 'online')?.count ?? 0
              const offline = data.device_groups.find((group) => group.device_type === type && group.status === 'offline')?.count ?? 0
              const total = online + offline
              return <div className="bar-row" key={type}><span className="bar-name">{type}</span><div className="bar-track" role="img" aria-label={`${type}: ${online} online, ${offline} offline`}><span className="bar-online" style={{ width: `${total ? online / total * 100 : 0}%` }} /><span className="bar-offline" style={{ width: `${total ? offline / total * 100 : 0}%` }} /></div><span className="bar-count">{online} / {offline}</span></div>
            })}
          </div>
          {data.total_devices === 0 && <p className="muted">No devices found.</p>}
          <div className="alert-heading"><div><p className="eyebrow">EVENTS</p><h2>Alert Analytics</h2></div><div className="alert-totals"><span><strong>{data.total_alerts}</strong> Total alerts</span><span><strong>{data.repeated_alert_devices.length}</strong> Repeated-alert devices</span></div></div>
          <div className="alert-layout">
            <div><h3>Repeated alerts</h3>{data.repeated_alert_devices.length === 0 ? <p className="muted">No repeated alerts.</p> : <div className="table-scroll"><table className="alert-table"><thead><tr><th>Device</th><th>Alerts</th></tr></thead><tbody>{data.repeated_alert_devices.map((device) => <tr key={device.device_id}><td><strong>{device.name}</strong><small>{device.device_id}</small></td><td>{device.alert_count}</td></tr>)}</tbody></table></div>}</div>
            <div><h3>Latest alerts</h3>{data.latest_alerts.length === 0 ? <p className="muted">No alerts yet.</p> : <div className="latest-list">{data.latest_alerts.map((alert) => <article className="latest-alert" key={alert.id}><div><strong>{alert.name}</strong><time dateTime={alert.timestamp}>{new Date(alert.timestamp).toLocaleString()}</time></div><p>{alert.message}</p></article>)}</div>}</div>
          </div>
        </>}
      </section>

      <section className="inventory" aria-labelledby="inventory-title">
        <div className="inventory-heading">
          <div>
            <p className="eyebrow">OVERVIEW</p>
            <h2 id="inventory-title">Device Inventory</h2>
          </div>
          <div className="heading-actions">{state.kind === 'ready' && <span className="device-count">{filteredDevices.length} {filteredDevices.length === 1 ? 'device' : 'devices'}</span>}{user?.role === 'admin' && <button className="primary-button" type="button" onClick={() => { setShowForm(!showForm); setFormError('') }}><Plus size={16} aria-hidden="true" />{showForm ? 'Cancel' : 'Add Device'}</button>}</div>
        </div>

        {user?.role === 'admin' && showForm && <form className="device-form" onSubmit={registerDevice}>
          <label>Device ID<input name="device_id" required /></label><label>Device name<input name="name" required /></label><label>Device type<select name="device_type"><option value="router">Router</option><option value="switch">Switch</option><option value="server">Server</option></select></label><label>IP address<input name="ip_address" required placeholder="192.168.1.1" /></label><label>Status<select name="status"><option value="online">Online</option><option value="offline">Offline</option></select></label><button className="primary-button" type="submit" disabled={saving}>{saving ? 'Saving...' : 'Register device'}</button>{formError && <p className="form-error" role="alert">{formError}</p>}
        </form>}
        <div className="filters"><label className="search-field"><Search size={16} aria-hidden="true" /><span className="sr-only">Search device names</span><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search devices" /></label><label><span className="sr-only">Status filter</span><select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="">All statuses</option><option value="online">Online</option><option value="offline">Offline</option></select></label><label><span className="sr-only">Device type filter</span><select value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)}><option value="">All types</option><option value="router">Router</option><option value="switch">Switch</option><option value="server">Server</option></select></label><button className="clear-button" type="button" onClick={() => { setSearch(''); setStatusFilter(''); setTypeFilter('') }}>Clear Filters</button></div>
        {statusError && <p className="status-error" role="alert">{statusError}</p>}
        {state.kind === 'loading' && <div className="state" role="status">Loading devices...</div>}
        {state.kind === 'error' && (
          <div className="state error-state" role="alert">
            <CircleAlert size={20} aria-hidden="true" />
            <div><strong>Unable to load devices</strong><p>{state.message}</p></div>
            <button type="button" onClick={() => { setState({ kind: 'loading' }); setAttempt((value) => value + 1) }}>Try again</button>
          </div>
        )}
        {state.kind === 'ready' && filteredDevices.length === 0 && <div className="state" role="status">No devices found.</div>}
        {state.kind === 'ready' && filteredDevices.length > 0 && (
          <div className="table-scroll" role="region" aria-label="Device inventory" tabIndex={0}>
            <table>
              <thead><tr><th scope="col">Device ID</th><th scope="col">Device Name</th><th scope="col">Device Type</th><th scope="col">IP Address</th><th scope="col">Status</th></tr></thead>
              <tbody>
                {filteredDevices.map((device) => {
                  const Icon = deviceIcons[device.device_type]
                  return (
                    <tr key={device.device_id}>
                      <td className="device-id">{device.device_id}</td>
                      <td className="device-name">{device.name}</td>
                      <td><span className="device-type"><Icon size={14} aria-hidden="true" />{device.device_type}</span></td>
                      <td className="device-ip">{device.ip_address}</td>
                      <td>{user?.role === 'admin' ? <select className="status-select" aria-label={`Change status for ${device.name}`} value={device.status} disabled={Boolean(updating)} onChange={(event) => void updateStatus(device, event.target.value as Device['status'])}><option value="online">Online</option><option value="offline">Offline</option></select> : <span className={`status status-${device.status}`}><span aria-hidden="true" />{device.status}</span>}</td>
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