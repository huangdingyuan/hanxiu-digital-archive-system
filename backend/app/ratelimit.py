"""登录失败限流：IP 维度内存计数（仅标准库，无需 Redis）"""
import threading
import time

WINDOW_SECONDS = 300   # 失败统计窗口：5 分钟
MAX_FAILURES = 5       # 窗口内允许的最大失败次数
LOCK_SECONDS = 300     # 触发阈值后的锁定时长：5 分钟


class LoginRateLimiter:
    """IP 维度登录失败限流器。

    - 窗口（5 分钟）内失败达到 max_failures 次则锁定该 IP
    - 锁定期间 check_locked 返回 True，登录接口直接拒绝
    - 登录成功调用 clear 清空该 IP 全部记录
    - threading.Lock 保护计数器，线程安全
    """

    def __init__(self, max_failures: int = MAX_FAILURES,
                 window_seconds: int = WINDOW_SECONDS,
                 lock_seconds: int = LOCK_SECONDS):
        self._max_failures = max_failures
        self._window = window_seconds
        self._lock_seconds = lock_seconds
        self._failures: dict[str, list[float]] = {}    # {ip: [失败时间戳, ...]}
        self._locked_until: dict[str, float] = {}      # {ip: 锁定截止时间戳}
        self._mutex = threading.Lock()

    def check_locked(self, ip: str) -> bool:
        """该 IP 是否处于锁定状态（顺带清理已过期的锁定与窗口外旧记录）"""
        now = time.time()
        with self._mutex:
            until = self._locked_until.get(ip)
            if until is not None:
                if now >= until:
                    self._locked_until.pop(ip, None)
                    self._failures.pop(ip, None)
                    return False
                return True
            stamps = self._failures.get(ip)
            if stamps:
                fresh = [t for t in stamps if now - t < self._window]
                if fresh:
                    self._failures[ip] = fresh
                else:
                    self._failures.pop(ip, None)
            return False

    def record_failure(self, ip: str) -> None:
        """记录一次登录失败；窗口内失败达到阈值则锁定该 IP"""
        now = time.time()
        with self._mutex:
            stamps = [t for t in self._failures.get(ip, []) if now - t < self._window]
            stamps.append(now)
            self._failures[ip] = stamps
            if len(stamps) >= self._max_failures:
                self._locked_until[ip] = now + self._lock_seconds

    def clear(self, ip: str) -> None:
        """登录成功，清空该 IP 的失败记录与锁定状态"""
        with self._mutex:
            self._failures.pop(ip, None)
            self._locked_until.pop(ip, None)


login_limiter = LoginRateLimiter()
