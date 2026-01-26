/**
 * 设置页面
 * 管理AI模型、交易所和交易员配置
 */

import React, { useState, useEffect } from 'react';
import { useLanguage } from '../contexts/LanguageContext';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../lib/api';

// ============================================================================
// 类型定义
// ============================================================================

interface AIModel {
  id: string;
  name: string;
  provider: string;
  enabled: boolean;
  api_key?: string;
  created_at: string;
  updated_at: string;
}

interface Exchange {
  id: string;
  name: string;
  type: string;
  enabled: boolean;
  testnet: boolean;
  // Hyperliquid 特定字段
  secret_key?: string;          // 私钥仅创建/编辑时使用）
  hyperliquid_wallet_addr?: string;  // 钱包地址（脱敏显示）
  has_secret_key?: boolean;     // 是否已配置私钥
  // Binance 字段
  api_key?: string;             // API Key（脱敏显示）
  api_secret?: string;          // API Secret（仅创建/编辑时使用）
  has_api_secret?: boolean;     // 是否已配置API Secret
  // 时间�?
  created_at: string;
  updated_at: string;
}

interface Trader {
  id: string;
  name: string;
  ai_model_id: string;
  exchange_id: string;
  initial_balance: number;
  scan_interval_minutes: number;
  custom_prompt?: string;
  override_base_prompt: boolean;
  created_at: string;
  updated_at: string;
}

// ============================================================================
// 主页面组�?
// ============================================================================

export default function SettingsPage() {
  const { t } = useLanguage();
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState<'ai' | 'exchange' | 'trader'>('ai');

  return (
    <div className="space-y-6">
      {/* 页面标题和用户信�?*/}
      <div className="flex items-center justify-between">
        <h2 className="text-2xl font-bold">{t('navSettings')}</h2>
        {user && (
          <div className="text-sm text-binance-muted">
            <span className="mr-4">📧 {user.email}</span>
            <span>🆔 {user.id.substring(0, 8)}...</span>
          </div>
        )}
      </div>

      {/* Tab切换 */}
      <div className="glass-card">
        <div className="flex space-x-4 border-b border-binance-border">
          <button
            onClick={() => setActiveTab('ai')}
            className={`px-4 py-3 font-medium transition-colors ${
              activeTab === 'ai'
                ? 'text-binance-yellow border-b-2 border-binance-yellow'
                : 'text-binance-muted hover:text-gray-200'
            }`}
          >
            {t('aiModels')}
          </button>
          <button
            onClick={() => setActiveTab('exchange')}
            className={`px-4 py-3 font-medium transition-colors ${
              activeTab === 'exchange'
                ? 'text-binance-yellow border-b-2 border-binance-yellow'
                : 'text-binance-muted hover:text-gray-200'
            }`}
          >
            {t('exchanges')}
          </button>
          <button
            onClick={() => setActiveTab('trader')}
            className={`px-4 py-3 font-medium transition-colors ${
              activeTab === 'trader'
                ? 'text-binance-yellow border-b-2 border-binance-yellow'
                : 'text-binance-muted hover:text-gray-200'
            }`}
          >
            {t('traders')}
          </button>
        </div>

        <div className="p-6">
          {activeTab === 'ai' && <AIModelsSection />}
          {activeTab === 'exchange' && <ExchangesSection />}
          {activeTab === 'trader' && <TradersSection />}
        </div>
      </div>
    </div>
  );
}

// ============================================================================
// AI模型配置区域
// ============================================================================

function AIModelsSection() {
  const { t } = useLanguage();
  const { token, user } = useAuth();
  const [models, setModels] = useState<AIModel[]>([]);
  const [editingModel, setEditingModel] = useState<AIModel | null>(null);
  const [loading, setLoading] = useState(true);

  // 调试：显示当前用户信�?
  useEffect(() => {
    console.log('AIModelsSection - Current User:', user?.id, user?.email);
    console.log('AIModelsSection - Token:', token ? token.substring(0, 20) + '...' : 'null');
  }, [user, token]);

  // 加载AI模型列表
  useEffect(() => {
    loadModels();
  }, [token, user]);

  const loadModels = async () => {
    if (!token || !user) {
      console.log('AIModelsSection - No token or user, skipping load');
      setLoading(false);
      return;
    }

    try {
      setLoading(true);
      console.log('AIModelsSection - Loading models for user:', user.id);

      const response = await fetch('http://localhost:8000/api/settings/ai-models', {
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        }
      });

      console.log('AIModelsSection - Response status:', response.status);
      const result = await response.json();
      console.log('AIModelsSection - Response data:', result);

      if (result.success && result.data?.models) {
        console.log('AIModelsSection - Loaded models:', result.data.models.length);
        setModels(result.data.models);
      } else {
        console.warn('AIModelsSection - No models in response');
        setModels([]);
      }
    } catch (error) {
      console.error('AIModelsSection - Failed to load AI models:', error);
      setModels([]);
    } finally {
      setLoading(false);
    }
  };

  const handleSave = async (data: Partial<AIModel>) => {
    console.log('handleSave called with:', data);
    if (editingModel && editingModel.id) {
      // 更新模式（已保留但可能不使用�?
      setModels(models.map(m => m.id === editingModel.id ? { ...m, ...data } : m));
      setEditingModel(null);
    } else {
      // 新增模式 - 调用API创建
      try {
        const newId = data.name?.toLowerCase().replace(/\s+/g, '_') || 'model_' + Date.now();
        const payload = {
          id: newId,
          name: data.name,
          provider: data.provider,
          enabled: data.enabled ?? true,
          api_key: data.api_key || undefined
        };
        console.log('Creating AI model with payload:', payload);

        const response = await fetch('http://localhost:8000/api/settings/ai-models', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${token}`
          },
          body: JSON.stringify(payload)
        });
        const result = await response.json();
        console.log('API response:', result);

        if (result.success) {
          await loadModels(); // 重新加载列表
          setEditingModel(null); // 关闭表单
          alert('创建成功'); // 显示成功消息
        } else {
          alert('创建失败 ' + (result.message || '未知错误'));
        }
      } catch (error) {
        console.error('Failed to create AI model:', error);
        alert('创建失败请检查网络连接');
      }
    }
  };

  const handleDelete = async (id: string) => {
    if (confirm(t('confirmDelete'))) {
      try {
        const response = await fetch(`http://localhost:8000/api/settings/ai-models/${id}`, {
          method: 'DELETE',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${token}`
          }
        });
        const result = await response.json();
        if (result.success) {
          await loadModels(); // 重新加载列表
        } else {
          alert('删除失败 ' + result.message);
        }
      } catch (error) {
        console.error('Failed to delete AI model:', error);
        alert('删除失败请检查网络连接');
      }
    }
  };

  if (loading) {
    return <div className="text-center text-binance-muted">加载�?..</div>;
  }

  if (!token) {
    return (
      <div className="glass-card text-center">
        <p className="text-binance-muted mb-4">请先登录以管理设置</p>
        <button className="btn-glass-primary">前往登录</button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-lg font-semibold">{t('aiModels')}</h3>
        <button
          onClick={() => setEditingModel({} as AIModel)}
          className="btn btn-primary btn-sm"
        >
          {t('addAIModel')}
        </button>
      </div>

      {editingModel && (
        <AIModelForm
          model={editingModel}
          onSave={handleSave}
          onCancel={() => setEditingModel(null)}
        />
      )}

      {/* AI模型列表 */}
      <div className="space-y-3">
        {models.map((model) => (
          <div key={model.id} className="glass-card">
            <div className="flex items-center justify-between p-4">
              <div>
                <div className="font-medium">{model.name}</div>
                <div className="text-sm text-binance-muted">
                  {model.provider} | ?{model.id}
                  {model.api_key && (
                    <span className="ml-2 text-xs text-binance-yellow">
                      Key: {model.api_key}
                    </span>
                  )}
                  {!model.api_key && (
                    <span className="ml-2 text-xs text-gray-500">
                      No API Key
                    </span>
                  )}
                </div>
              </div>
              <div className="flex items-center space-x-3">
                <span className={`text-sm ${model.enabled ? 'text-green' : 'text-gray-500'}`}>
                  {model.enabled ? 'Enabled' : 'Disabled'}
                </span>
                <button
                  onClick={() => handleDelete(model.id)}
                  className="text-sm text-red hover:underline"
                >
                  {t('delete')}
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

// ============================================================================
// AI模型表单
// ============================================================================

function AIModelForm({
  model,
  onSave,
  onCancel
}: {
  model: Partial<AIModel>;
  onSave: (data: Partial<AIModel>) => void;
  onCancel: () => void;
}) {
  const { t } = useLanguage();
  const [formData, setFormData] = useState({
    name: model.name || '',
    provider: model.provider || 'deepseek',
    enabled: model.enabled ?? true,
    api_key: model.api_key || '',
  });

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    onSave(formData);
  };

  return (
    <div className="glass-card p-6">
      <h4 className="text-lg font-semibold mb-4">
        {t('addAIModel')}
      </h4>
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-sm font-medium mb-2">{t('modelName')} *</label>
          <input
            type="text"
            value={formData.name}
            onChange={(e) => setFormData({ ...formData, name: e.target.value })}
            className="glass-input w-full"
            placeholder="DeepSeek"
            required
          />
        </div>

        <div>
          <label className="block text-sm font-medium mb-2">{t('provider')} *</label>
          <select
            value={formData.provider}
            onChange={(e) => setFormData({ ...formData, provider: e.target.value })}
            className="glass-input w-full"
          >
            <option value="deepseek">DeepSeek</option>
            <option value="qwen">Qwen</option>
            <option value="openai">OpenAI</option>
            <option value="anthropic">Anthropic</option>
            <option value="custom">Custom</option>
          </select>
        </div>

        <div>
          <label className="block text-sm font-medium mb-2">API Key</label>
          <input
            type="password"
            value={formData.api_key}
            onChange={(e) => setFormData({ ...formData, api_key: e.target.value })}
            className="glass-input w-full"
            placeholder="sk-xxxxxxxxxxxxxxxxxxxxxxxx"
          />
          <p className="text-xs text-gray-500 mt-1">
            API密钥用于调用AI服务，请妥善保管
          </p>
        </div>

        <div className="flex items-center">
          <input
            type="checkbox"
            id="enabled"
            checked={formData.enabled}
            onChange={(e) => setFormData({ ...formData, enabled: e.target.checked })}
            className="mr-2"
          />
          <label htmlFor="enabled" className="text-sm">{t('enableModel')}</label>
        </div>

        <div className="flex space-x-3 pt-4">
          <button type="submit" className="btn-glass-primary">
            {t('save')}
          </button>
          <button type="button" onClick={onCancel} className="btn-glass-secondary">
            {t('cancel')}
          </button>
        </div>
      </form>
    </div>
  );
}

// ============================================================================
// 交易所配置区域
// ============================================================================

function ExchangesSection() {
  const { t } = useLanguage();
  const { token } = useAuth();
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [editingExchange, setEditingExchange] = useState<Exchange | null>(null);
  const [loading, setLoading] = useState(false);

  // 加载交易所列表
  const loadExchanges = async () => {
    if (!token) return;

    try {
      setLoading(true);
      const response = await fetch('http://localhost:8000/api/settings/exchanges', {
        method: 'GET',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        }
      });

      const result = await response.json();
      if (result.success && result.data?.exchanges) {
        setExchanges(result.data.exchanges);
      }
    } catch (error) {
      console.error('Failed to load exchanges:', error);
    } finally {
      setLoading(false);
    }
  };

  // 组件加载时获取交易所列表
  useEffect(() => {
    loadExchanges();
  }, [token]);

  const handleSave = async (data: Partial<Exchange>) => {
    if (!token) {
      alert('请先登录');
      return;
    }

    try {
      setLoading(true);

      const headers = {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json'
      };

      if (editingExchange && editingExchange.id) {
        // 更新现有交易所
        const response = await fetch(`http://localhost:8000/api/settings/exchanges/${editingExchange.id}`, {
          method: 'PUT',
          headers,
          body: JSON.stringify(data)
        });

        if (!response.ok) {
          const error = await response.json();
          throw new Error(error.detail || '更新失败');
        }

        alert('更新成功');
      } else {
        // 创建新交易所
        const newId = data.name?.toLowerCase().replace(/\s+/g, '_') || `exchange_${Date.now()}`;

        const createData: any = {
          id: newId,
          name: data.name,
          type: data.type,
          enabled: data.enabled ?? true,
          testnet: data.testnet ?? true
        };

        // 根据交易所类型添加特定字段
        if (data.type === 'hyperliquid') {
          createData.secret_key = data.secret_key;
          createData.hyperliquid_wallet_addr = data.hyperliquid_wallet_addr;
        } else if (data.type === 'binance') {
          createData.api_key = data.api_key;
          createData.secret_key = data.api_secret;
        }

        const response = await fetch('http://localhost:8000/api/settings/exchanges', {
          method: 'POST',
          headers,
          body: JSON.stringify(createData)
        });

        if (!response.ok) {
          const error = await response.json();
          throw new Error(error.detail || '创建失败');
        }

        alert('添加成功');
      }

      // 刷新列表
      await loadExchanges();
      setEditingExchange(null);
    } catch (error: any) {
      console.error('Failed to save exchange:', error);
      alert(`保存失败 ${error.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!token) {
      alert('请先登录');
      return;
    }

    if (!confirm(t('confirmDelete'))) {
      return;
    }

    try {
      setLoading(true);
      const response = await fetch(`http://localhost:8000/api/settings/exchanges/${id}`, {
        method: 'DELETE',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        }
      });

      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail || '删除失败');
      }

      alert('删除成功');
      await loadExchanges();
    } catch (error: any) {
      console.error('Failed to delete exchange:', error);
      alert(`删除失败 ${error.message}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-lg font-semibold">{t('exchanges')}</h3>
        <button
          onClick={() => setEditingExchange({} as Exchange)}
          className="btn btn-primary btn-sm"
          disabled={loading}
        >
          {loading ? '加载�?..' : t('addExchange')}
        </button>
      </div>

      {editingExchange && (
        <ExchangeForm
          exchange={editingExchange}
          onSave={handleSave}
          onCancel={() => setEditingExchange(null)}
        />
      )}

      {/* 交易所列表 */}
      <div className="space-y-3">
        {loading && exchanges.length === 0 ? (
          <div className="text-center text-binance-muted py-8">加载�?..</div>
        ) : exchanges.length === 0 ? (
          <div className="text-center text-binance-muted py-8">暂无交易所配置</div>
        ) : (
          exchanges.map((exchange) => (
            <div key={exchange.id} className="glass-card">
              <div className="flex items-center justify-between p-4">
                <div className="flex-1">
                  <div className="font-medium">{exchange.name}</div>
                  <div className="text-sm text-binance-muted">
                    {exchange.type} | {exchange.id}
                    {exchange.testnet ? ' | 测试网' : ' | 主网'}
                  </div>
                  {/* 显示特定字段 */}
                  {exchange.type === 'hyperliquid' && exchange.hyperliquid_wallet_addr && (
                    <div className="text-xs text-gray-500 mt-1">
                      钱包: {exchange.hyperliquid_wallet_addr}
                      {exchange.has_secret_key && ' | 已配置私钥'}
                    </div>
                  )}
                  {exchange.type === 'binance' && exchange.api_key && (
                    <div className="text-xs text-gray-500 mt-1">
                      API Key: {exchange.api_key}
                      {exchange.has_api_secret && ' | 已配置Secret'}
                    </div>
                  )}
                </div>
                <div className="flex items-center space-x-3">
                  <span className={`text-sm ${exchange.enabled ? 'text-green' : 'text-gray-500'}`}>
                    {exchange.enabled ? '已启用' : '已禁用'}
                  </span>
                  <button
                    onClick={() => handleDelete(exchange.id)}
                    className="text-sm text-red hover:underline"
                    disabled={loading}
                  >
                    {t('delete')}
                  </button>
                </div>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

// ============================================================================
// 交易所表单
// ============================================================================

function ExchangeForm({
  exchange,
  onSave,
  onCancel
}: {
  exchange: Partial<Exchange>;
  onSave: (data: Partial<Exchange>) => void;
  onCancel: () => void;
}) {
  const { t } = useLanguage();
  const [formData, setFormData] = useState({
    name: exchange.name || '',
    type: exchange.type || 'binance',
    enabled: exchange.enabled ?? true,
    testnet: exchange.testnet ?? true,
    // Hyperliquid 字段
    secret_key: exchange.secret_key || '',
    hyperliquid_wallet_addr: exchange.hyperliquid_wallet_addr || '',
    // Binance 字段
    api_key: exchange.api_key || '',
    api_secret: exchange.api_secret || '',
  });

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    onSave(formData);
  };

  const isHyperliquid = formData.type === 'hyperliquid';
  const isBinance = formData.type === 'binance';

  return (
    <div className="glass-card p-6">
      <h4 className="text-lg font-semibold mb-4">
        {t('addExchange')}
      </h4>
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-sm font-medium mb-2">{t('exchangeName')} *</label>
          <input
            type="text"
            value={formData.name}
            onChange={(e) => setFormData({ ...formData, name: e.target.value })}
            className="glass-input w-full"
            placeholder="Binance期货"
            required
          />
        </div>

        <div>
          <label className="block text-sm font-medium mb-2">{t('exchangeType')} *</label>
          <select
            value={formData.type}
            onChange={(e) => setFormData({ ...formData, type: e.target.value })}
            className="glass-input w-full"
          >
            <option value="binance">Binance期货</option>
            <option value="hyperliquid">Hyperliquid DEX</option>
            <option value="aster">Aster DEX</option>
          </select>
        </div>

        {/* Hyperliquid 特定字段 */}
        {isHyperliquid && (
          <>
            <div>
              <label className="block text-sm font-medium mb-2">
                私钥 (Private Key) *
              </label>
              <input
                type="password"
                value={formData.secret_key}
                onChange={(e) => setFormData({ ...formData, secret_key: e.target.value })}
                className="glass-input w-full"
                placeholder="0x1234567890abcdef..."
                required={isHyperliquid}
              />
              <p className="text-xs text-gray-500 mt-1">
                64位十六进制私钥用于签名交易
              </p>
            </div>

            <div>
              <label className="block text-sm font-medium mb-2">
                钱包地址 (Wallet Address)
              </label>
              <input
                type="text"
                value={formData.hyperliquid_wallet_addr}
                onChange={(e) => setFormData({ ...formData, hyperliquid_wallet_addr: e.target.value })}
                className="glass-input w-full"
                placeholder="0x1234...5678"
              />
              <p className="text-xs text-gray-500 mt-1">
                可选，用于验证私钥对应的钱包地址
              </p>
            </div>
          </>
        )}

        {/* Binance 特定字段 */}
        {isBinance && (
          <>
            <div>
              <label className="block text-sm font-medium mb-2">
                API Key *
              </label>
              <input
                type="text"
                value={formData.api_key}
                onChange={(e) => setFormData({ ...formData, api_key: e.target.value })}
                className="glass-input w-full"
                placeholder="你的API Key"
                required={isBinance}
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-2">
                API Secret *
              </label>
              <input
                type="password"
                value={formData.api_secret}
                onChange={(e) => setFormData({ ...formData, api_secret: e.target.value })}
                className="glass-input w-full"
                placeholder="你的API Secret"
                required={isBinance}
              />
            </div>
          </>
        )}

        {/* 测试网切�?- 改为按钮 */}
        <div>
          <label className="block text-sm font-medium mb-2">
            网络 {formData.testnet ? '(测试网)' : '(主网)'}
          </label>
          <div className="flex space-x-2">
            <button
              type="button"
              onClick={() => setFormData({ ...formData, testnet: true })}
              className={`flex-1 py-2 px-4 rounded-md text-sm font-medium transition-colors ${
                formData.testnet
                  ? 'bg-binance-yellow text-black'
                  : 'bg-binance-bg text-binance-muted hover:text-gray-200'
              }`}
            >
              测试网
            </button>
            <button
              type="button"
              onClick={() => setFormData({ ...formData, testnet: false })}
              className={`flex-1 py-2 px-4 rounded-md text-sm font-medium transition-colors ${
                !formData.testnet
                  ? 'bg-binance-yellow text-black'
                  : 'bg-binance-bg text-binance-muted hover:text-gray-200'
              }`}
            >
              主网
            </button>
          </div>
          <p className="text-xs text-gray-500 mt-1">
            {formData.testnet
              ? '测试网无需真实资金，适合测试'
              : '⚠️ 主网使用真实资金，请谨慎操作'}
          </p>
        </div>

        <div className="flex items-center">
          <input
            type="checkbox"
            id="enabled"
            checked={formData.enabled}
            onChange={(e) => setFormData({ ...formData, enabled: e.target.checked })}
            className="mr-2"
          />
          <label htmlFor="enabled" className="text-sm">{t('enableExchange')}</label>
        </div>

        <div className="flex space-x-3 pt-4">
          <button type="submit" className="btn-glass-primary">
            {t('save')}
          </button>
          <button type="button" onClick={onCancel} className="btn-glass-secondary">
            {t('cancel')}
          </button>
        </div>
      </form>
    </div>
  );
}

// ============================================================================
// 交易员配置区�?
// ============================================================================

function TradersSection() {
  const { t } = useLanguage();
  const { token } = useAuth();
  const [traders, setTraders] = useState<Trader[]>([]);
  const [editingTrader, setEditingTrader] = useState<Trader | null>(null);
  const [aiModels, setAiModels] = useState<AIModel[]>([]);
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [loading, setLoading] = useState(false);

  // 加载 AI 模型列表
  const loadAIModels = async () => {
    if (!token) return;

    try {
      const response = await fetch('http://localhost:8000/api/settings/ai-models', {
        method: 'GET',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        }
      });

      const result = await response.json();
      console.log('TradersSection - AI Models response:', result);
      if (result.success && result.data?.models) {
        console.log('TradersSection - Loaded AI models:', result.data.models.length);
        setAiModels(result.data.models);
      } else {
        console.warn('TradersSection - No AI models in response');
        setAiModels([]);
      }
    } catch (error) {
      console.error('Failed to load AI models:', error);
      setAiModels([]);
    }
  };

  // 加载交易所列表（重�?ExchangesSection 的逻辑�?
  const loadExchanges = async () => {
    if (!token) return;

    try {
      const response = await fetch('http://localhost:8000/api/settings/exchanges', {
        method: 'GET',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        }
      });

      const result = await response.json();
      console.log('TradersSection - Exchanges response:', result);
      if (result.success && result.data?.exchanges) {
        console.log('TradersSection - Loaded exchanges:', result.data.exchanges.length);
        setExchanges(result.data.exchanges);
      } else {
        console.warn('TradersSection - No exchanges in response');
        setExchanges([]);
      }
    } catch (error) {
      console.error('Failed to load exchanges:', error);
      setExchanges([]);
    }
  };

  // 加载交易员列�?
  const loadTraders = async () => {
    if (!token) return;

    try {
      setLoading(true);
      const response = await fetch('http://localhost:8000/api/settings/traders', {
        method: 'GET',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        }
      });

      const result = await response.json();
      if (result.success && result.data?.traders) {
        setTraders(result.data.traders);
      }
    } catch (error) {
      console.error('Failed to load traders:', error);
    } finally {
      setLoading(false);
    }
  };

  // 组件加载时获取所有数�?
  useEffect(() => {
    loadAIModels();
    loadExchanges();
    loadTraders();
  }, [token]);

  const handleSave = async (data: Partial<Trader>) => {
    if (!token) {
      alert('请先登录');
      return;
    }

    try {
      setLoading(true);

      const headers = {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json'
      };

      if (editingTrader && editingTrader.id) {
        // 更新现有交易�?
        const response = await fetch(`http://localhost:8000/api/settings/traders/${editingTrader.id}`, {
          method: 'PUT',
          headers,
          body: JSON.stringify(data)
        });

        if (!response.ok) {
          const error = await response.json();
          throw new Error(error.detail || '更新失败');
        }

        alert('更新成功');
      } else {
        // 创建新交易员
        const newId = data.name?.toLowerCase().replace(/\s+/g, '_') || `trader_${Date.now()}`;

        const createData = {
          id: newId,
          name: data.name,
          ai_model_id: data.ai_model_id,
          exchange_id: data.exchange_id,
          initial_balance: data.initial_balance,
          scan_interval_minutes: data.scan_interval_minutes,
          custom_prompt: data.custom_prompt,
          override_base_prompt: data.override_base_prompt
        };

        const response = await fetch('http://localhost:8000/api/settings/traders', {
          method: 'POST',
          headers,
          body: JSON.stringify(createData)
        });

        if (!response.ok) {
          const error = await response.json();
          throw new Error(error.detail || '创建失败');
        }

        alert('添加成功');
      }

      // 刷新列表
      await loadTraders();
      setEditingTrader(null);
    } catch (error: any) {
      console.error('Failed to save trader:', error);
      alert(`保存失败 ${error.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!token) {
      alert('请先登录');
      return;
    }

    if (!confirm(t('confirmDelete'))) {
      return;
    }

    try {
      setLoading(true);
      const response = await fetch(`http://localhost:8000/api/settings/traders/${id}`, {
        method: 'DELETE',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        }
      });

      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail || '删除失败');
      }

      alert('删除成功');
      await loadTraders();
    } catch (error: any) {
      console.error('Failed to delete trader:', error);
      alert(`删除失败 ${error.message}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-lg font-semibold">{t('traders')}</h3>
        <button
          onClick={() => {
            if (aiModels.length === 0) {
              alert('请先添加 AI 模型');
              return;
            }
            if (exchanges.length === 0) {
              alert('请先添加交易所');
              return;
            }
            setEditingTrader({} as Trader);
          }}
          className="btn btn-primary btn-sm"
          disabled={loading}
        >
          {loading ? '加载�?..' : t('addTrader')}
        </button>
      </div>

      {/* 空状态提�?*/}
      {aiModels.length === 0 && (
        <div className="card bg-binance-bg p-4 text-center text-yellow-500"> |  请先在「AI 模型」标签中添加至少一�?AI 模型
        </div>
      )}

      {exchanges.length === 0 && (
        <div className="card bg-binance-bg p-4 text-center text-yellow-500"> |  请先在「交易所」标签中添加至少一个交易所
        </div>
      )}

      {editingTrader && (
        <TraderForm
          trader={editingTrader}
          aiModels={aiModels}
          exchanges={exchanges}
          onSave={handleSave}
          onCancel={() => setEditingTrader(null)}
        />
      )}

      {/* 交易员列�?*/}
      <div className="space-y-3">
        {loading && traders.length === 0 ? (
          <div className="card bg-binance-bg text-center p-8 text-binance-muted">
            加载�?..
          </div>
        ) : traders.length === 0 ? (
          <div className="card bg-binance-bg text-center p-8 text-binance-muted">
            {t('noTradersYet')}
          </div>
        ) : (
          traders.map((trader) => {
            const aiModel = aiModels.find(m => m.id === trader.ai_model_id);
            const exchange = exchanges.find(e => e.id === trader.exchange_id);

            return (
              <div key={trader.id} className="glass-card">
                <div className="flex items-center justify-between p-4">
                  <div>
                    <div className="font-medium">{trader.name}</div>
                    <div className="text-sm text-binance-muted">
                      {aiModel?.name || 'Unknown AI'} @ {exchange?.name || 'Unknown Exchange'}
                    </div>
                    <div className="text-xs text-gray-500">
                      {trader.id} | ?${trader.initial_balance} | ?扫描间隔: {trader.scan_interval_minutes}分钟
                    </div>
                  </div>
                  <div className="flex items-center space-x-3">
                    <button
                      onClick={() => handleDelete(trader.id)}
                      className="text-sm text-red hover:underline"
                      disabled={loading}
                    >
                      {t('delete')}
                    </button>
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}

// ============================================================================
// 交易员表�?
// ============================================================================

function TraderForm({
  trader,
  aiModels,
  exchanges,
  onSave,
  onCancel
}: {
  trader: Partial<Trader>;
  aiModels: AIModel[];
  exchanges: Exchange[];
  onSave: (data: Partial<Trader>) => void;
  onCancel: () => void;
}) {
  const { t } = useLanguage();
  const [formData, setFormData] = useState({
    name: trader.name || '',
    ai_model_id: trader.ai_model_id || '',
    exchange_id: trader.exchange_id || '',
    initial_balance: trader.initial_balance || 10000,
    scan_interval_minutes: trader.scan_interval_minutes || 3,
    custom_prompt: trader.custom_prompt || '',
    override_base_prompt: trader.override_base_prompt || false,
  });

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    onSave(formData);
  };

  return (
    <div className="glass-card p-6">
      <h4 className="text-lg font-semibold mb-4">
        {t('addTrader')}
      </h4>
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-sm font-medium mb-2">{t('traderName')} *</label>
          <input
            type="text"
            value={formData.name}
            onChange={(e) => setFormData({ ...formData, name: e.target.value })}
            className="glass-input w-full"
            placeholder="ETH趋势交易员"
            required
          />
        </div>

        <div>
          <label className="block text-sm font-medium mb-2">{t('selectAIModel')} *</label>
          {aiModels.length === 0 ? (
            <div className="glass-input w-full text-binance-muted bg-gray-800 cursor-not-allowed">
              暂无可用 AI 模型，请先添加
            </div>
          ) : (
            <select
              value={formData.ai_model_id}
              onChange={(e) => setFormData({ ...formData, ai_model_id: e.target.value })}
              className="glass-input w-full"
              required
            >
              <option value="">{t('selectAIModel')}</option>
              {aiModels.map(model => (
                <option key={model.id} value={model.id}>
                  {model.name} ({model.provider})
                  {model.enabled ? ' | 已启用' : ' | 已禁用'}
                </option>
              ))}
            </select>
          )}
        </div>

        <div>
          <label className="block text-sm font-medium mb-2">{t('exchange')} *</label>
          {exchanges.length === 0 ? (
            <div className="glass-input w-full text-binance-muted bg-gray-800 cursor-not-allowed">
              暂无可用交易所，请先添�?
            </div>
          ) : (
            <select
              value={formData.exchange_id}
              onChange={(e) => setFormData({ ...formData, exchange_id: e.target.value })}
              className="glass-input w-full"
              required
            >
              <option value="">{t('selectExchange')}</option>
              {exchanges.map(exchange => (
                <option key={exchange.id} value={exchange.id}>
                  {exchange.name}
                  {exchange.testnet ? ' (测试网)' : ' (主网)'}
                  {exchange.enabled ? ' | 已启用' : ' | 已禁用'}
                </option>
              ))}
            </select>
          )}
        </div>

        <div>
          <label className="block text-sm font-medium mb-2">{t('initialBalance')} (USDT) *</label>
          <input
            type="number"
            value={formData.initial_balance}
            onChange={(e) => setFormData({ ...formData, initial_balance: parseFloat(e.target.value) })}
            className="glass-input w-full"
            min="0"
            step="any"
            required
          />
        </div>

        <div>
          <label className="block text-sm font-medium mb-2">{t('scanInterval')} *</label>
          <input
            type="number"
            value={formData.scan_interval_minutes}
            onChange={(e) => setFormData({ ...formData, scan_interval_minutes: parseInt(e.target.value) })}
            className="glass-input w-full"
            min="1"
            max="60"
            required
          />
          <span className="text-xs text-binance-muted ml-2">{t('minutes')}</span>
        </div>

        <div>
          <label className="block text-sm font-medium mb-2">{t('customPrompt')}</label>
          <textarea
            value={formData.custom_prompt}
            onChange={(e) => setFormData({ ...formData, custom_prompt: e.target.value })}
            className="glass-input w-full h-32"
            placeholder={t('customPromptPlaceholder')}
          />
        </div>

        <div className="flex items-center">
          <input
            type="checkbox"
            id="override"
            checked={formData.override_base_prompt}
            onChange={(e) => setFormData({ ...formData, override_base_prompt: e.target.checked })}
            className="mr-2"
          />
          <label htmlFor="override" className="text-sm">{t('overrideBasePrompt')}</label>
        </div>

        <div className="flex space-x-3 pt-4">
          <button type="submit" className="btn-glass-primary">
            {t('save')}
          </button>
          <button type="button" onClick={onCancel} className="btn-glass-secondary">
            {t('cancel')}
          </button>
        </div>
      </form>
    </div>
  );
}


