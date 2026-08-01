import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '@/services/api'
import { useAppDispatch } from '@/app/store'
import { addToCart } from '@/features/cart/cartSlice'
import { Search, Plus, Loader2 } from 'lucide-react'
import toast from 'react-hot-toast'

interface Product {
  id: string
  name: string
  description?: string
  price: number
  stock: number
  category?: string
  image_url?: string
}

export default function CatalogPage() {
  const dispatch = useAppDispatch()
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [minPrice, setMinPrice] = useState('')
  const [maxPrice, setMaxPrice] = useState('')
  const [page, setPage] = useState(1)

  // React Query fetching products from Gateway Service API
  const { data, isLoading, error } = useQuery({
    queryKey: ['products', page, category, search, minPrice, maxPrice],
    queryFn: async () => {
      const params: any = { page, page_size: 12 }
      if (category) params.category = category
      if (search) params.q = search
      if (minPrice) params.min_price = minPrice
      if (maxPrice) params.max_price = maxPrice
      
      const res = await api.get('/api/v1/products', { params })
      return res.data
    },
    placeholderData: (previousData) => previousData,
  })

  const handleAddToCart = (product: Product) => {
    dispatch(addToCart({
      productId: product.id,
      name: product.name,
      price: product.price,
      quantity: 1,
      imageUrl: product.image_url,
    }))
    toast.success(`${product.name} added to cart!`)
  }

  return (
    <div className="space-y-8">
      {/* Hero Banner */}
      <div className="relative rounded-3xl overflow-hidden bg-gradient-to-r from-brand-600 to-indigo-900 px-8 py-12 md:py-20 shadow-glow-lg text-center md:text-left">
        <div className="max-w-2xl relative z-10 space-y-4">
          <h1 className="text-4xl md:text-6xl font-black tracking-tight leading-tight">
            Discover Premium Products
          </h1>
          <p className="text-lg text-white/70">
            Secure distributed infrastructure delivering quality shopping straight to your doorstep.
          </p>
        </div>
        <div className="absolute right-0 bottom-0 top-0 w-1/3 bg-radial-gradient from-brand-500/20 to-transparent pointer-events-none"></div>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-col lg:flex-row gap-4 items-center justify-between glass p-6">
        <div className="relative w-full lg:max-w-md">
          <Search className="absolute left-3.5 top-3.5 text-white/40" size={18} />
          <input
            type="text"
            placeholder="Search products..."
            className="input-field pl-10"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <div className="flex flex-wrap items-center gap-3 w-full lg:w-auto">
          <select
            className="input-field max-w-[160px] bg-surface-900 border-white/10"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
          >
            <option value="">All Categories</option>
            <option value="Electronics">Electronics</option>
            <option value="Laptops">Laptops</option>
            <option value="Furniture">Furniture</option>
            <option value="Wearables">Wearables</option>
            <option value="Accessories">Accessories</option>
            <option value="Fashion">Fashion</option>
            <option value="Lifestyle">Lifestyle</option>
          </select>

          <input
            type="number"
            placeholder="Min Price"
            className="input-field max-w-[110px]"
            value={minPrice}
            onChange={(e) => setMinPrice(e.target.value)}
          />
          <input
            type="number"
            placeholder="Max Price"
            className="input-field max-w-[110px]"
            value={maxPrice}
            onChange={(e) => setMaxPrice(e.target.value)}
          />
        </div>
      </div>

      {/* Products Grid */}
      {isLoading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-6">
          {Array.from({ length: 8 }).map((_, idx) => (
            <div key={idx} className="card animate-pulse space-y-4">
              <div className="aspect-video rounded-xl bg-surface-800"></div>
              <div className="h-5 bg-surface-800 rounded w-3/4"></div>
              <div className="h-4 bg-surface-800 rounded w-1/2"></div>
              <div className="h-4 bg-surface-800 rounded w-full"></div>
              <div className="flex justify-between items-center pt-4">
                <div className="h-6 bg-surface-800 rounded w-1/3"></div>
                <div className="h-9 w-9 bg-surface-800 rounded-lg"></div>
              </div>
            </div>
          ))}
        </div>
      ) : error ? (
        <div className="text-center py-20 text-red-400 glass">
          Failed to load catalog. Please check gateway connection.
        </div>
      ) : data?.items?.length === 0 ? (
        <div className="text-center py-20 glass space-y-3">
          <p className="text-xl font-bold">No products found</p>
          <p className="text-white/50 text-sm">Try clearing filters or search terms.</p>
          <button onClick={() => { setCategory(''); setSearch(''); setMinPrice(''); setMaxPrice(''); }} className="btn-secondary text-xs py-2 px-4">
            Reset Filters
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-6">
          {data?.items?.map((product: Product) => (
            <div key={product.id} className="card flex flex-col justify-between group">
              <div className="space-y-4">
                <div className="relative aspect-video rounded-xl bg-surface-900 overflow-hidden">
                  <img
                    src={product.image_url || 'https://images.unsplash.com/photo-1523275335684-37898b6baf30?w=500&auto=format&fit=crop&q=60'}
                    alt={product.name}
                    className="object-cover w-full h-full group-hover:scale-105 transition-transform duration-300"
                  />
                  {product.stock === 0 && (
                    <span className="absolute top-2 right-2 badge-error">Out of Stock</span>
                  )}
                </div>

                <div>
                  <h3 className="font-semibold text-lg line-clamp-1">{product.name}</h3>
                  <p className="text-white/50 text-xs mt-1 capitalize">{product.category || 'General'}</p>
                  <p className="text-white/60 text-sm mt-2 line-clamp-2">{product.description || 'No description available.'}</p>
                </div>
              </div>

              <div className="flex items-center justify-between mt-6">
                <span className="text-xl font-bold">${Number(product.price).toFixed(2)}</span>
                <button
                  onClick={() => handleAddToCart(product)}
                  disabled={product.stock === 0}
                  className="btn-primary p-2.5 rounded-lg flex items-center justify-center"
                >
                  <Plus size={18} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Pagination controls */}
      {data && data.pages > 1 && (
        <div className="flex items-center justify-center gap-4 py-8">
          <button
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page === 1}
            className="btn-secondary py-2 px-4"
          >
            Prev
          </button>
          <span className="text-sm font-medium">Page {page} of {data.pages}</span>
          <button
            onClick={() => setPage((p) => Math.min(data.pages, p + 1))}
            disabled={page === data.pages}
            className="btn-secondary py-2 px-4"
          >
            Next
          </button>
        </div>
      )}
    </div>
  )
}
