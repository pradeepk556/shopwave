import { createSlice, PayloadAction } from '@reduxjs/toolkit'

export interface User {
  id: string
  email: string
  username: string
  role: {
    name: string
    description?: string
  }
}

interface AuthState {
  user: User | null
  token: string | null
  refreshToken: string | null
  isAuthenticated: boolean
}

const getStoredAuth = () => {
  try {
    const user = localStorage.getItem('sw_user')
    const token = localStorage.getItem('sw_token')
    const refreshToken = localStorage.getItem('sw_refresh_token')
    if (user && token && refreshToken) {
      return {
        user: JSON.parse(user),
        token,
        refreshToken,
        isAuthenticated: true,
      }
    }
  } catch (_) {}
  return {
    user: null,
    token: null,
    refreshToken: null,
    isAuthenticated: false,
  }
}

const initialState: AuthState = getStoredAuth()

const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    setCredentials: (
      state,
      action: PayloadAction<{ user: User; token: string; refreshToken: string }>
    ) => {
      const { user, token, refreshToken } = action.payload
      state.user = user
      state.token = token
      state.refreshToken = refreshToken
      state.isAuthenticated = true
      localStorage.setItem('sw_user', JSON.stringify(user))
      localStorage.setItem('sw_token', token)
      localStorage.setItem('sw_refresh_token', refreshToken)
    },
    logout: (state) => {
      state.user = null
      state.token = null
      state.refreshToken = null
      state.isAuthenticated = false
      localStorage.removeItem('sw_user')
      localStorage.removeItem('sw_token')
      localStorage.removeItem('sw_refresh_token')
    },
  },
})

export const { setCredentials, logout } = authSlice.actions
export const authReducer = authSlice.reducer
