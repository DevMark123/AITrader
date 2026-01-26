/**
 * 注册页面
 * 新用户注册账号
 */

import React, { useState } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { useLanguage } from '../contexts/LanguageContext';

interface RegisterPageProps {
  onRegisterSuccess: () => void;
}

export default function RegisterPage({ onRegisterSuccess }: RegisterPageProps) {
  const { t } = useLanguage();
  const { register } = useAuth();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [showOTP, setShowOTP] = useState(false);
  const [otpSecret, setOtpSecret] = useState('');
  const [qrCodeUrl, setQrCodeUrl] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');

    // 验证密码
    if (password !== confirmPassword) {
      setError('两次输入的密码不一致');
      return;
    }

    if (password.length < 6) {
      setError('密码长度至少为6位');
      return;
    }

    setIsLoading(true);

    try {
      const result = await register(email, password, confirmPassword);

      // 注册成功，显示OTP二维码
      setShowOTP(true);
      setOtpSecret(result.otp_secret || '');
      setQrCodeUrl(result.provisioning_uri || '');

    } catch (err: any) {
      setError(err.message || '注册失败');
    } finally {
      setIsLoading(false);
    }
  };

  // 如果显示了OTP设置界面
  if (showOTP) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gradient-primary">
        <div className="max-w-md w-full mx-4 animate-scale-in">
          <div className="text-center mb-8">
            <h1 className="text-3xl font-bold text-gradient mb-2">{t('appTitle')}</h1>
            <p className="text-binance-muted">设置两步验证</p>
          </div>

          <div className="glass-card p-8">
            <div className="space-y-5">
              <div className="text-center text-sm text-binance-text">
                注册成功!请使用身份验证器应用扫描下方二维码,以启用两步验证。
              </div>

              {/* 二维码显示 */}
              {qrCodeUrl && (
                <div className="flex justify-center">
                  <div className="glass-card p-4 bg-binance-bg/50">
                    <img
                      src={`https://api.qrserver.com/v1/create-qr-code/?size=200x200&data=${encodeURIComponent(qrCodeUrl)}`}
                      alt="OTP QR Code"
                      className="rounded"
                    />
                  </div>
                </div>
              )}

              {/* 密钥显示 */}
              {otpSecret && (
                <div className="glass-input p-4">
                  <div className="text-xs text-binance-muted mb-2">如果无法扫描二维码,请输入此密钥:</div>
                  <div className="font-mono text-sm text-binance-yellow break-all">
                    {otpSecret}
                  </div>
                </div>
              )}

              <div className="text-center text-xs text-binance-muted opacity-80">
                推荐应用: Google Authenticator, Authy, Microsoft Authenticator
              </div>

              <button
                onClick={() => {
                  window.location.hash = '#login';
                }}
                className="btn-glass-primary w-full"
              >
                完成设置,前往登录
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-primary">
      <div className="max-w-md w-full mx-4 animate-scale-in">
        {/* Logo和标题 */}
        <div className="text-center mb-8">
          <h1 className="text-3xl font-bold text-gradient mb-2">{t('appTitle')}</h1>
          <p className="text-binance-muted">{t('registerTitle')}</p>
        </div>

        {/* 注册表单 */}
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
                placeholder="至少6位"
                required
                minLength={6}
              />
            </div>

            {/* 确认密码 */}
            <div>
              <label className="block text-sm font-medium mb-2 text-binance-text">{t('confirmPassword')}</label>
              <input
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="glass-input w-full"
                placeholder="再次输入密码"
                required
                minLength={6}
              />
            </div>

            {/* 错误提示 */}
            {error && (
              <div className="text-red text-sm p-3 rounded-lg bg-red/10 border border-red/30">
                {error}
              </div>
            )}

            {/* 注册按钮 */}
            <button
              type="submit"
              disabled={isLoading}
              className="btn-glass-primary w-full disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isLoading ? t('loading') : t('register')}
            </button>
          </form>

          {/* 登录链接 */}
          <div className="mt-6 text-center text-sm text-binance-muted">
            已有账号?{' '}
            <button
              onClick={() => window.location.hash = '#login'}
              className="text-binance-yellow hover:underline font-medium transition-colors"
            >
              {t('login')}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
