/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class', // 我们默认使用深色主题，所以会手动添加dark类
  theme: {
    extend: {
      colors: {
        // Binance风格颜色
        binance: {
          bg: '#0B0E11',        // 背景色（深黑）
          bgSecondary: '#1E2329', // 卡片背景
          border: '#2B3139',     // 边框色
          yellow: '#F0B90B',     // 主色调（金色）
          green: '#0ECB81',      // 上涨/盈利
          red: '#F6465D',        // 下跌/亏损
          text: '#EAECEF',       // 主文本
          muted: '#848E9C',      // 次要文本
          hover: '#2B3139',      // 悬停背景
        },
        // Glassmorphism 颜色系统
        glass: {
          bg: 'rgba(30, 35, 41, 0.6)',
          'bg-hover': 'rgba(30, 35, 41, 0.75)',
          'bg-input': 'rgba(11, 14, 17, 0.8)',
          border: 'rgba(255, 255, 255, 0.08)',
          'border-strong': 'rgba(255, 255, 255, 0.12)',
          'border-gold': 'rgba(240, 185, 11, 0.3)',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['IBM Plex Mono', 'Consolas', 'Monaco', 'Courier New', 'monospace'],
      },
      fontSize: {
        'xs': ['0.75rem', { lineHeight: '1rem' }],
        'sm': ['0.875rem', { lineHeight: '1.25rem' }],
        'base': ['1rem', { lineHeight: '1.5rem' }],
        'lg': ['1.125rem', { LineHeight: '1.75rem' }],
        'xl': ['1.25rem', { lineHeight: '1.75rem' }],
        '2xl': ['1.5rem', { lineHeight: '2rem' }],
        '3xl': ['1.875rem', { lineHeight: '2.25rem' }],
        '4xl': ['2.25rem', { lineHeight: '2.5rem' }],
      },
      backdropBlur: {
        'glass': '12px',
        'glass-strong': '16px',
      },
      animation: {
        'fade-in': 'fadeIn 0.3s ease-out',
        'slide-in': 'slideIn 0.3s ease-out',
        'scale-in': 'scaleIn 0.2s ease-out',
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'glass-shimmer': 'glassShimmer 3s ease-in-out infinite',
        'float': 'float 6s ease-in-out infinite',
      },
      keyframes: {
        fadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        slideIn: {
          '0%': { transform: 'translateY(-10px)', opacity: '0' },
          '100%': { transform: 'translateY(0)', opacity: '1' },
        },
        scaleIn: {
          '0%': { transform: 'scale(0.95)', opacity: '0' },
          '100%': { transform: 'scale(1)', opacity: '1' },
        },
        glassShimmer: {
          '0%, 100%': { borderColor: 'rgba(255, 255, 255, 0.08)' },
          '50%': { borderColor: 'rgba(240, 185, 11, 0.2)' },
        },
        float: {
          '0%, 100%': { transform: 'translateY(0px)' },
          '50%': { transform: 'translateY(-10px)' },
        },
      },
    },
  },
  plugins: [],
}
