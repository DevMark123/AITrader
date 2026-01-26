/**
 * 错误边界组件
 * 捕获子组件中的错误并显示友好的错误信息
 */

import React, { Component, ErrorInfo, ReactNode } from 'react';

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
  errorInfo: ErrorInfo | null;
}

export class ErrorBoundary extends Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = {
      hasError: false,
      error: null,
      errorInfo: null,
    };
  }

  static getDerivedStateFromError(error: Error): State {
    return {
      hasError: true,
      error,
      errorInfo: null,
    };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('ErrorBoundary caught an error:', error, errorInfo);

    this.setState({
      error,
      errorInfo,
    });

    // 可以在这里将错误发送到错误追踪服务
    // logErrorToService(error, errorInfo);
  }

  handleReset = () => {
    this.setState({
      hasError: false,
      error: null,
      errorInfo: null,
    });
  };

  render() {
    if (this.state.hasError) {
      // 如果提供了自定义fallback,使用它
      if (this.props.fallback) {
        return this.props.fallback;
      }

      // 默认错误界面
      return (
        <div className="min-h-screen flex items-center justify-center bg-binance">
          <div className="max-w-lg w-full mx-4">
            <div className="card">
              <div className="text-center">
                {/* 错误图标 */}
                <div className="text-6xl mb-4">⚠️</div>

                <h2 className="text-2xl font-bold text-red mb-4">
                  出错了
                </h2>

                <p className="text-gray-400 mb-6">
                  应用程序遇到了一个错误。请尝试刷新页面。
                </p>

                {/* 错误详情(仅开发环境) */}
                {process.env.NODE_ENV === 'development' && this.state.error && (
                  <details className="text-left mb-6">
                    <summary className="cursor-pointer text-sm text-binance-yellow mb-2">
                      错误详情(开发模式)
                    </summary>
                    <div className="bg-binance-bg p-4 rounded text-xs font-mono text-gray-400 overflow-auto max-h-64">
                      <div className="text-red mb-2">
                        {this.state.error.toString()}
                      </div>
                      {this.state.errorInfo && (
                        <pre className="whitespace-pre-wrap">
                          {this.state.errorInfo.componentStack}
                        </pre>
                      )}
                    </div>
                  </details>
                )}

                {/* 操作按钮 */}
                <div className="flex space-x-4">
                  <button
                    onClick={this.handleReset}
                    className="btn btn-primary flex-1"
                  >
                    重试
                  </button>
                  <button
                    onClick={() => window.location.reload()}
                    className="btn btn-secondary flex-1"
                  >
                    刷新页面
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
