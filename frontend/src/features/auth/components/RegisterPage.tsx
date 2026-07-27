import React, { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate } from 'react-router-dom'
import { useAppDispatch } from '@/app/store'
import { setCredentials } from '../authSlice'
import { api } from '@/services/api'
import { Mail, Lock, User as UserIcon, Loader2 } from 'lucide-react'
import toast from 'react-hot-toast'

export default function RegisterPage() {
  const navigate = useNavigate()
  const dispatch = useAppDispatch()
  const [loading, setLoading] = useState(false)
  const { register, handleSubmit, formState: { errors } } = useForm()

  const onSubmit = async (data: any) => {
    setLoading(true)
    try {
      const response = await api.post('/api/v1/auth/register', data)
      const { user, tokens } = response.data
      dispatch(setCredentials({
        user,
        token: tokens.access_token,
        refreshToken: tokens.refresh_token,
      }))
      toast.success('Registration successful!')
      navigate('/')
    } catch (err: any) {
      toast.error(err.response?.data?.message || 'Failed to register account.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex items-center justify-center min-h-[75vh]">
      <div className="w-full max-w-md glass p-8 shadow-glow">
        <div className="text-center mb-8">
          <h2 className="text-3xl font-black tracking-tight">Create Account</h2>
          <p className="text-white/60 mt-2">Join ShopWave to start shopping today</p>
        </div>

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
          <div className="space-y-2">
            <label className="text-sm font-medium text-white/80">Username</label>
            <div className="relative">
              <span className="absolute inset-y-0 left-0 pl-3.5 flex items-center text-white/40"><UserIcon size={18} /></span>
              <input
                type="text"
                placeholder="johndoe"
                className="input-field pl-10"
                {...register('username', { required: 'Username is required', minLength: { value: 3, message: 'Min 3 chars' } })}
              />
            </div>
            {errors.username && <p className="text-xs text-red-400 mt-1">{errors.username.message as string}</p>}
          </div>

          <div className="space-y-2">
            <label className="text-sm font-medium text-white/80">Email Address</label>
            <div className="relative">
              <span className="absolute inset-y-0 left-0 pl-3.5 flex items-center text-white/40"><Mail size={18} /></span>
              <input
                type="email"
                placeholder="you@example.com"
                className="input-field pl-10"
                {...register('email', { required: 'Email is required' })}
              />
            </div>
            {errors.email && <p className="text-xs text-red-400 mt-1">{errors.email.message as string}</p>}
          </div>

          <div className="space-y-2">
            <label className="text-sm font-medium text-white/80">Password</label>
            <div className="relative">
              <span className="absolute inset-y-0 left-0 pl-3.5 flex items-center text-white/40"><Lock size={18} /></span>
              <input
                type="password"
                placeholder="••••••••"
                className="input-field pl-10"
                {...register('password', {
                  required: 'Password is required',
                  minLength: { value: 8, message: 'Password must be at least 8 characters' }
                })}
              />
            </div>
            {errors.password && <p className="text-xs text-red-400 mt-1">{errors.password.message as string}</p>}
          </div>

          <div className="space-y-2">
            <label className="text-sm font-medium text-white/80">Account Type</label>
            <select className="input-field bg-surface-900 border-white/10" {...register('role', { required: true })}>
              <option value="customer">Customer</option>
              <option value="vendor">Vendor</option>
            </select>
          </div>

          <button type="submit" disabled={loading} className="btn-primary w-full">
            {loading ? <Loader2 className="animate-spin" size={20} /> : 'Create Account'}
          </button>
        </form>

        <p className="text-center text-sm text-white/60 mt-6">
          Already have an account?{' '}
          <Link to="/login" className="text-brand-400 hover:text-brand-300 font-semibold">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  )
}
