"""MasterAI Telegram botu: «ilk 3 dərsdən 12 sual» → Notion sinxronu →
kumulyativ quiz → canlı sessiya + PIN, sessiya bitəndə nəticə.

Bot VPS-də ayrıca systemd servisidir (`masterai-bot`) və MÖVCUD REST
API-ni müəllim hesabı ilə çağırır (`teacher_mcp.MasterAIClient`): yeni
icazə yolu yoxdur. Yalnız `TELEGRAM_ALLOWED_USER_IDS`-dəki istifadəçilərə
cavab verir. Ətraflı: `telegram_bot/README.md`.
"""
