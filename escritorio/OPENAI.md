# OpenAI Integration

Morgenstern uses the OpenAI Responses API with `store=false` for contextual chat, rewrite proposals, and structured editorial traffic-light reviews.

## Desktop Studio

1. Create a project-scoped API key in your OpenAI organization and set `OPENAI_API_KEY` in the engine environment or `.env`.
2. In **Settings**, choose OpenAI (`https://api.openai.com/v1`) and select a model (default `gpt-6.1-terra`; alternatives include `gpt-5.4-mini` and `gpt-4.1-mini`).
3. Key detection runs locally; API keys are never sent to React. Billing, credits, and model permissions are managed on the OpenAI platform.

## Web Studio (Metered Mode)

In shared web deployments (`npm run web:serve`), configure `OPENAI_API_KEY`, `MORGENSTERN_WEB_CHAT_MONTHLY_REQUESTS`, and `MORGENSTERN_WEB_CHAT_ACCOUNT_MONTHLY_REQUESTS` (positive integers; set `0` to disable).

- Web mode fixes the official `https://api.openai.com/v1` endpoint and single-attempt requests (`4,000` UTF-8 bytes user message, up to `6,000` bytes document context, `12,288` bytes total query budget, `1,024` max output tokens for chat, `1,800` max output tokens for structured editorial review).
- Quota slots are reserved atomically in SQLite before contacting OpenAI and reset at the start of each UTC month.
- Reading previously saved editorial reviews or work averages does not call OpenAI or consume quota.

See [`../docs/DESKTOP_AND_WEB.md`](../docs/DESKTOP_AND_WEB.md) for full server configuration details.
