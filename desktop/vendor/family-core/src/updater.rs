//! 更新源基址规范化（FAM-12 契约的公共实现）。
//!
//! 允许 `https://` 或本机回环 `http://127.0.0.1|localhost|[::1]`；
//! 拒绝空白、控制符、`..` 与 shell/URL 元字符。只做字符串校验，不发请求。

pub fn normalize_api_base(raw: &str) -> Option<String> {
    let value = raw.trim().trim_end_matches('/');
    if value.is_empty() || value.contains("..") {
        return None;
    }
    if value
        .chars()
        .any(|c| c.is_control() || c.is_whitespace() || "\"'`$;|&<>".contains(c))
    {
        return None;
    }
    let https = value.starts_with("https://");
    let loopback = value.starts_with("http://127.0.0.1")
        || value.starts_with("http://localhost")
        || value.starts_with("http://[::1]");
    (https || loopback).then(|| value.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accepts_https_and_loopback() {
        assert_eq!(
            normalize_api_base("https://api.example.com/"),
            Some("https://api.example.com".into())
        );
        assert_eq!(
            normalize_api_base("http://127.0.0.1:8080"),
            Some("http://127.0.0.1:8080".into())
        );
        assert_eq!(
            normalize_api_base("http://[::1]:8080"),
            Some("http://[::1]:8080".into())
        );
    }

    #[test]
    fn rejects_unsafe_or_plain_http() {
        for value in [
            "",
            "http://example.com",
            "https://api.example.com/../x",
            "https://api.example.com/;rm",
            "https://api.example.com/`id`",
            "https://api.example.com/ a",
        ] {
            assert!(normalize_api_base(value).is_none(), "{value}");
        }
    }
}
