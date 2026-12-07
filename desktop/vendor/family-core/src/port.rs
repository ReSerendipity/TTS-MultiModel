//! 本机端口选择与探测。
//!
//! 只做「预抓」不做「保留」：从释放到子进程绑定之间仍有竞争，调用方应把
//! 端口传入启动参数，并在健康检查失败时重试/报错，不能假设端口永远可用。

use std::io;
use std::net::{TcpListener, TcpStream};
use std::time::Duration;

/// 绑定 `127.0.0.1:0` 取系统分配端口，最多重试 5 次。
pub fn find_free_port() -> io::Result<u16> {
    let mut last_error = None;
    for _ in 0..5 {
        match TcpListener::bind("127.0.0.1:0") {
            Ok(listener) => {
                let port = listener.local_addr()?.port();
                drop(listener);
                std::thread::sleep(Duration::from_millis(50));
                return Ok(port);
            }
            Err(error) => last_error = Some(error),
        }
    }
    Err(last_error.unwrap_or_else(|| io::Error::new(io::ErrorKind::AddrNotAvailable, "无空闲端口")))
}

/// 端口当前是否可绑定（仅本机回环）。
pub fn is_port_free(port: u16) -> bool {
    TcpListener::bind(("127.0.0.1", port)).is_ok()
}

/// 在超时内等待端口可连接；成功返回 `true`。
pub fn wait_for_port(port: u16, timeout: Duration) -> bool {
    let deadline = std::time::Instant::now() + timeout;
    let address: std::net::SocketAddr = format!("127.0.0.1:{port}")
        .parse()
        .expect("loopback addr");
    loop {
        if TcpStream::connect_timeout(&address, Duration::from_millis(200)).is_ok() {
            return true;
        }
        if std::time::Instant::now() >= deadline {
            return false;
        }
        std::thread::sleep(Duration::from_millis(100));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn free_port_is_in_range_and_bindable() {
        let port = find_free_port().unwrap();
        assert!(port > 1024);
        assert!(is_port_free(port));
    }

    #[test]
    fn occupied_port_is_not_free() {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let port = listener.local_addr().unwrap().port();
        assert!(!is_port_free(port));
        assert!(wait_for_port(port, Duration::from_millis(50)));
    }
}
