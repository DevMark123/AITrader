/**
 * 系统配置Hook
 * 获取和管理系统配置信息
 */

import useSWR from 'swr';
import { adminAPI } from '../lib/api';
import type { SystemConfig } from '../types';

export function useSystemConfig() {
  const { data: config, error, mutate } = useSWR<SystemConfig>(
    'system-config',
    adminAPI.getConfig,
    {
      revalidateOnFocus: false,
      dedupingInterval: 60000, // 1分钟内不重复请求
      shouldRetryOnError: false,
    }
  );

  return {
    config,
    isLoading: !error && !config,
    error,
    mutate,
  };
}
