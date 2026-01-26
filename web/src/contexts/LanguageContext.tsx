/**
 * 语言上下文
 * 管理应用语言（中文/英文）
 */

import React, { createContext, useContext, useState, ReactNode } from 'react';
import type { Language } from '../types';
import { translations } from '../i18n/translations';

interface LanguageContextType {
  language: Language;
  setLanguage: (lang: Language) => void;
  t: (key: string, params?: Record<string, any>) => string;
}

const LanguageContext = createContext<LanguageContextType | undefined>(undefined);

/**
 * LanguageProvider组件
 * 提供语言切换上下文
 */
export function LanguageProvider({ children }: { children: ReactNode }) {
  // 从localStorage读取语言设置，默认中文
  const [language, setLanguageState] = useState<Language>(() => {
    const saved = localStorage.getItem('language') as Language;
    return saved || 'zh';
  });

  /**
   * 切换语言
   */
  const setLanguage = (lang: Language) => {
    setLanguageState(lang);
    localStorage.setItem('language', lang);
  };

  /**
   * 翻译函数
   */
  const t = (key: string, params?: Record<string, any>): string => {
    const translation = translations[language][key] || translations.en[key] || key;

    // 支持参数替换，例如：t('welcome', { name: 'John' })
    if (params) {
      return Object.keys(params).reduce(
        (result, paramKey) =>
          result.replace(`\${${paramKey}}`, String(params[paramKey])),
        translation
      );
    }

    return translation;
  };

  const value: LanguageContextType = {
    language,
    setLanguage,
    t,
  };

  return (
    <LanguageContext.Provider value={value}>
      {children}
    </LanguageContext.Provider>
  );
}

/**
 * useLanguage Hook
 * 在组件中使用语言上下文
 */
export function useLanguage() {
  const context = useContext(LanguageContext);
  if (context === undefined) {
    throw new Error('useLanguage must be used within a LanguageProvider');
  }
  return context;
}
