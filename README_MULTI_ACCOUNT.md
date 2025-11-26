# 多账号模式使用指南

## 概述

AIStudioBuildWS 现已支持**多账号模式**，可以在一个浏览器实例中管理多个账号，实现长期保活和状态监控。

## 两种运行模式对比

### 模式 1: 单实例模式（默认）

- **架构**: 每个 Cookie 一个独立的浏览器进程
- **资源**: 每个账号独立占用内存和 CPU
- **隔离性**: 完全隔离，互不影响
- **适用场景**: 账号之间需要完全独立，资源充足

```bash
MULTI_ACCOUNT_MODE=false
```

### 模式 2: 多账号模式 ⭐ (推荐)

- **架构**: 一个浏览器实例，多个 BrowserContext
- **资源**: 共享浏览器进程，节省资源
- **隔离性**: Context 级别隔离（Cookie、Storage 完全独立）
- **保活机制**: 定期检查所有账号状态，自动监控
- **适用场景**: 需要同时管理多个账号，长期运行

```bash
MULTI_ACCOUNT_MODE=true
```

## 快速开始

### 1. 准备 Cookie 文件

将多个账号的 Cookie 文件放在 `cookies/` 目录：

```
cookies/
├── account1.json
├── account2.json
└── account3.json
```

或使用环境变量：

```bash
USER_COOKIE_1="__Secure-1PSID=xxx; __Secure-1PAPISID=yyy"
USER_COOKIE_2="__Secure-1PSID=zzz; __Secure-1PAPISID=aaa"
USER_COOKIE_3="__Secure-1PSID=bbb; __Secure-1PAPISID=ccc"
```

### 2. 配置环境变量

创建 `.env` 文件：

```bash
# 必填
CAMOUFOX_INSTANCE_URL=https://aistudio.google.com/app/prompts/new_chat

# 启用多账号模式
MULTI_ACCOUNT_MODE=true

# 保活检查间隔（秒）
KEEP_ALIVE_INTERVAL=300

# 可选：代理设置
# CAMOUFOX_PROXY=http://127.0.0.1:7890

# 可选：无头模式
CAMOUFOX_HEADLESS=virtual
```

### 3. 运行

#### 方式 A: Docker Compose（推荐）

```bash
docker compose up --build
```

#### 方式 B: 本地运行

```bash
# 安装依赖
pip install -r requirements.txt

# 运行
python main.py
```

## 配置选项详解

### MULTI_ACCOUNT_MODE

- **类型**: Boolean
- **默认值**: `false`
- **说明**: 
  - `false`: 每个 Cookie 启动一个独立进程
  - `true`: 所有 Cookie 在一个进程中，使用独立 Context

### KEEP_ALIVE_INTERVAL

- **类型**: Integer（秒）
- **默认值**: `300`（5 分钟）
- **说明**: 在多账号模式下，定期检查账号状态的间隔时间
- **建议值**: 
  - 测试环境: 60-120 秒
  - 生产环境: 300-600 秒

## 日志输出示例

### 启动阶段

```
======================================================================
🚀 启动多账号浏览器实例
   账号数量: 3
   目标 URL: https://aistudio.google.com/app/prompts/new_chat
   保活间隔: 300 秒
======================================================================
✅ 浏览器实例已启动

======================================================================
📋 初始化所有账号...
======================================================================

--- 初始化账号 1/3: account1.json ---
[account1.json] 已加载 15 个 Cookie
[account1.json] 正在导航到: https://aistudio.google.com/app/prompts/new_chat
[account1.json] 导航成功，状态码: 200
[account1.json] 最终 URL: https://aistudio.google.com/app/prompts/new_chat
[account1.json] 页面加载完成
[account1.json] ✅ 登录成功
✅ 账号 1 初始化完成，状态: active

--- 初始化账号 2/3: account2.json ---
...

======================================================================
📊 初始化完成: 3/3 个账号正常
======================================================================
  ✅ 账号 1: account1.json - active (logged_in)
  ✅ 账号 2: account2.json - active (logged_in)
  ✅ 账号 3: account3.json - active (logged_in)
```

### 保活循环

```
======================================================================
🔄 开始保活循环 (检查间隔: 300 秒)
   提示: 按 Ctrl+C 停止
======================================================================

======================================================================
🔍 第 1 次状态检查 [2025-01-15 10:30:00]
======================================================================

--- 检查账号 1/3: account1.json ---
[account1.json] 当前页面: Gemini - Google AI Studio
✅ 账号 1 状态正常

--- 检查账号 2/3: account2.json ---
[account2.json] 当前页面: Gemini - Google AI Studio
✅ 账号 2 状态正常

--- 检查账号 3/3: account3.json ---
[account3.json] 当前页面: Gemini - Google AI Studio
✅ 账号 3 状态正常

======================================================================
📊 状态统计:
   ✅ 正常: 3/3
   ⚠️ 错误: 0/3
   🔐 过期: 0/3
======================================================================
```

## 账号状态说明

### 状态类型

- **initializing**: 正在初始化
- **active**: 正常运行
- **error**: 出现错误
- **cookie_expired**: Cookie 已过期

### 登录状态

- **unknown**: 未知状态
- **logged_in**: 已登录
- **logged_out**: 已登出
- **auth_error**: 认证错误

## 故障处理

### Cookie 过期

当检测到 Cookie 过期时，日志会显示：

```
[account1.json] 检测到登录页面，Cookie 已失效
🔐 账号 1 Cookie 已过期
```

**解决方案**: 更新该账号的 Cookie 文件，重启服务

### 认证错误

```
[account2.json] 检测到认证错误横幅
❌ 账号 2 状态异常
```

**解决方案**: 检查账号权限，可能需要重新登录获取 Cookie

### 全部账号失效

```
❌ 所有账号都已失效，停止运行
```

程序会自动退出，需要更新所有账号的 Cookie 后重启。

## 性能优化建议

### 资源占用

- **单账号模式**: ~200-300 MB 内存/进程
- **多账号模式**: ~400-600 MB 内存总计（3 个账号）

### 建议配置

- **2-5 个账号**: 推荐多账号模式
- **6+ 个账号**: 考虑分组，启动多个多账号实例
- **保活间隔**: 生产环境建议 5-10 分钟

## 与 CLIProxyAPI 的区别

| 特性 | AIStudioBuildWS | CLIProxyAPI |
|------|-----------------|-------------|
| 负载均衡 | 多 Context 并发 | Round-Robin 轮询 |
| 会话保持 | 长期保活 | 按需选择 |
| 资源隔离 | Context 级别 | 无状态 |
| 适用场景 | 浏览器自动化 | API 代理 |

## 常见问题

### Q: 多账号模式会影响性能吗？

A: 相比单实例模式，多账号模式会节省资源。一个浏览器实例管理多个 Context 比启动多个浏览器进程更高效。

### Q: 如何切换回单实例模式？

A: 设置 `MULTI_ACCOUNT_MODE=false` 或删除该环境变量即可。

### Q: 保活机制会影响 Google 账号安全吗？

A: 保活机制只是定期检查页面状态，发送简单的 JavaScript console log，不会产生实际的 API 请求，对账号安全无影响。

### Q: 可以混合使用文件和环境变量 Cookie 吗？

A: 可以！系统会自动检测所有来源的 Cookie 并合并使用。

## 技术细节

### Context 隔离机制

Playwright 的 BrowserContext 提供了完整的隔离：

- ✅ Cookie 独立
- ✅ LocalStorage 独立
- ✅ SessionStorage 独立
- ✅ Cache 独立
- ✅ IndexedDB 独立

### 保活检查流程

1. 定期轮询所有账号
2. 检查当前 URL 是否为登录页
3. 检查页面是否有认证错误提示
4. 发送 JavaScript 保活信号
5. 更新账号状态和统计信息
6. 如果所有账号失效则退出

## 许可证

MIT License

