/**
 * 登录页面
 * 支持邮箱+密码登录，可选OTP验证码
 */

import React, { useState } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { useLanguage } from '../contexts/LanguageContext';

interface LoginPageProps {
  onLoginSuccess: () => void;
}

export default function LoginPage({ onLoginSuccess }: LoginPageProps) {
  const { t } = useLanguage();
  const { login } = useAuth();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [otpCode, setOtpCode] = useState('');
  const [showOTP, setShowOTP] = useState(false);
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setIsLoading(true);

    try {
      await login(email, password, showOTP ? otpCode : undefined);
      onLoginSuccess();
    } catch (err: any) {
      // 如果是OTP相关错误，显示OTP输入框
      if (err.message && err.message.includes('OTP')) {
        setShowOTP(true);
        setError('请输入OTP验证码');
      } else {
        setError(err.message || '登录失败');
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-primary">
      <div className="max-w-md w-full mx-4 animate-scale-in">
        {/* Logo和标题 */}
        <div className="text-center mb-8">
          <h1 className="text-3xl font-bold text-gradient mb-2">{t('appTitle')}</h1>
          <p className="text-binance-muted">{t('loginTitle')}</p>
        </div>

        {/* 登录表单 */}
        <div className="glass-card p-8">
          <form onSubmit={handleSubmit} className="space-y-5">
            {/* 邮箱输入 */}
            <div>
              <label className="block text-sm font-medium mb-2 text-binance-text">{t('email')}</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="glass-input w-full"
                placeholder="your@email.com"
                required
                autoFocus
              />
            </div>

            {/* 密码输入 */}
            <div>
              <label className="block text-sm font-medium mb-2 text-binance-text">{t('password')}</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="glass-input w-full"
                placeholder="••••••••"
                required
              />
            </div>

            {/* OTP输入(可选) */}
            {showOTP && (
              <div>
                <label className="block text-sm font-medium mb-2 text-binance-text">{t('otpCode')}</label>
                <input
                  type="text"
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value)}
                  className="glass-input w-full"
                  placeholder="123456"
                  maxLength={6}
                />
                <p className="text-xs text-binance-muted mt-2">
                  请输入您的身份验证器应用中的6位验证码
                </p>
              </div>
            )}

            {/* 错误提示 */}
            {error && (
              <div className="text-red text-sm p-3 rounded-lg bg-red/10 border border-red/30">
                {error}
              </div>
            )}

            {/* 登录按钮 */}
            <button
              type="submit"
              disabled={isLoading}
              className="btn-glass-primary w-full disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isLoading ? t('loading') : t('login')}
            </button>
          </form>

          {/* 注册链接 */}
          <div className="mt-6 text-center text-sm text-binance-muted">
            还没有账号?{' '}
            <button
              onClick={() => window.location.hash = '#register'}
              className="text-binance-yellow hover:underline font-medium transition-colors"
            >
              {t('register')}
            </button>
          </div>
        </div>

        {/* 管理员模式提示 */}
        <div className="mt-6 text-center text-xs text-binance-muted opacity-70">
          如在管理员模式下，将自动登录
        </div>
      </div>
    </div>
  );
}
