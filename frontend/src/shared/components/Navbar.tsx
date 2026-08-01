import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAppDispatch, useAppSelector } from '@/app/store'
import { logout } from '@/features/auth/authSlice'
import { ShoppingCart, LogOut, Shield, Bell } from 'lucide-react'
import toast from 'react-hot-toast'

export const Navbar = () => {
  const navigate = useNavigate()
  const dispatch = useAppDispatch()
  const { isAuthenticated, user } = useAppSelector((state) => state.auth)
  const cartItems = useAppSelector((state) => state.cart.items)
  const cartCount = cartItems.reduce((acc, item) => acc + item.quantity, 0)
  const [notifications, setNotifications] = useState<any[]>([])
  const [showNotifications, setShowNotifications] = useState(false)

  // Real-time WebSocket connection to notification service via API Gateway
  useEffect(() => {
    if (!isAuthenticated || !user) return

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const host = window.location.host || 'localhost:8000'
    const wsUrl = `${protocol}//${host}/ws/notifications/${user.id}`
    
    let ws: WebSocket
    let reconnectTimeout: any

    const connect = () => {
      ws = new WebSocket(wsUrl)
      
      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          if (data.type === 'NOTIFICATION') {
            toast.success(`${data.subject}: ${data.message}`)
            setNotifications((prev) => [data, ...prev].slice(0, 10))
          }
        } catch (_) {}
      }

      ws.onclose = () => {
        reconnectTimeout = setTimeout(connect, 5000)
      }
    }

    connect()

    return () => {
      if (ws) ws.close()
      clearTimeout(reconnectTimeout)
    }
  }, [isAuthenticated, user])

  const handleLogout = () => {
    dispatch(logout())
    toast.success('Logged out successfully')
    navigate('/login')
  }

  const roleName = typeof user?.role === 'string' ? user.role : (user?.role?.name || 'customer')

  return (
    <nav className="sticky top-0 z-50 bg-surface-900/80 backdrop-blur-xl border-b border-white/10">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          <div className="flex items-center gap-8">
            <Link to="/" className="text-2xl font-black bg-gradient-to-r from-brand-400 to-brand-600 bg-clip-text text-transparent hover:opacity-95 transition-opacity">
              ShopWave
            </Link>
            <Link to="/" className="text-surface-100 hover:text-white transition-colors hidden sm:block">
              Catalog
            </Link>
          </div>

          <div className="flex items-center gap-4">
            {isAuthenticated && user && (
              <>
                {(roleName === 'admin' || roleName === 'vendor') && (
                  <Link to="/admin" className="btn-ghost flex items-center gap-1.5 text-brand-400 hover:text-brand-300">
                    <Shield size={18} />
                    <span>Dashboard</span>
                  </Link>
                )}

                {/* Notifications Panel */}
                <div className="relative">
                  <button
                    onClick={() => setShowNotifications(!showNotifications)}
                    className="btn-ghost p-2 relative"
                  >
                    <Bell size={20} />
                    {notifications.length > 0 && (
                      <span className="absolute top-1 right-1 w-2.5 h-2.5 bg-brand-500 rounded-full animate-pulse"></span>
                    )}
                  </button>

                  {showNotifications && (
                    <div className="absolute right-0 mt-2 w-80 glass-dark shadow-glow p-4 z-50">
                      <h4 className="font-semibold text-sm border-b border-white/10 pb-2 mb-2 flex justify-between items-center">
                        <span>Notifications</span>
                        <button onClick={() => setNotifications([])} className="text-xs text-brand-400 hover:text-brand-300">Clear</button>
                      </h4>
                      <div className="max-h-60 overflow-y-auto space-y-2">
                        {notifications.length === 0 ? (
                          <p className="text-xs text-white/40 text-center py-4">No new notifications</p>
                        ) : (
                          notifications.map((n, idx) => (
                            <div key={idx} className="p-2 hover:bg-white/5 rounded-lg text-xs">
                              <p className="font-medium text-white">{n.subject}</p>
                              <p className="text-white/60">{n.message}</p>
                            </div>
                          ))
                        )}
                      </div>
                    </div>
                  )}
                </div>

                <Link to="/orders" className="text-surface-100 hover:text-white transition-colors">
                  My Orders
                </Link>
              </>
            )}

            <Link to="/cart" className="btn-ghost flex items-center gap-2 relative">
              <ShoppingCart size={20} />
              {cartCount > 0 && (
                <span className="absolute -top-1 -right-1 bg-brand-500 text-white text-[10px] font-bold rounded-full w-5 h-5 flex items-center justify-center border border-surface-900">
                  {cartCount}
                </span>
              )}
            </Link>

            {isAuthenticated && user ? (
              <div className="flex items-center gap-3 ml-2 border-l border-white/15 pl-4">
                <div className="flex flex-col text-right hidden md:flex">
                  <span className="text-sm font-medium">{user.username}</span>
                  <span className="text-xs text-white/50 capitalize">{roleName}</span>
                </div>
                <button onClick={handleLogout} className="btn-ghost text-red-400 hover:bg-red-500/10 hover:text-red-300 p-2">
                  <LogOut size={18} />
                </button>
              </div>
            ) : (
              <Link to="/login" className="btn-primary py-2 px-4 text-sm">
                Login / Sign Up
              </Link>
            )}
          </div>
        </div>
      </div>
    </nav>
  )
}
