import React, { useEffect } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/services/api'
import { useAppSelector } from '@/app/store'
import { Calendar, Package, CheckCircle, XCircle, Clock } from 'lucide-react'

interface OrderItem {
  product_id: string
  product_name: string
  quantity: number
  unit_price: number
  total_price: number
}

interface Order {
  id: string
  status: string
  saga_state: string
  total_amount: number
  created_at: string
  items: OrderItem[]
  shipping_address: {
    street: string
    city: string
    state: string
    zip_code: string
  }
}

export default function OrdersPage() {
  const queryClient = useQueryClient()
  const { user } = useAppSelector((state) => state.auth)

  // Query to fetch user orders via API Gateway
  const { data, isLoading } = useQuery({
    queryKey: ['orders'],
    queryFn: async () => {
      const res = await api.get('/api/v1/orders')
      return res.data.items || []
    },
  })

  // Real-time status updates via WebSocket
  useEffect(() => {
    if (!user) return

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const host = window.location.host || 'localhost:8000'
    const wsUrl = `${protocol}//${host}/ws/${user.id}`
    
    let ws: WebSocket
    let reconnectTimeout: any

    const connect = () => {
      ws = new WebSocket(wsUrl)
      
      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          if (data.type === 'ORDER_CONFIRMED' || data.type === 'ORDER_CANCELLED') {
            // Re-fetch orders instantly on Saga update
            queryClient.invalidateQueries({ queryKey: ['orders'] })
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
  }, [user, queryClient])

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'CONFIRMED':
        return <CheckCircle className="text-emerald-400" size={20} />
      case 'CANCELLED':
        return <XCircle className="text-red-400" size={20} />
      default:
        return <Clock className="text-amber-400" size={20} />
    }
  }

  const getBadgeClass = (status: string) => {
    switch (status) {
      case 'CONFIRMED':
        return 'badge-success'
      case 'CANCELLED':
        return 'badge-error'
      default:
        return 'badge-warning'
    }
  }

  if (isLoading) {
    return (
      <div className="flex justify-center items-center py-20">
        <div className="w-12 h-12 border-4 border-brand-500 border-t-transparent rounded-full animate-spin"></div>
      </div>
    )
  }

  return (
    <div className="space-y-8">
      <div>
        <h2 className="text-3xl font-black">My Orders</h2>
        <p className="text-white/60 mt-1">Track the status of your distributed Saga transactions.</p>
      </div>

      {data?.length === 0 ? (
        <div className="text-center py-12 glass">
          <p className="text-white/60">You haven't placed any orders yet.</p>
        </div>
      ) : (
        <div className="space-y-6">
          {data?.map((order: Order) => (
            <div key={order.id} className="glass p-6 space-y-6">
              {/* Order Header */}
              <div className="flex flex-wrap items-center justify-between gap-4 border-b border-white/10 pb-4">
                <div className="space-y-1">
                  <p className="text-xs text-white/40">Order ID: {order.id}</p>
                  <div className="flex items-center gap-2 text-sm text-white/60">
                    <Calendar size={14} />
                    <span>{new Date(order.created_at).toLocaleDateString()}</span>
                  </div>
                </div>

                <div className="flex items-center gap-3">
                  <span className={`badge ${getBadgeClass(order.status)}`}>
                    <span className="flex items-center gap-1.5 capitalize">
                      {getStatusIcon(order.status)}
                      {order.status}
                    </span>
                  </span>
                  <span className="text-xs text-white/40 border border-white/10 px-2.5 py-1 rounded-full uppercase">
                    Saga: {order.saga_state}
                  </span>
                </div>
              </div>

              {/* Order Items */}
              <div className="divide-y divide-white/5">
                {order.items.map((item) => (
                  <div key={item.product_id} className="py-4 flex items-center justify-between gap-4 first:pt-0 last:pb-0">
                    <div className="flex items-center gap-3">
                      <Package className="text-white/40" size={24} />
                      <div>
                        <h4 className="font-semibold text-sm">{item.product_name}</h4>
                        <p className="text-xs text-white/60 mt-0.5">Quantity: {item.quantity}</p>
                      </div>
                    </div>
                    <span className="font-semibold text-sm">${Number(item.total_price).toFixed(2)}</span>
                  </div>
                ))}
              </div>

              {/* Order Footer */}
              <div className="flex flex-wrap items-center justify-between gap-4 border-t border-white/10 pt-4 mt-4 text-sm text-white/60">
                <div>
                  <p className="font-semibold text-white/80">Shipping To:</p>
                  <p className="text-xs mt-1">
                    {order.shipping_address.street}, {order.shipping_address.city}, {order.shipping_address.state} {order.shipping_address.zip_code}
                  </p>
                </div>
                <div className="text-right">
                  <p className="text-xs">Total Amount</p>
                  <p className="text-2xl font-black text-white mt-1">${Number(order.total_amount).toFixed(2)}</p>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
