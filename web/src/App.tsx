/**
 * 根应用组�?
 * AI-TRADER
 */

import React, { useState, useEffect } from 'react';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { LanguageProvider, useLanguage } from './contexts/LanguageContext';
import { ErrorBoundary } from './components/ErrorBoundary';

// 页面组件占位符（后续创建�?
const CompetitionPage = React.lazy(() => import('./pages/CompetitionPage'));
const AITradersPage = React.lazy(() => import('./pages/AITradersPage'));
const TradingPanelPage = React.lazy(() => import('./pages/TradingPanelPage'));
const SettingsPage = React.lazy(() => import('./pages/SettingsPage'));
const LoginPage = React.lazy(() => import('./pages/LoginPage'));
const RegisterPage = React.lazy(() => import('./pages/RegisterPage'));

/**
 * 应用内容组件
 */
function AppContent() {
  const { t, language } = useLanguage();
  const { isAuthenticated, isLoading, logout } = useAuth();
  const [currentPage, setCurrentPage] = useState<string>('competition');
  const [currentHash, setCurrentHash] = useState<string>('');

  // 监听 hash 路由变化
  useEffect(() => {
    const handleHashChange = () => {
      const hash = window.location.hash.replace('#', '');
      setCurrentHash(hash);
    };

    // 初始�?hash
    handleHashChange();

    // 监听 hash 变化
    window.addEventListener('hashchange', handleHashChange);
    return () => window.removeEventListener('hashchange', handleHashChange);
  }, []);

  // 未登录时自动跳转到登录页
  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      // 如果当前不在登录或注册页面，跳转到登录页
      if (currentHash !== 'register' && currentHash !== 'login') {
        window.location.hash = 'login';
      }
    }
  }, [isLoading, isAuthenticated, currentHash]);

  // 导航菜单配置
  const navItems = [
    { id: 'competition', label: t('navCompetition'), path: '#competition' },
    { id: 'traders', label: t('navTraders'), path: '#traders' },
    { id: 'trading', label: t('navTrading'), path: '#trading' },
    { id: 'settings', label: t('navSettings'), path: '#settings' },
  ];

  // 渲染当前页面
  const renderPage = () => {
    // 加载�?
    if (isLoading) {
      return <div className="flex justify-center items-center h-64"><div className="spinner"></div></div>;
    }

    // 未认证：显示登录或注册页�?
    if (!isAuthenticated) {
      if (currentHash === 'register') {
        return <RegisterPage onRegisterSuccess={() => window.location.hash = 'login'} />;
      }
      return <LoginPage onLoginSuccess={() => window.location.hash = 'competition'} />;
    }

    // 已认证：显示主页�?
    switch (currentPage) {
      case 'competition':
        return <CompetitionPage />;
      case 'traders':
        return <AITradersPage />;
      case 'trading':
        return <TradingPanelPage />;
      case 'settings':
        return <SettingsPage />;
      default:
        return <CompetitionPage />;
    }
  };

  // 切换语言
  const toggleLanguage = () => {
    const newLang = language === 'zh' ? 'en' : 'zh';
    localStorage.setItem('language', newLang);
    window.location.reload();
  };

  return (
    <div className="min-h-screen bg-binance text-gray-100">
      {/* 顶部导航�?*/}
      {isAuthenticated && (
        <header className="glass-nav border-b border-binance-border">
          <div className="container mx-auto px-4 py-3">
            <div className="flex items-center justify-between">
              {/* Logo */}
              <div className="flex items-center space-x-8">
                <h1 className="text-xl font-bold text-gradient">
                  {t('shortTitle')}
                </h1>

                {/* 导航菜单 */}
                <nav className="hidden md:flex space-x-6">
                  {navItems.map((item) => (
                    <button
                      key={item.id}
                      onClick={() => setCurrentPage(item.id)}
                      className={`text-sm font-medium transition-colors duration-200 ${
                        currentPage === item.id
                          ? 'text-binance-yellow'
                          : 'text-gray-400 hover:text-gray-200'
                      }`}
                    >
                      {item.label}
                    </button>
                  ))}
                </nav>
              </div>

              {/* 右侧工具�?*/}
              <div className="flex items-center space-x-4">
                {/* 语言切换 */}
                <button
                  onClick={toggleLanguage}
                  className="px-3 py-1 text-sm font-medium rounded bg-binance-bg hover:bg-binance-border transition-colors"
                >
                  {language === 'zh' ? 'EN' : '中文'}
                </button>

                {/* 登出按钮 */}
                <button
                  onClick={logout}
                  className="text-sm text-gray-400 hover:text-gray-200 transition-colors"
                >
                  {t('navLogout')}
                </button>
              </div>
            </div>

            {/* 移动端导航菜�?*/}
            <nav className="md:hidden flex space-x-4 mt-3 pt-3 border-t border-binance-border">
              {navItems.map((item) => (
                <button
                  key={item.id}
                  onClick={() => setCurrentPage(item.id)}
                  className={`text-xs font-medium transition-colors duration-200 ${
                    currentPage === item.id
                      ? 'text-binance-yellow'
                      : 'text-gray-400 hover:text-gray-200'
                  }`}
                >
                  {item.label}
                </button>
              ))}
            </nav>
          </div>
        </header>
      )}

      {/* 主内容区�?*/}
      <main className="container mx-auto px-4 py-6">
        <React.Suspense fallback={<div className="flex justify-center items-center h-64">
          <div className="spinner"></div>
        </div>}>
          {renderPage()}
        </React.Suspense>
      </main>
    </div>
  );
}

/**
 * 根应用组�?
 * 包含所有Provider
 */
function App() {
  return (
    <ErrorBoundary>
      <LanguageProvider>
        <AuthProvider>
          <AppContent />
        </AuthProvider>
      </LanguageProvider>
    </ErrorBoundary>
  );
}

export default App;
