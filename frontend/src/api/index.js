import axios from 'axios'
import { ElMessage } from 'element-plus'
import router from '../router'

const request = axios.create({
  baseURL: '/api',
  timeout: 30000
})

request.interceptors.request.use((config) => {
  const token = localStorage.getItem('hanxiu_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

request.interceptors.response.use(
  (response) => {
    const res = response.data
    if (res && typeof res === 'object' && res.code !== undefined && res.code !== 0) {
      ElMessage.error(res.message || '请求失败')
      return Promise.reject(new Error(res.message || '请求失败'))
    }
    return res
  },
  (error) => {
    if (error.response && error.response.status === 401) {
      localStorage.removeItem('hanxiu_token')
      localStorage.removeItem('hanxiu_user')
      ElMessage.error('登录已过期，请重新登录')
      router.push('/login')
    } else {
      const msg =
        (error.response && error.response.data && error.response.data.message) ||
        error.message ||
        '网络错误'
      ElMessage.error(msg)
    }
    return Promise.reject(error)
  }
)

export default request
