import React, { useState } from 'react'
import { useForm } from 'react-hook-form'
import { api } from '@/services/api'
import { queryClient } from '@/app/queryClient'
import { PlusCircle, Loader2 } from 'lucide-react'
import toast from 'react-hot-toast'

export default function AdminDashboard() {
  const [loading, setLoading] = useState(false)
  const { register, handleSubmit, reset, formState: { errors } } = useForm()

  const onSubmit = async (data: any) => {
    setLoading(true)
    try {
      await api.post('/api/v1/products', {
        name: data.name,
        description: data.description,
        price: Number(data.price),
        stock: Number(data.stock),
        category: data.category,
        image_url: data.imageUrl,
      })
      toast.success('Product listed successfully!')
      reset()
      queryClient.invalidateQueries({ queryKey: ['products'] })
    } catch (err: any) {
      toast.error(err.response?.data?.message || 'Failed to list product.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-8">
      <div>
        <h2 className="text-3xl font-black">Vendor Dashboard</h2>
        <p className="text-white/60 mt-1">Manage product inventory and add new catalog items.</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Statistics or info */}
        <div className="lg:col-span-1 space-y-6">
          <div className="stat-card">
            <h4 className="text-white/60 text-sm">Active Listings</h4>
            <p className="text-4xl font-black text-brand-400">Manage Catalog</p>
            <p className="text-xs text-white/40 mt-2">Updates propagate to redis caches immediately.</p>
          </div>
        </div>

        {/* Create Product Form */}
        <div className="lg:col-span-2 glass p-8 shadow-glow">
          <h3 className="text-xl font-bold flex items-center gap-2 border-b border-white/10 pb-4 mb-6">
            <PlusCircle size={20} className="text-brand-500" />
            <span>Add New Product</span>
          </h3>

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="text-sm font-medium text-white/85">Product Name</label>
                <input
                  type="text"
                  placeholder="e.g. Wireless Mouse"
                  className="input-field"
                  {...register('name', { required: 'Product name is required' })}
                />
                {errors.name && <p className="text-xs text-red-400">{errors.name.message as string}</p>}
              </div>

              <div className="space-y-2">
                <label className="text-sm font-medium text-white/85">Category</label>
                <select className="input-field bg-surface-900 border-white/10" {...register('category', { required: true })}>
                  <option value="electronics">Electronics</option>
                  <option value="apparel">Apparel</option>
                  <option value="home">Home & Kitchen</option>
                  <option value="books">Books</option>
                </select>
              </div>
            </div>

            <div className="space-y-2">
              <label className="text-sm font-medium text-white/85">Description</label>
              <textarea
                placeholder="Product details, specs, features..."
                className="input-field min-h-[100px]"
                {...register('description')}
              />
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="text-sm font-medium text-white/85">Price ($)</label>
                <input
                  type="number"
                  step="0.01"
                  placeholder="29.99"
                  className="input-field"
                  {...register('price', { required: 'Price is required', min: { value: 0.01, message: 'Price must be > 0' } })}
                />
                {errors.price && <p className="text-xs text-red-400">{errors.price.message as string}</p>}
              </div>

              <div className="space-y-2">
                <label className="text-sm font-medium text-white/85">Initial Stock</label>
                <input
                  type="number"
                  placeholder="100"
                  className="input-field"
                  {...register('stock', { required: 'Stock count is required', min: { value: 0, message: 'Stock must be >= 0' } })}
                />
                {errors.stock && <p className="text-xs text-red-400">{errors.stock.message as string}</p>}
              </div>
            </div>

            <div className="space-y-2">
              <label className="text-sm font-medium text-white/85">Image URL</label>
              <input
                type="url"
                placeholder="https://images.unsplash.com/... (optional)"
                className="input-field"
                {...register('imageUrl')}
              />
            </div>

            <button type="submit" disabled={loading} className="btn-primary w-full mt-4">
              {loading ? <Loader2 className="animate-spin" size={20} /> : 'List Product'}
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
