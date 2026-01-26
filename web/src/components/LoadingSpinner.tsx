/**
 * 加载动画组件
 */

import React from 'react';

interface LoadingSpinnerProps {
  size?: 'small' | 'medium' | 'large';
  text?: string;
}

export default function LoadingSpinner({ size = 'medium', text }: LoadingSpinnerProps) {
  const sizeClasses = {
    small: 'w-6 h-6 border-2',
    medium: 'w-10 h-10 border-3',
    large: 'w-16 h-16 border-4',
  };

  return (
    <div className="flex flex-col items-center justify-center space-y-4">
      <div
        className={`${sizeClasses[size]} spinner`}
        style={{
          borderWidth: size === 'small' ? '2px' : size === 'medium' ? '3px' : '4px',
        }}
      ></div>
      {text && (
        <div className="text-sm text-gray-400">{text}</div>
      )}
    </div>
  );
}

/**
 * 骨架屏加载组件
 */
export function SkeletonLoader({
  count = 3,
  className = '',
}: {
  count?: number;
  className?: string;
}) {
  return (
    <div className={`space-y-3 ${className}`}>
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="skeleton rounded" style={{ height: '60px' }}></div>
      ))}
    </div>
  );
}
