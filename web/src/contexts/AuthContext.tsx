/**
 * 认证上下文
 * 管理用户认证状态和Token
 */

import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import type { User } from '../types';
import { api } from '../lib/api';
import { decodeToken, getTokenTimeUntilExpiry, isTokenExpired } from '../utils/token';

interface AuthContextType {
  user: User | null;
  token: string | null;
  isLoading: boolean;
  isAdmin: boolean;
  isAuthenticated: boolean;
  login: (email: string, password: string, otpCode?: string) => Promise<void>;
  logout: () => void;
  register: (email: string, password: string, confirmPassword: string) => Promise<void>;
  verifyOTP: (userId: string, otpCode: string) => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

/**
 * 开发环境：自动启用管理员模式
 * 生产环境请设置为 false
 */
const ADMIN_MODE_ENABLED = false;

/**
 * AuthProvider组件
 * 提供认证上下文
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isAdmin, setIsAdmin] = useState(false);
  const [isLoading, setIsLoading] = useState(true);

  // 初始化：检查localStorage和自动登录
  useEffect(() => {
    const initAuth = async () => {
      const savedToken = localStorage.getItem('auth_token');
      const savedUser = localStorage.getItem('auth_user');

      if (savedToken && savedUser) {
        // 管理员模式不需要检查刷新
        if (savedToken === 'admin-mode') {
          const userData = JSON.parse(savedUser);
          setToken(savedToken);
          setUser(userData);
          setIsAdmin(true);
        } else {
          // 检查 token 是否已过期
          if (isTokenExpired(savedToken)) {
            console.warn('Token已过期，清除登录状态');
            localStorage.removeItem('auth_token');
            localStorage.removeItem('auth_user');
            localStorage.removeItem('refresh_token');
            setIsLoading(false);
            return;
          }

          // 检查是否需要刷新（剩余时间少于1天）
          const ONE_DAY = 24 * 60 * 60 * 1000;
          const timeUntilExpiry = getTokenTimeUntilExpiry(savedToken);

          if (timeUntilExpiry !== null && timeUntilExpiry < ONE_DAY) {
            console.info('Token即将过期，尝试自动刷新...');
            const refreshToken = localStorage.getItem('refresh_token');

            if (refreshToken) {
              try {
                const response = await api.refreshToken(refreshToken);
                if (response.success && response.data?.access_token) {
                  const newToken = response.data.access_token;
                  localStorage.setItem('auth_token', newToken);
                  setToken(newToken);
                  console.info('Token自动刷新成功');
                } else {
                  throw new Error('刷新响应无效');
                }
              } catch (error) {
                console.warn('Token刷新失败:', error);
                // 刷新失败，清除登录状态
                localStorage.removeItem('auth_token');
                localStorage.removeItem('auth_user');
                localStorage.removeItem('refresh_token');
                setIsLoading(false);
                return;
              }
            } else {
              console.warn('无 refresh_token，跳过自动刷新');
            }
          }

          // 恢复登录状态
          const userData = JSON.parse(savedUser);
          setToken(savedToken);
          setUser(userData);
        }
      } else if (ADMIN_MODE_ENABLED) {
        // 管理员模式：自动登录
        const adminUser: User = {
          id: 'admin',
          email: 'admin@ai-trader.com',
        };
        setUser(adminUser);
        setToken('admin-mode');
        setIsAdmin(true);

        localStorage.setItem('auth_token', 'admin-mode');
        localStorage.setItem('auth_user', JSON.stringify(adminUser));

      }

      setIsLoading(false);
    };

    initAuth();
  }, []);

  /**
   * 用户登录
   */
  const login = async (email: string, password: string, otpCode?: string) => {
    try {
      const response = await api.login(email, password, otpCode);

      if (!response.success) {
        throw new Error(response.message || '登录失败');
      }

      const { user: userData, tokens } = response.data!;

      // 保存token和用户信息
      setUser(userData);
      setToken(tokens.access_token);
      setIsAdmin(false);

      localStorage.setItem('auth_token', tokens.access_token);
      localStorage.setItem('auth_user', JSON.stringify(userData));
      localStorage.setItem('refresh_token', tokens.refresh_token);

      // 调试信息：显示登录的账号信息
    } catch (error) {
      throw error;
    }
  };

  /**
   * 用户注册
   */
  const register = async (email: string, password: string, confirmPassword: string) => {
    try {
      const response = await api.register(email, password, confirmPassword);

      if (!response.success) {
        throw new Error(response.message || '注册失败');
      }

      // 注册成功，返回userId和OTP密钥
      return response.data!;
    } catch (error) {
      throw error;
    }
  };

  /**
   * 验证OTP并完成注册/登录
   */
  const verifyOTP = async (userId: string, otpCode: string) => {
    try {
      const response = await api.verifyOTP(userId, otpCode);

      if (!response.success) {
        throw new Error(response.message || 'OTP验证失败');
      }

      // OTP验证成功，自动登录
      // 注意：这里需要后端返回token，或者需要再调用一次login
      // 根据实际API调整
      const userData: User = {
        id: userId,
        email: '', // 从响应获取
      };

      setUser(userData);
      setIsAdmin(false);
    } catch (error) {
      throw error;
    }
  };

  /**
   * 用户登出
   */
  const logout = () => {
    const currentUserEmail = user?.email || '未知用户';

    setUser(null);
    setToken(null);
    setIsAdmin(false);

    // 清除localStorage
    localStorage.removeItem('auth_token');
    localStorage.removeItem('auth_user');
    localStorage.removeItem('refresh_token');

    // 调试信息
  };

  const value: AuthContextType = {
    user,
    token,
    isLoading,
    isAdmin,
    isAuthenticated: !!user,
    login,
    logout,
    register,
    verifyOTP,
  };

  // 将当前登录状态暴露到全局，方便调试
  if (typeof window !== 'undefined') {
    (window as any).__AUTH_DEBUG__ = {
      getCurrentUser: () => user,
      getUserId: () => user?.id,
      getUserEmail: () => user?.email,
      getToken: () => token,
      isAuthenticated: () => !!user,
      printAuthInfo: () => {
      }
    };
  }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

/**
 * useAuth Hook
 * 在组件中使用认证上下文
 */
export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
