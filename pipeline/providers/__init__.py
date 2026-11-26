"""Thin provider adapters. Stages call these, never raw SDKs, so models can be swapped.

Every adapter function performs exactly ONE request (one attempt) and either
returns a result or raises `ProviderError`. Retrying and logging are handled by
`pipeline.common.retry.call_with_retries`, so every attempt is visible.
"""
