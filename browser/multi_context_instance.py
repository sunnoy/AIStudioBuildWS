"""
多 Context 浏览器实例管理器
支持一个浏览器实例运行多个账号，每个账号独立 Context，长期保活
"""

import os
import time
from typing import List, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime
from playwright.sync_api import TimeoutError, Error as PlaywrightError, Page, BrowserContext
from camoufox.sync_api import Camoufox

from utils.logger import setup_logging
from utils.cookie_manager import CookieManager, CookieSource
from utils.paths import logs_dir
from utils.common import parse_headless_mode, ensure_dir


@dataclass
class AccountContext:
    """单个账号的 Context 信息"""
    name: str
    source: CookieSource
    context: BrowserContext
    page: Page
    status: str = "initializing"  # initializing, active, error, cookie_expired
    last_check: float = field(default_factory=time.time)
    error_count: int = 0
    last_error: str = ""
    login_status: str = "unknown"  # unknown, logged_in, logged_out, auth_error
    

def check_account_status(account: AccountContext, expected_url: str, logger) -> bool:
    """
    检查单个账号的登录状态
    
    Returns:
        bool: True 表示账号正常，False 表示需要重新初始化
    """
    try:
        page = account.page
        current_url = page.url
        
        # 检查是否在预期的域名
        if "accounts.google.com/v3/signin" in current_url:
            logger.warning(f"[{account.name}] 检测到登录页面，Cookie 已失效")
            account.status = "cookie_expired"
            account.login_status = "logged_out"
            return False
        
        # 检查页面标题
        try:
            title = page.title()
            logger.debug(f"[{account.name}] 当前页面: {title[:50]}")
        except Exception as e:
            logger.warning(f"[{account.name}] 无法获取页面标题: {e}")
        
        # 检查是否有认证错误
        if "aistudio.google.com" in current_url:
            try:
                auth_error_locator = page.get_by_text("authentication error", exact=False)
                if auth_error_locator.is_visible(timeout=2000):
                    logger.error(f"[{account.name}] 检测到认证错误横幅")
                    account.status = "error"
                    account.login_status = "auth_error"
                    return False
            except TimeoutError:
                # 没有找到错误信息，说明正常
                pass
            except Exception as e:
                logger.debug(f"[{account.name}] 检查认证错误时异常: {e}")
        
        # 发送保活信号
        try:
            page.evaluate("""() => {
                console.log('[Keep-Alive] Ping at ' + new Date().toISOString());
            }""")
        except Exception as e:
            logger.warning(f"[{account.name}] 保活 ping 失败: {e}")
        
        account.status = "active"
        account.login_status = "logged_in"
        account.last_check = time.time()
        account.error_count = 0
        return True
        
    except Exception as e:
        logger.error(f"[{account.name}] 状态检查失败: {e}")
        account.error_count += 1
        account.last_error = str(e)
        account.status = "error"
        return False


def initialize_account(browser: Camoufox, source: CookieSource, expected_url: str, 
                       cookie_manager: CookieManager, logger) -> AccountContext:
    """
    初始化单个账号的 Context 和 Page
    
    Returns:
        AccountContext: 账号上下文对象，如果初始化失败则返回 None
    """
    account_name = source.display_name
    logger.info(f"[{account_name}] 开始初始化...")
    
    try:
        # 加载 Cookie
        cookies = cookie_manager.load_cookies(source)
        if not cookies:
            logger.error(f"[{account_name}] 无法加载 Cookie")
            return None
        
        logger.info(f"[{account_name}] 已加载 {len(cookies)} 个 Cookie")
        
        # 创建独立的 BrowserContext
        context = browser.new_context()
        context.add_cookies(cookies)
        
        # 创建新页面
        page = context.new_page()
        
        # 导航到目标 URL
        logger.info(f"[{account_name}] 正在导航到: {expected_url}")
        response = page.goto(expected_url, wait_until='domcontentloaded', timeout=120000)
        
        if response and response.ok:
            logger.info(f"[{account_name}] 导航成功，状态码: {response.status}")
        else:
            logger.warning(f"[{account_name}] 导航完成，但状态码异常: {response.status if response else 'None'}")
        
        # 等待页面稳定
        page.wait_for_timeout(2000)
        
        final_url = page.url
        logger.info(f"[{account_name}] 最终 URL: {final_url}")
        
        # 检查登录状态
        login_status = "unknown"
        status = "active"
        
        if "accounts.google.com/v3/signin/identifier" in final_url:
            logger.error(f"[{account_name}] ❌ 检测到登录页面，Cookie 已失效")
            status = "cookie_expired"
            login_status = "logged_out"
        elif "aistudio.google.com" in final_url:
            # 等待加载指示器消失
            try:
                spinner_locator = page.locator('mat-spinner')
                spinner_locator.wait_for(state='hidden', timeout=30000)
                logger.info(f"[{account_name}] 页面加载完成")
            except TimeoutError:
                logger.warning(f"[{account_name}] 加载指示器未在 30 秒内消失")
            
            # 检查认证错误
            try:
                auth_error_locator = page.get_by_text("authentication error", exact=False)
                if auth_error_locator.is_visible(timeout=2000):
                    logger.error(f"[{account_name}] ❌ 检测到认证错误")
                    status = "error"
                    login_status = "auth_error"
                else:
                    logger.info(f"[{account_name}] ✅ 登录成功")
                    status = "active"
                    login_status = "logged_in"
            except TimeoutError:
                logger.info(f"[{account_name}] ✅ 未检测到错误，登录成功")
                status = "active"
                login_status = "logged_in"
        else:
            logger.warning(f"[{account_name}] ⚠️ 导航到意外的 URL: {final_url}")
            status = "error"
        
        # 创建账号上下文对象
        account = AccountContext(
            name=account_name,
            source=source,
            context=context,
            page=page,
            status=status,
            login_status=login_status,
            last_check=time.time()
        )
        
        return account
        
    except TimeoutError:
        logger.error(f"[{account_name}] ❌ 导航超时")
        return None
    except Exception as e:
        logger.exception(f"[{account_name}] ❌ 初始化失败: {e}")
        return None


def run_multi_context_instance(config: Dict[str, Any]):
    """
    运行多 Context 浏览器实例
    一个浏览器实例，多个账号，每个账号独立 Context，长期保活
    
    Args:
        config: 配置字典，包含以下键：
            - cookie_sources: List[CookieSource] - Cookie 来源列表
            - url: str - 目标 URL
            - proxy: str (可选) - 代理服务器
            - headless: str (可选) - 无头模式设置
            - keep_alive_interval: int (可选) - 保活检查间隔（秒）
    """
    cookie_sources = config.get('cookie_sources', [])
    if not cookie_sources:
        print("错误: 配置中缺少 cookie_sources")
        return
    
    expected_url = config.get('url')
    proxy = config.get('proxy')
    headless_setting = config.get('headless', 'virtual')
    keep_alive_interval = config.get('keep_alive_interval', 300)  # 默认 5 分钟
    
    # 设置日志
    instance_label = f"multi_context_{len(cookie_sources)}_accounts"
    logger = setup_logging(
        os.path.join(logs_dir(), 'app.log'), 
        prefix=instance_label
    )
    
    logger.info("=" * 70)
    logger.info(f"🚀 启动多账号浏览器实例")
    logger.info(f"   账号数量: {len(cookie_sources)}")
    logger.info(f"   目标 URL: {expected_url}")
    logger.info(f"   保活间隔: {keep_alive_interval} 秒")
    logger.info("=" * 70)
    
    # 准备浏览器启动选项
    headless_mode = parse_headless_mode(headless_setting)
    launch_options = {"headless": headless_mode}
    if proxy:
        logger.info(f"   代理服务器: {proxy}")
        launch_options["proxy"] = {"server": proxy, "bypass": "localhost, 127.0.0.1"}
    
    screenshot_dir = logs_dir()
    ensure_dir(screenshot_dir)
    
    cookie_manager = CookieManager(logger)
    accounts: List[AccountContext] = []
    
    try:
        with Camoufox(**launch_options) as browser:
            logger.info("✅ 浏览器实例已启动")
            
            # 初始化所有账号
            logger.info("\n" + "=" * 70)
            logger.info("📋 初始化所有账号...")
            logger.info("=" * 70)
            
            for i, source in enumerate(cookie_sources, 1):
                logger.info(f"\n--- 初始化账号 {i}/{len(cookie_sources)}: {source.display_name} ---")
                
                account = initialize_account(
                    browser, source, expected_url, 
                    cookie_manager, logger
                )
                
                if account:
                    accounts.append(account)
                    logger.info(f"✅ 账号 {i} 初始化完成，状态: {account.status}")
                else:
                    logger.error(f"❌ 账号 {i} 初始化失败")
                
                # 初始化间隔，避免并发过高
                if i < len(cookie_sources):
                    time.sleep(3)
            
            if not accounts:
                logger.error("❌ 没有任何账号初始化成功，退出")
                return
            
            active_count = sum(1 for a in accounts if a.status == "active")
            logger.info("\n" + "=" * 70)
            logger.info(f"📊 初始化完成: {active_count}/{len(accounts)} 个账号正常")
            logger.info("=" * 70)
            
            # 显示账号状态
            for i, account in enumerate(accounts, 1):
                status_icon = "✅" if account.status == "active" else "❌"
                logger.info(f"  {status_icon} 账号 {i}: {account.name} - {account.status} ({account.login_status})")
            
            # 开始保活循环
            logger.info("\n" + "=" * 70)
            logger.info(f"🔄 开始保活循环 (检查间隔: {keep_alive_interval} 秒)")
            logger.info("   提示: 按 Ctrl+C 停止")
            logger.info("=" * 70)
            
            check_count = 0
            
            while True:
                try:
                    time.sleep(keep_alive_interval)
                    check_count += 1
                    
                    logger.info(f"\n{'=' * 70}")
                    logger.info(f"🔍 第 {check_count} 次状态检查 [{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]")
                    logger.info('=' * 70)
                    
                    # 检查所有账号状态
                    active_accounts = []
                    error_accounts = []
                    expired_accounts = []
                    
                    for i, account in enumerate(accounts, 1):
                        logger.info(f"\n--- 检查账号 {i}/{len(accounts)}: {account.name} ---")
                        
                        is_healthy = check_account_status(account, expected_url, logger)
                        
                        if account.status == "active":
                            active_accounts.append(account)
                            logger.info(f"✅ 账号 {i} 状态正常")
                        elif account.status == "cookie_expired":
                            expired_accounts.append(account)
                            logger.error(f"🔐 账号 {i} Cookie 已过期")
                        else:
                            error_accounts.append(account)
                            logger.warning(f"⚠️ 账号 {i} 状态异常: {account.last_error}")
                    
                    # 显示统计信息
                    logger.info(f"\n{'=' * 70}")
                    logger.info(f"📊 状态统计:")
                    logger.info(f"   ✅ 正常: {len(active_accounts)}/{len(accounts)}")
                    logger.info(f"   ⚠️ 错误: {len(error_accounts)}/{len(accounts)}")
                    logger.info(f"   🔐 过期: {len(expired_accounts)}/{len(accounts)}")
                    logger.info('=' * 70)
                    
                    # 如果所有账号都失效，退出循环
                    if len(active_accounts) == 0:
                        logger.error("❌ 所有账号都已失效，停止运行")
                        break
                    
                except KeyboardInterrupt:
                    logger.info("\n⚠️ 用户中断，正在关闭...")
                    break
                except Exception as e:
                    logger.exception(f"❌ 保活循环出错: {e}")
                    time.sleep(60)  # 出错后等待 1 分钟再继续
            
            # 清理工作
            logger.info("\n" + "=" * 70)
            logger.info("🧹 正在清理资源...")
            for account in accounts:
                try:
                    account.page.close()
                    account.context.close()
                    logger.debug(f"已关闭账号: {account.name}")
                except Exception as e:
                    logger.debug(f"关闭账号时出错 ({account.name}): {e}")
            
            logger.info("✅ 多账号浏览器实例已关闭")
            
    except KeyboardInterrupt:
        logger.info("⚠️ 用户中断")
    except Exception as e:
        logger.exception(f"❌ 运行多 Context 实例时发生严重错误: {e}")

