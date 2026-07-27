import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAppDispatch, useAppSelector } from '@/app/store'
import { removeFromCart, updateQuantity, clearCart } from '../cartSlice'
import { api } from '@/services/api'
import { Trash2, ShoppingBag, Plus, Minus, CreditCard, Loader2 } from 'lucide-react'
import toast from 'react-hot-toast'

export default function CartPage() {
  const navigate = useNavigate()
  const dispatch = useAppDispatch()
  const cartItems = useAppSelector((state) => state.cart.items)
  const isAuthenticated = useAppSelector((state) => state.auth.isAuthenticated)
  
  const [loading, setLoading] = useState(false)
  const [address, setAddress] = useState({
    street: '',
    city: '',
    state: '',
    zip_code: '',
    country: 'US',
  })

  const cartTotal = cartItems.reduce((acc, item) => acc + item.price * item.quantity, 0)

  const handleUpdateQty = (id: string, current: number, delta: number) => {
    const next = current + delta
    if (next <= 0) {
      dispatch(removeFromCart(id))
    } else {
      dispatch(updateQuantity({ productId: id, quantity: next }))
    }
  }

  const handleCheckout = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isAuthenticated) {
      toast.error('Please log in to complete checkout.')
      navigate('/login')
      return
    }

    if (!address.street || !address.city || !address.state || !address.zip_code) {
      toast.error('Please fill in complete shipping address.')
      return
    }

    setLoading(true)
    const idempotencyKey = crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).substring(2)

    try {
      await api.post('/api/v1/orders', {
        items: cartItems.map((item) => ({
          product_id: item.productId,
          product_name: item.name,
          quantity: item.quantity,
          unit_price: item.price,
        })),
        shipping_address: address,
        idempotency_key: idempotencyKey,
      })

      dispatch(clearCart())
      toast.success('Order placed! Initializing payment & reserving stock.')
      navigate('/orders')
    } catch (err: any) {
      toast.error(err.response?.data?.message || 'Failed to place order. Try again.')
    } finally {
      setLoading(false)
    }
  }

  if (cartItems.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[50vh] text-center space-y-4">
        <ShoppingBag size={64} className="text-white/20" />
        <h2 className="text-2xl font-bold">Your cart is empty</h2>
        <p className="text-white/60 max-w-sm">Browse the catalog to find items you want to buy.</p>
        <button onClick={() => navigate('/')} className="btn-primary mt-4">Continue Shopping</button>
      </div>
    )
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
      {/* Cart Items */}
      <div className="lg:col-span-2 space-y-6">
        <h2 className="text-3xl font-black">Shopping Cart</h2>
        <div className="space-y-4">
          {cartItems.map((item) => (
            <div key={item.productId} className="glass p-4 flex items-center justify-between gap-4">
              <div className="flex items-center gap-4">
                <img
                  src={item.imageUrl || 'https://images.unsplash.com/photo-1523275335684-37898b6baf30?w=150'}
                  alt={item.name}
                  className="w-16 h-16 object-cover rounded-lg bg-surface-900"
                />
                <div>
                  <h4 className="font-semibold text-base line-clamp-1">{item.name}</h4>
                  <p className="text-white/60 text-sm mt-1">${Number(item.price).toFixed(2)} each</p>
                </div>
              </div>

              <div className="flex items-center gap-4">
                <div className="flex items-center border border-white/10 rounded-lg bg-white/5">
                  <button onClick={() => handleUpdateQty(item.productId, item.quantity, -1)} className="p-2 hover:bg-white/5 rounded-l-lg"><Minus size={14} /></button>
                  <span className="px-3 font-semibold text-sm">{item.quantity}</span>
                  <button onClick={() => handleUpdateQty(item.productId, item.quantity, 1)} className="p-2 hover:bg-white/5 rounded-r-lg"><Plus size={14} /></button>
                </div>
                <button onClick={() => dispatch(removeFromCart(item.productId))} className="text-red-400 hover:text-red-300 p-2"><Trash2 size={18} /></button>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Checkout Sidebar */}
      <div className="glass p-6 h-fit space-y-6 shadow-glow">
        <h3 className="text-xl font-bold border-b border-white/10 pb-4">Order Summary</h3>
        
        <div className="space-y-2 text-sm text-white/80">
          <div className="flex justify-between">
            <span>Subtotal</span>
            <span>${cartTotal.toFixed(2)}</span>
          </div>
          <div className="flex justify-between">
            <span>Shipping</span>
            <span className="text-emerald-400">Free</span>
          </div>
          <div className="flex justify-between font-bold text-lg text-white border-t border-white/10 pt-4 mt-2">
            <span>Total</span>
            <span>${cartTotal.toFixed(2)}</span>
          </div>
        </div>

        <form onSubmit={handleCheckout} className="space-y-4 pt-4">
          <h4 className="text-sm font-semibold text-white/60">Shipping Address</h4>
          <input
            type="text"
            placeholder="Street Address"
            className="input-field"
            value={address.street}
            onChange={(e) => setAddress({ ...address, street: e.target.value })}
            required
          />
          <div className="grid grid-cols-2 gap-2">
            <input
              type="text"
              placeholder="City"
              className="input-field"
              value={address.city}
              onChange={(e) => setAddress({ ...address, city: e.target.value })}
              required
            />
            <input
              type="text"
              placeholder="State"
              className="input-field"
              value={address.state}
              onChange={(e) => setAddress({ ...address, state: e.target.value })}
              required
            />
          </div>
          <input
            type="text"
            placeholder="ZIP Code"
            className="input-field"
            value={address.zip_code}
            onChange={(e) => setAddress({ ...address, zip_code: e.target.value })}
            required
          />

          <button type="submit" disabled={loading} className="btn-primary w-full flex items-center justify-center gap-2 mt-4">
            {loading ? <Loader2 className="animate-spin" size={20} /> : (
              <>
                <CreditCard size={18} />
                <span>Place Order</span>
              </>
            )}
          </button>
        </form>
      </div>
    </div>
  )
}
